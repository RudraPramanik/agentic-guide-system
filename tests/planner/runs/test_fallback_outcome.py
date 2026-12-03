"""A generation answered by a fallback model ends DEGRADED, not COMPLETED."""

from __future__ import annotations

from src.planner.runs.models import RunStatus
from src.planner.runs.outcomes import map_generate_outcome


def _saved(state: dict) -> RunStatus:
    return map_generate_outcome(
        disconnected=False,
        task_error=None,
        state=state,
        terminal_event="completed",
        terminal_data=None,
        saved=True,
    ).status


def test_saved_generation_answered_by_a_fallback_is_degraded() -> None:
    assert _saved({"llm_fallback_used": True}) is RunStatus.DEGRADED


def test_saved_generation_answered_by_the_primary_is_completed() -> None:
    assert _saved({"llm_fallback_used": False}) is RunStatus.COMPLETED


def test_existing_geo_fallback_still_degrades() -> None:
    assert _saved({"used_geo_fallback": True}) is RunStatus.DEGRADED
    assert _saved({"used_osrm_fallback": True}) is RunStatus.DEGRADED
