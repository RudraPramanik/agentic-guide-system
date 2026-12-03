"""Partition rows and compute measured metrics. Pure over row dicts."""

from __future__ import annotations

from typing import Any

from src.evaluation.measurement.constants import PERCENTILE_MIN_OBSERVATIONS
from src.evaluation.measurement.core import nearest_rank_percentile, rate
from src.travel_engine.findings import Severity, _RULES

NOT_APPLICABLE = "not_applicable"
UNMEASURED = "unmeasured"
INSUFFICIENT_SAMPLES = "insufficient_samples"


def partition_key(row: dict[str, Any]) -> tuple[str, tuple[str, ...], str] | None:
    """(routing_mode, sorted enabled flag names, model) or None when no run_context."""
    context = row.get("run_context")
    if not isinstance(context, dict):
        return None
    routing = context.get("routing_mode")
    if not isinstance(routing, str) or not routing:
        return None
    flags = context.get("flags_in_effect")
    enabled: list[str] = []
    if isinstance(flags, dict):
        enabled = sorted(name for name, on in flags.items() if on is True)
    model = str(row.get("llm_model") or context.get("llm_model") or "")
    if not model:
        return None
    return (routing, tuple(enabled), model)


def exclude_legacy_rows(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Keep rows with a partition key. Return (kept, excluded_count)."""
    kept: list[dict[str, Any]] = []
    excluded = 0
    for row in rows:
        if partition_key(row) is None:
            excluded += 1
        else:
            kept.append(row)
    return kept, excluded


def group_by_partition(
    rows: list[dict[str, Any]],
) -> dict[tuple[str, tuple[str, ...], str], list[dict[str, Any]]]:
    """Split kept rows by partition. Does not pool."""
    kept, _excluded = exclude_legacy_rows(rows)
    groups: dict[tuple[str, tuple[str, ...], str], list[dict[str, Any]]] = {}
    for row in kept:
        key = partition_key(row)
        if key is None:
            continue
        groups.setdefault(key, []).append(row)
    return groups


def _percentile_or_status(values: list[float], percentile: float) -> float | str:
    result = nearest_rank_percentile(values, percentile)
    if result is None:
        return INSUFFICIENT_SAMPLES
    return result


def _llm_calls(row: dict[str, Any]) -> int | None:
    usage = row.get("token_usage")
    if isinstance(usage, dict) and usage.get("call_count") is not None:
        return int(usage["call_count"])
    if row.get("tool_loop_count") is not None:
        return int(row["tool_loop_count"])
    return None


def _tokens(row: dict[str, Any]) -> int | None:
    usage = row.get("token_usage")
    if isinstance(usage, dict) and usage.get("total_tokens") is not None:
        return int(usage["total_tokens"])
    return None


def _cost(row: dict[str, Any]) -> float | None:
    value = row.get("llm_cost_estimate")
    if value is None:
        return None
    return float(value)


def _has_critical_findings(row: dict[str, Any]) -> bool:
    context = row.get("run_context") if isinstance(row.get("run_context"), dict) else {}
    codes = context.get("validator_finding_codes") or []
    if not isinstance(codes, list):
        return False
    for code in codes:
        rule = _RULES.get(str(code))
        if rule is not None and rule[0] == Severity.CRITICAL:
            return True
    return False


def aggregate_partition(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute metrics for one partition. Caller must not mix partitions."""
    if not rows:
        raise ValueError("aggregate_partition requires at least one row")
    key = partition_key(rows[0])
    if key is None:
        raise ValueError("rows must have run_context")
    for row in rows[1:]:
        if partition_key(row) != key:
            raise ValueError("mixed partitions are not pooled")

    routing, enabled_flags, model = key
    n = len(rows)

    durations = [
        float(row["generation_time_ms"])
        for row in rows
        if isinstance(row.get("generation_time_ms"), (int, float))
        and int(row["generation_time_ms"]) > 0
    ]
    calls = [c for c in (_llm_calls(row) for row in rows) if c is not None]
    tokens = [t for t in (_tokens(row) for row in rows) if t is not None]
    costs = [c for c in (_cost(row) for row in rows) if c is not None]

    geo_true = sum(1 for row in rows if row.get("used_geo_fallback") is True)
    osrm_true = sum(1 for row in rows if row.get("used_osrm_fallback") is True)
    critical_true = sum(1 for row in rows if _has_critical_findings(row))

    metrics: dict[str, Any] = {
        "observation_count": n,
        "p50_latency_ms": _percentile_or_status(durations, 50) if durations else UNMEASURED,
        "p95_latency_ms": _percentile_or_status(durations, 95) if durations else UNMEASURED,
        "latency_sample_count": len(durations),
        "llm_calls_per_trip": (
            sum(calls) / len(calls) if calls else UNMEASURED
        ),
        "tokens_per_trip": (sum(tokens) / len(tokens) if tokens else UNMEASURED),
        "cost_per_trip": (sum(costs) / len(costs) if costs else UNMEASURED),
        "geo_fallback_rate": rate(geo_true, n),
        "invalid_trip_rate": rate(critical_true, n),
        "percentile_min_observations": PERCENTILE_MIN_OBSERVATIONS,
    }

    if routing == "haversine":
        metrics["osrm_fallback_rate"] = NOT_APPLICABLE
    else:
        metrics["osrm_fallback_rate"] = rate(osrm_true, n)

    return {
        "partition": {
            "routing_mode": routing,
            "enabled_flags": list(enabled_flags),
            "model": model,
        },
        "metrics": metrics,
    }


def persistence_failure_rate(
    run_rows: list[dict[str, Any]] | None,
) -> float | str:
    """Failures among planner runs. Unmeasured when run tracking rows are absent."""
    if not run_rows:
        return UNMEASURED
    total = len(run_rows)
    failed = sum(
        1
        for row in run_rows
        if str(row.get("status") or "").lower()
        in {"failed", "error", "cancelled"}
        or row.get("failure_code")
    )
    value = rate(failed, total)
    return value if value is not None else UNMEASURED
