"""Dashboard panels: source fields, applicability, and the real-data check."""

from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from scripts import check_dashboards
from src.config import get_settings
from src.core.soft_fallbacks import WARNING_NARRATIVE_TEMPLATE
from src.evaluation.panels import (
    OSRM_ROUTING_MODES,
    PANELS,
    check_panels,
    evaluate_panels,
    percentile,
    row_from_evaluation,
)
from src.evaluation.service import EvaluationService
from src.planner import routing_provider

ROOT = Path(__file__).resolve().parents[2]

_USAGE = {
    "prompt_tokens": 1000,
    "completion_tokens": 500,
    "total_tokens": 1500,
    "call_count": 2,
}


async def _persisted_row(state: dict[str, Any], **overrides: Any) -> dict[str, Any]:
    """The row exactly as ``EvaluationService`` would persist it for ``state``."""
    settings = get_settings().model_copy(update=overrides)
    service = EvaluationService(MagicMock())
    service.repo.create_generation = AsyncMock(return_value=MagicMock())
    with patch("src.evaluation.service.get_settings", return_value=settings):
        await service.record_generation(
            {"destination_id": str(uuid.uuid4()), "raw_input": "x", **state}
        )
    data = service.repo.create_generation.await_args.args[0]
    return row_from_evaluation(SimpleNamespace(**data))


def _legacy_row(**extra: Any) -> dict[str, Any]:
    """A row written before run_context existed."""
    return {
        "abort_triggered": False,
        "generation_time_ms": 999999,
        "token_usage": {},
        "llm_cost_estimate": None,
        "used_geo_fallback": False,
        "used_osrm_fallback": False,
        "run_context": None,
        **extra,
    }


_PRICED = {
    "LLM_PRICE_INPUT_PER_MILLION": Decimal("2"),
    "LLM_PRICE_OUTPUT_PER_MILLION": Decimal("4"),
    "ROUTING_BACKEND": "hybrid",
}

_GENERATION = {
    "token_usage": _USAGE,
    "generation_time_ms": 1200,
    "terminal_status": "success",
    "plan_complete": True,
    "validation_result": {"findings": [{"code": "OPENING_HOURS_UNKNOWN"}]},
    "warnings": [WARNING_NARRATIVE_TEMPLATE],
}


@pytest.mark.asyncio
async def test_a_real_persisted_generation_populates_every_available_panel() -> None:
    row = await _persisted_row(_GENERATION, **_PRICED)

    assert check_panels([row]) == []
    results = evaluate_panels([row])
    for panel in PANELS:
        if panel.available:
            assert results[panel.key].series, panel.key


@pytest.mark.asyncio
async def test_empty_series_from_real_data_fails_the_check() -> None:
    row = await _persisted_row(_GENERATION, **_PRICED)
    # A writer that stopped recording the outcome: the row still applies.
    row["run_context"] = {
        k: v for k, v in row["run_context"].items() if k != "terminal_status"
    }

    failures = check_panels([row])

    assert len(failures) == 1
    assert failures[0].startswith("terminal_outcome:")


def test_missing_counter_stays_unavailable_and_shows_no_series() -> None:
    results = evaluate_panels([_legacy_row()])

    for key in ("duplicate_persist", "replan_rate", "location_ambiguity"):
        assert results[key].available is False
        assert results[key].series == []


def test_latency_ignores_unmeasured_rows_and_counts_them() -> None:
    def measured(ms: int) -> dict[str, Any]:
        return _legacy_row(generation_time_ms=ms, run_context={"terminal_status": "x"})

    rows = [measured(100), measured(200), measured(300), measured(400), _legacy_row()]

    result = evaluate_panels(rows)["latency"]

    assert result.series == [100, 200, 300, 400]  # the 999999 legacy value is out
    assert result.excluded_rows == 1
    assert result.summary["p50_ms"] == 200
    assert result.summary["p95_ms"] == 400


def test_routing_fallback_is_not_applicable_under_haversine() -> None:
    row = _legacy_row(run_context={"routing_mode": "haversine"})

    result = evaluate_panels([row])["routing_fallback"]

    assert result.not_applicable is True
    assert result.series == []
    assert result.summary["rate"] is None  # not applicable is not 0%
    assert not [f for f in check_panels([row]) if f.startswith("routing_fallback")]


def test_routing_fallback_applies_when_osrm_is_in_play() -> None:
    row = _legacy_row(run_context={"routing_mode": "hybrid"}, used_osrm_fallback=True)

    result = evaluate_panels([row])["routing_fallback"]

    assert result.series == [True]
    assert result.summary["rate"] == 1.0


def test_cost_panel_excludes_unpriced_rows_and_counts_them() -> None:
    priced = _legacy_row(
        run_context={"price_basis": {"input_per_million": "2"}},
        token_usage=_USAGE,
        llm_cost_estimate=Decimal("4"),
    )
    unpriced = _legacy_row(run_context={}, token_usage=_USAGE)

    result = evaluate_panels([priced, unpriced])["cost_per_trip"]

    assert result.series == [Decimal("4")]
    assert result.excluded_rows == 1
    assert result.summary["mean"] == Decimal("4")


def test_percentile_of_nothing_is_none_not_zero() -> None:
    assert percentile([], 50) is None


def test_osrm_modes_match_the_routing_provider_constants() -> None:
    assert OSRM_ROUTING_MODES == {
        routing_provider._ROUTING_BACKEND_OSRM,
        routing_provider._ROUTING_BACKEND_HYBRID,
    }


def test_dashboard_doc_lists_every_panel_with_its_source_and_status() -> None:
    doc = (ROOT / "docs" / "v8.2" / "ops_dashboards.md").read_text(encoding="utf-8")

    for panel in PANELS:
        assert panel.title in doc, panel.title
        assert panel.source in doc, panel.source
        line = next(ln for ln in doc.splitlines() if panel.title in ln)
        assert ("unavailable" in line.lower()) == (not panel.available), panel.key


def _fake_factory() -> Any:
    @asynccontextmanager
    async def _session() -> Any:
        yield MagicMock()

    return lambda: _session()


@pytest.mark.asyncio
async def test_check_script_exit_codes() -> None:
    good = SimpleNamespace(
        **(await _persisted_row(_GENERATION, **_PRICED)),
    )
    bad_context = {
        k: v for k, v in good.run_context.items() if k != "routing_mode"
    }
    bad = SimpleNamespace(**{**vars(good), "run_context": bad_context})

    async def run_with(rows: list[Any]) -> int:
        with (
            patch.object(check_dashboards, "get_session_factory", _fake_factory),
            patch.object(
                check_dashboards.EvaluationRepository,
                "list_recent",
                AsyncMock(return_value=rows),
            ),
        ):
            return await check_dashboards.run(10)

    assert await run_with([good]) == check_dashboards.EXIT_OK
    assert await run_with([bad]) == check_dashboards.EXIT_PANEL_FAILED
    # An empty database proves nothing, so it never reads as a pass.
    assert await run_with([]) == check_dashboards.EXIT_NO_ROWS
