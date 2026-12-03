"""Outage drill for the fallback LLM (4.9).

The primary model refuses every call. The gateway is real: each planner turn tries the
primary, fails over to the configured Groq entry, and that entry answers with the scripted
tool calls. Only the provider transport (``litellm.acompletion``) is replaced.

The run must end DEGRADED with the fallback recorded on the evaluation row, inside the
generation ceiling, with exactly one trip, one run and one evaluation row.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import litellm
import pytest
from structlog.testing import capture_logs

from src.config import FallbackModel
from src.planner.runs.models import TERMINAL_RUN_STATUSES, RunStatus
from tests.planner.test_tool_loop import _noop_narrative, _noop_prefs
from tests.resilience.harness import (
    CEILING_SLACK_SECONDS,
    FULL_PLAN_SCRIPT,
    GENERATION_CEILING_SECONDS,
    evaluations,
    run_generate,
    runs,
    seed_destination,
    soft_fallbacks,
    trip_count,
)

pytestmark = pytest.mark.resilience

PRIMARY = "nvidia_nim/drill-primary"
FALLBACK = "groq/drill-fallback"
ANCHOR_TAGS = ("photography",)
TOTAL_SECONDS_LIMIT = GENERATION_CEILING_SECONDS + CEILING_SLACK_SECONDS


def _tool_turn(name: str) -> SimpleNamespace:
    fn = SimpleNamespace(name=name, arguments="{}")
    message = SimpleNamespace(content=None, tool_calls=[SimpleNamespace(function=fn)])
    usage = SimpleNamespace(prompt_tokens=20, completion_tokens=6, total_tokens=26)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def _outage_then_fallback(script: list[str]) -> AsyncMock:
    """Primary refuses every call; the fallback answers the planner's script in order."""
    queue = list(script)

    async def _transport(*, model: str, **_kwargs):
        if model == PRIMARY:
            raise litellm.APIConnectionError(
                "drill: primary unreachable", llm_provider="nvidia_nim", model=model
            )
        if not queue:
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="done", tool_calls=None)
                    )
                ],
                usage=None,
            )
        return _tool_turn(queue.pop(0))

    return AsyncMock(side_effect=_transport)


@contextmanager
def _primary_down(script: list[str]) -> Iterator[AsyncMock]:
    from src.planner.graph import builder

    transport = _outage_then_fallback(script)
    with ExitStack() as stack:
        # Not under test: preference parsing and narrative text. The tool loop is real.
        stack.enter_context(patch.object(builder, "parse_preferences", _noop_prefs))
        stack.enter_context(patch.object(builder, "write_narrative", _noop_narrative))
        stack.enter_context(patch("src.core.llm.client.litellm.acompletion", transport))
        builder._compiled = None
        try:
            yield transport
        finally:
            builder._compiled = None


def _events(logs: list[dict]) -> set[str]:
    return {entry["event"] for entry in logs}


@pytest.mark.asyncio
async def test_primary_outage_is_answered_by_the_fallback_and_the_run_is_degraded(
    client, db_session, drill
) -> None:
    dest = await seed_destination(db_session, enriched_tags=ANCHOR_TAGS)
    drill(
        LLM_MODEL=PRIMARY,
        LLM_API_KEY="drill-primary-key",
        LLM_API_BASE="https://primary.invalid/v1",
        LLM_MAX_RETRIES=1,
        GROQ_API_KEY="drill-groq-key",
        LLM_FALLBACK_MODELS=[
            FallbackModel(
                model=FALLBACK,
                api_key_setting="GROQ_API_KEY",
                supports_tools=True,
            )
        ],
    )

    with capture_logs() as logs, _primary_down(list(FULL_PLAN_SCRIPT)) as transport:
        result = await run_generate(client, dest, key="drill-llm-fallback")

    assert result.status_code == 200, (
        "an outage must not turn the response into an error"
    )
    assert result.terminal is not None
    assert result.elapsed_seconds < TOTAL_SECONDS_LIMIT
    assert result.terminal[0] == "itinerary_done", result.terminal

    models_called = {call.kwargs["model"] for call in transport.await_args_list}
    assert models_called == {PRIMARY, FALLBACK}
    assert "llm_failover" in _events(logs)

    run_rows = await runs(db_session)
    assert len(run_rows) == 1
    assert run_rows[0].status in TERMINAL_RUN_STATUSES
    assert run_rows[0].status == RunStatus.DEGRADED

    eval_rows = await evaluations(db_session)
    assert len(eval_rows) == 1, "exactly one evaluation row per generation"
    evaluation = eval_rows[0]
    assert evaluation.llm_model == FALLBACK
    assert "llm_fallback" in soft_fallbacks(evaluation)
    # No price is configured for the fallback, so no cost is claimed (unknown is NULL).
    assert evaluation.llm_cost_estimate is None
    assert (evaluation.run_context or {}).get("llm_unpriced_models") == [FALLBACK]

    assert await trip_count(db_session) == 1
