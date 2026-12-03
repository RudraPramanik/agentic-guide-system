"""Hand-computed tests for baseline measurement pure core."""

from __future__ import annotations

import pytest

from src.evaluation.measurement.aggregates import (
    INSUFFICIENT_SAMPLES,
    NOT_APPLICABLE,
    UNMEASURED,
    aggregate_partition,
    exclude_legacy_rows,
    group_by_partition,
    persistence_failure_rate,
)
from src.evaluation.measurement.constants import PERCENTILE_MIN_OBSERVATIONS
from src.evaluation.measurement.core import (
    agree_within_tolerance,
    derive_tolerance,
    nearest_rank_percentile,
)
from src.evaluation.measurement.promote import promote_cell


def _row(
    *,
    routing: str = "haversine",
    flags: dict | None = None,
    model: str = "nvidia_nim/test",
    ms: int = 1000,
    geo: bool = False,
    osrm: bool = False,
    findings: list[str] | None = None,
    tokens: int = 100,
    calls: int = 2,
    cost: float | None = None,
    run_context: bool = True,
) -> dict:
    ctx = None
    if run_context:
        ctx = {
            "routing_mode": routing,
            "flags_in_effect": flags
            or {
                "TRAVEL_ENGINE_V2_ENABLED": False,
                "LOCATION_V2_ENABLED": False,
            },
            "validator_finding_codes": findings or [],
        }
    return {
        "generation_time_ms": ms,
        "llm_model": model,
        "run_context": ctx,
        "used_geo_fallback": geo,
        "used_osrm_fallback": osrm,
        "token_usage": {"total_tokens": tokens, "call_count": calls},
        "llm_cost_estimate": cost,
        "tool_loop_count": calls,
    }


def test_percentile_floor_reason_constant() -> None:
    assert PERCENTILE_MIN_OBSERVATIONS == 20


def test_p95_insufficient_at_19() -> None:
    values = [float(i) for i in range(1, 20)]
    assert nearest_rank_percentile(values, 95) is None


def test_p95_at_20_is_nearest_rank() -> None:
    # 1..20 sorted; ceil(0.95*20)=19 → value 19
    values = [float(i) for i in range(1, 21)]
    assert nearest_rank_percentile(values, 95) == 19.0
    assert nearest_rank_percentile(values, 50) == 10.0


def test_legacy_rows_excluded_and_counted() -> None:
    rows = [_row(), _row(run_context=False), _row()]
    kept, excluded = exclude_legacy_rows(rows)
    assert excluded == 1
    assert len(kept) == 2


def test_mixed_partitions_are_not_pooled() -> None:
    rows = [
        _row(routing="haversine"),
        _row(routing="osrm"),
    ]
    groups = group_by_partition(rows)
    assert len(groups) == 2
    with pytest.raises(ValueError, match="mixed partitions"):
        aggregate_partition(rows)


def test_haversine_osrm_fallback_not_applicable() -> None:
    rows = [_row(routing="haversine", ms=1000 + i) for i in range(20)]
    result = aggregate_partition(rows)
    assert result["metrics"]["osrm_fallback_rate"] == NOT_APPLICABLE


def test_osrm_partition_reports_rate() -> None:
    rows = [
        _row(routing="osrm", osrm=(i % 2 == 0), ms=1000 + i) for i in range(20)
    ]
    result = aggregate_partition(rows)
    assert result["metrics"]["osrm_fallback_rate"] == 0.5


def test_zero_duration_leaves_latency_unmeasured() -> None:
    rows = [_row(ms=0) for _ in range(20)]
    result = aggregate_partition(rows)
    assert result["metrics"]["p50_latency_ms"] == UNMEASURED
    assert result["metrics"]["p95_latency_ms"] == UNMEASURED


def test_latency_insufficient_below_floor() -> None:
    rows = [_row(ms=1000 + i) for i in range(19)]
    result = aggregate_partition(rows)
    assert result["metrics"]["p95_latency_ms"] == INSUFFICIENT_SAMPLES


def test_agreement_and_tolerance() -> None:
    assert agree_within_tolerance(100.0, 105.0, 0.1) is True
    assert agree_within_tolerance(100.0, 130.0, 0.1) is False
    assert agree_within_tolerance(100.0, 105.0, None) is False
    with pytest.raises(ValueError, match="three"):
        derive_tolerance([1.0, 2.0])
    # |100-110| / 110 ≈ 0.0909 is the worst pairwise relative spread.
    assert derive_tolerance([100.0, 110.0, 105.0]) == pytest.approx(10 / 110)


def test_promote_requires_agreement() -> None:
    partition = {"routing_mode": "haversine", "enabled_flags": [], "model": "m"}
    cell = promote_cell(
        metric="p50_latency_ms",
        left=100.0,
        right=101.0,
        tolerance=0.05,
        left_path="a.json",
        right_path="b.json",
        partition=partition,
        observation_count=20,
        measurement_date="2026-12-03",
    )
    assert cell["status"] == "measured"
    assert cell["value"] == 100.0
    with pytest.raises(ValueError, match="disagree"):
        promote_cell(
            metric="p50_latency_ms",
            left=100.0,
            right=200.0,
            tolerance=0.05,
            left_path="a.json",
            right_path="b.json",
            partition=partition,
            observation_count=20,
            measurement_date="2026-12-03",
        )


def test_invalid_trip_rate_uses_critical_codes() -> None:
    rows = [
        _row(findings=["DUPLICATE_STOP"] if i == 0 else [], ms=1000 + i)
        for i in range(20)
    ]
    result = aggregate_partition(rows)
    assert result["metrics"]["invalid_trip_rate"] == pytest.approx(1 / 20)


def test_persistence_failures_unmeasured_without_runs() -> None:
    assert persistence_failure_rate(None) == UNMEASURED
    assert persistence_failure_rate([]) == UNMEASURED
    rate = persistence_failure_rate(
        [{"status": "completed"}, {"status": "failed", "failure_code": "x"}]
    )
    assert rate == pytest.approx(0.5)
