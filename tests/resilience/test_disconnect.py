"""Disconnect and reconnect drills. Client abort is the cancel signal; there is no cancel route.

The real router, planner service, graph and LLM gateway run. Only the provider SDK call
(``litellm.acompletion``) is replaced, by a counting stand-in, so the drill can see
exactly how many provider calls a disconnect allows.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from starlette.requests import Request

from src.planner.runs.models import RunStatus
from tests.resilience.harness import (
    evaluations,
    healthy_llm,
    run_generate,
    runs,
    seed_destination,
    settle,
    trip_count,
)

pytestmark = pytest.mark.resilience

PARSE_CONTENT = (
    '{"days": 1, "budget": "mid", "interests": ["nature"], '
    '"include_offbeat": false, "include_trekking": false}'
)
FIRST_CALL_TOKENS = {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}


def _response(content: str, usage: dict[str, int]) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=None))],
        usage=SimpleNamespace(**usage),
    )


class CountingProvider:
    """Stand-in for the provider SDK. Call 1 answers fast; call 2 hangs until cancelled."""

    def __init__(self) -> None:
        self.calls_started = 0
        self.second_call_started = asyncio.Event()

    async def acompletion(self, **_kwargs):
        self.calls_started += 1
        if self.calls_started == 1:
            return _response(PARSE_CONTENT, FIRST_CALL_TOKENS)
        self.second_call_started.set()
        await asyncio.sleep(60)
        raise AssertionError("the in-flight call must be cancelled, not completed")


async def _disconnected_generation(client, db_session, drill, key: str):
    """Start a generation, disconnect while the second provider call is in flight."""
    dest = await seed_destination(db_session)
    drill(LLM_API_KEY="drill-key", LLM_MAX_RETRIES=1)
    provider = CountingProvider()

    async def _disconnect_once_second_call_started(_self) -> bool:
        return provider.second_call_started.is_set()

    with (
        patch("src.core.llm.client.litellm.acompletion", new=provider.acompletion),
        patch.object(Request, "is_disconnected", _disconnect_once_second_call_started),
    ):
        result = await run_generate(client, dest, key=key)
    return dest, provider, result


@pytest.mark.asyncio
async def test_disconnect_cancels_the_run_saves_no_trip_and_writes_one_aborted_row(
    client, db_session, drill
) -> None:
    _dest, _provider, result = await _disconnected_generation(
        client, db_session, drill, key="drill-disconnect"
    )
    await settle()

    assert result.status_code == 200
    run_rows = await runs(db_session)
    assert len(run_rows) == 1
    assert run_rows[0].status == RunStatus.CANCELLED
    assert run_rows[0].failure_code == "client_disconnect"
    assert run_rows[0].trip_id is None
    assert await trip_count(db_session) == 0

    eval_rows = await evaluations(db_session)
    assert len(eval_rows) == 1
    assert eval_rows[0].abort_triggered is True


@pytest.mark.asyncio
async def test_cancel_stops_provider_spend_after_the_call_in_flight(
    client, db_session, drill
) -> None:
    _dest, provider, _result = await _disconnected_generation(
        client, db_session, drill, key="drill-cancel-spend"
    )
    started_at_disconnect = provider.calls_started
    await settle(0.5)

    # The call that was in flight never completes and no further call starts.
    assert started_at_disconnect == 2
    assert provider.calls_started == started_at_disconnect

    # Recorded usage covers only the call that finished before the disconnect.
    [evaluation] = await evaluations(db_session)
    usage = evaluation.token_usage or {}
    assert usage.get("call_count") == 1
    assert usage.get("total_tokens") == FIRST_CALL_TOKENS["total_tokens"]


@pytest.mark.asyncio
async def test_reconnect_with_the_same_key_after_a_disconnect_creates_no_trip(
    client, db_session, drill
) -> None:
    dest, provider, _first = await _disconnected_generation(
        client, db_session, drill, key="drill-reconnect"
    )
    await settle()
    calls_after_disconnect = provider.calls_started

    second = await run_generate(client, dest, key="drill-reconnect")

    # The run for this key is already terminal. The reconnect reports it and starts nothing.
    assert second.terminal is not None
    event, data = second.terminal
    assert event == "error"
    assert data["code"] == "client_disconnect"
    assert provider.calls_started == calls_after_disconnect
    assert len(await runs(db_session)) == 1
    assert len(await evaluations(db_session)) == 1
    assert await trip_count(db_session) == 0


@pytest.mark.asyncio
async def test_reconnect_after_a_completed_generation_returns_the_existing_trip(
    client, db_session, drill
) -> None:
    dest = await seed_destination(db_session)
    drill()

    with healthy_llm():
        first = await run_generate(client, dest, key="drill-complete")
    assert first.terminal is not None and first.terminal[0] == "itinerary_done", first.terminal
    first_trip = first.terminal[1]["trip_id"]

    # Same key again: no healthy double, so a second generation would not be able to finish.
    second = await run_generate(client, dest, key="drill-complete")

    assert second.terminal is not None and second.terminal[0] == "itinerary_done"
    assert second.terminal[1]["trip_id"] == first_trip
    assert await trip_count(db_session) == 1
    assert len(await evaluations(db_session)) == 1
    assert len(await runs(db_session)) == 1
