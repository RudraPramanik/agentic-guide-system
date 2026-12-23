"""One evaluation row per generation, with a measured duration and a terminal status.

The clock is injected, so no test sleeps and no assertion depends on wall time.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.config import get_settings
from src.evaluation.run_context import build_run_context
from src.planner.service import PlannerService

DEST = "458854b1-4d2a-4d02-8901-e26ed59c0c8b"
RUN_ID = "3b1f2c9e-5d44-4c8a-9b0e-6a2d7f1c8e55"


class StepClock:
    """Monotonic clock that advances by a fixed step on every read."""

    def __init__(self, step: float) -> None:
        self._now = 100.0
        self._step = step

    def __call__(self) -> float:
        value = self._now
        self._now += self._step
        return value


def _final(**extra: Any) -> dict[str, Any]:
    return {
        "destination_id": DEST,
        "raw_input": "1 day",
        "plan_complete": True,
        "abort_triggered": False,
        "needs_clarification": False,
        "itinerary": {"days": []},
        "tool_trace": [],
        "warnings": [],
        "errors": [],
        "token_usage": {},
        **extra,
    }


@contextmanager
def _patched(
    *,
    ainvoke: Any,
    record: AsyncMock,
    cancel_timeout: float | None = None,
) -> Iterator[None]:
    settings = get_settings()
    if cancel_timeout is not None:
        settings = settings.model_copy(
            update={"EVALUATION_CANCEL_WRITE_TIMEOUT_SECONDS": cancel_timeout}
        )
    with (
        patch(
            "src.planner.service.get_compiled_graph",
            return_value=MagicMock(ainvoke=ainvoke),
        ),
        patch("src.planner.service.record_evaluation", new=record),
        patch("src.planner.service.get_routing_provider", return_value=object()),
        patch("src.planner.service.get_settings", return_value=settings),
        patch("src.planner.service.start_generation_trace", MagicMock()),
        patch("src.planner.service.emit_tool_spans_from_trace", MagicMock()),
        patch("src.planner.service.end_generation_trace", MagicMock()),
    ):
        yield


async def _generate(svc: PlannerService, **kwargs: Any) -> dict[str, Any]:
    return await svc.generate(
        destination_id=DEST,
        raw_input="1 day",
        base_lat=27.0,
        base_lng=88.0,
        session_id="sess",
        **kwargs,
    )


@pytest.mark.asyncio
async def test_success_row_has_measured_duration_run_id_and_status() -> None:
    record = AsyncMock(return_value={})
    # Clock reads: start (100.0), then the terminal stamp (100.25) → 250 ms.
    svc = PlannerService(clock=StepClock(0.25))
    with _patched(ainvoke=AsyncMock(return_value=_final()), record=record):
        out = await _generate(svc, run_id=RUN_ID)

    record.assert_awaited_once()
    row_state = record.await_args.args[0]
    assert row_state["generation_time_ms"] == 250
    assert row_state["run_id"] == RUN_ID
    assert row_state["terminal_status"] == "success"
    assert out["generation_time_ms"] == 250


@pytest.mark.asyncio
async def test_run_id_is_absent_not_invented_when_not_supplied() -> None:
    record = AsyncMock(return_value={})
    svc = PlannerService(clock=StepClock(0.1))
    with _patched(ainvoke=AsyncMock(return_value=_final()), record=record):
        await _generate(svc)

    assert "run_id" not in record.await_args.args[0]


@pytest.mark.asyncio
async def test_clock_going_backwards_never_stores_negative_duration() -> None:
    record = AsyncMock(return_value={})
    svc = PlannerService(clock=StepClock(-5.0))
    with _patched(ainvoke=AsyncMock(return_value=_final()), record=record):
        await _generate(svc)

    assert record.await_args.args[0]["generation_time_ms"] == 0


@pytest.mark.asyncio
async def test_timeout_row_is_timed_and_labelled() -> None:
    record = AsyncMock(return_value={})
    svc = PlannerService(clock=StepClock(2.0))
    with _patched(ainvoke=AsyncMock(side_effect=TimeoutError()), record=record):
        await _generate(svc)

    record.assert_awaited_once()
    state = record.await_args.args[0]
    assert state["terminal_status"] == "timeout"
    assert state["generation_time_ms"] == 2000


@pytest.mark.asyncio
async def test_cancel_writes_exactly_one_aborted_row_then_reraises() -> None:
    record = AsyncMock(return_value={})
    started = asyncio.Event()

    async def _blocked(*_a: Any, **_k: Any) -> dict[str, Any]:
        started.set()
        await asyncio.Event().wait()  # never completes on its own
        return _final()

    svc = PlannerService(clock=StepClock(1.0))
    with _patched(ainvoke=_blocked, record=record):
        task = asyncio.ensure_future(_generate(svc, run_id=RUN_ID))
        await asyncio.wait_for(started.wait(), timeout=5.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    record.assert_awaited_once()
    state = record.await_args.args[0]
    assert state["terminal_status"] == "cancelled"
    assert state["abort_triggered"] is True
    assert "generation_cancelled" in state["errors"]
    assert state["run_id"] == RUN_ID
    assert state["generation_time_ms"] == 1000


@pytest.mark.asyncio
async def test_cancel_row_keeps_token_usage_spent_before_the_disconnect() -> None:
    record = AsyncMock(return_value={})
    started = asyncio.Event()
    spent = {"prompt_tokens": 40, "completion_tokens": 9, "total_tokens": 49}

    async def _partial(_initial: Any, config: dict[str, Any]) -> dict[str, Any]:
        # The graph reports a snapshot through the same emit hook production uses.
        config["configurable"]["emit"](
            "progress", {}, {"destination_id": DEST, "token_usage": spent}
        )
        started.set()
        await asyncio.Event().wait()
        return _final()

    svc = PlannerService(clock=StepClock(1.0))
    with _patched(ainvoke=_partial, record=record):
        task = asyncio.ensure_future(_generate(svc))
        await asyncio.wait_for(started.wait(), timeout=5.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    record.assert_awaited_once()
    assert record.await_args.args[0]["token_usage"] == spent
    assert "itinerary" not in record.await_args.args[0]  # nothing was planned


@pytest.mark.asyncio
async def test_trace_metadata_and_row_agree_on_every_shared_field() -> None:
    record = AsyncMock(return_value={})
    end_mock = MagicMock()
    svc = PlannerService(clock=StepClock(0.5))
    with (
        _patched(ainvoke=AsyncMock(return_value=_final()), record=record),
        patch("src.planner.service.end_generation_trace", end_mock),
    ):
        await _generate(svc, run_id=RUN_ID)

    row_context = build_run_context(
        get_settings(), record.await_args.args[0], "success", None
    )
    trace_meta = end_mock.call_args.kwargs["metadata"]
    for key, value in row_context.items():
        assert trace_meta[key] == value, key


@pytest.mark.asyncio
async def test_no_soft_fallback_recorded_when_none_occurred() -> None:
    record = AsyncMock(return_value={})
    svc = PlannerService(clock=StepClock(0.5))
    with _patched(ainvoke=AsyncMock(return_value=_final()), record=record):
        await _generate(svc)

    context = build_run_context(
        get_settings(), record.await_args.args[0], "success", None
    )
    assert context["soft_fallbacks"] == []
    assert "fallback_model" not in context


@pytest.mark.asyncio
async def test_failing_cancel_write_does_not_mask_the_cancellation() -> None:
    record = AsyncMock(side_effect=RuntimeError("db down"))
    started = asyncio.Event()

    async def _blocked(*_a: Any, **_k: Any) -> dict[str, Any]:
        started.set()
        await asyncio.Event().wait()
        return _final()

    svc = PlannerService(clock=StepClock(1.0))
    with _patched(ainvoke=_blocked, record=record):
        task = asyncio.ensure_future(_generate(svc))
        await asyncio.wait_for(started.wait(), timeout=5.0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    record.assert_awaited_once()


@pytest.mark.asyncio
async def test_hung_cancel_write_is_bounded_by_the_configured_timeout() -> None:
    hang = asyncio.Event()

    async def _hung_record(_state: dict[str, Any]) -> dict[str, Any]:
        await hang.wait()
        return {}

    record = AsyncMock(side_effect=_hung_record)
    started = asyncio.Event()

    async def _blocked(*_a: Any, **_k: Any) -> dict[str, Any]:
        started.set()
        await asyncio.Event().wait()
        return _final()

    svc = PlannerService(clock=StepClock(1.0))
    with _patched(ainvoke=_blocked, record=record, cancel_timeout=0.05):
        task = asyncio.ensure_future(_generate(svc))
        await asyncio.wait_for(started.wait(), timeout=5.0)
        task.cancel()
        # The bound is what lets this finish; an unbounded write would hang here.
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, timeout=5.0)

    record.assert_awaited_once()
