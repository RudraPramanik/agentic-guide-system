"""Ops dashboard panel definitions over persisted evaluation rows. Pure, no I/O.

Each panel names its source field and its applicability rule. Applicability is
decided from facts about the row that do not depend on the panel's own source
field (for example "this row was written with a run context"). That independence
is what lets the check catch a panel whose source key nothing writes: the row
applies, the series is empty, the check fails.

A partition where a panel does not apply shows *not applicable*, never zero.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

Row = Mapping[str, Any]

# Routing modes that call OSRM, so a routing fallback is possible. Kept in step
# with ``get_routing_provider`` by a test that compares against its constants.
OSRM_ROUTING_MODES: frozenset[str] = frozenset({"osrm", "hybrid"})

_P50 = 50
_P95 = 95


def _context(row: Row) -> Mapping[str, Any] | None:
    """The persisted run context, or None for a legacy row that has none."""
    ctx = row.get("run_context")
    return ctx if isinstance(ctx, Mapping) else None


def _usage(row: Row) -> Mapping[str, Any]:
    usage = row.get("token_usage")
    return usage if isinstance(usage, Mapping) else {}


def percentile(values: Sequence[float], q: int) -> float | None:
    """Nearest-rank percentile. None for an empty input, never 0."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]


@dataclass(frozen=True)
class Panel:
    key: str
    title: str
    source: str
    applicability: str
    available: bool = True
    applies: Callable[[Row], bool] = lambda _row: False
    extract: Callable[[Row], Any | None] = lambda _row: None
    summarize: Callable[[list[Any]], dict[str, Any]] = lambda values: {
        "count": len(values)
    }


@dataclass(frozen=True)
class PanelResult:
    key: str
    available: bool
    series: list[Any] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    applicable_rows: int = 0
    excluded_rows: int = 0
    not_applicable: bool = False


def _summ_latency(values: list[Any]) -> dict[str, Any]:
    return {
        "count": len(values),
        "p50_ms": percentile(values, _P50),
        "p95_ms": percentile(values, _P95),
    }


def _summ_rate(values: list[Any]) -> dict[str, Any]:
    return {
        "count": len(values),
        "rate": (sum(1 for v in values if v) / len(values)) if values else None,
    }


def _summ_codes(values: list[Any]) -> dict[str, Any]:
    counts: Counter[str] = Counter()
    for codes in values:
        counts.update(codes)
    return {"count": len(values), "by_code": dict(sorted(counts.items()))}


def _summ_cost(values: list[Any]) -> dict[str, Any]:
    return {
        "count": len(values),
        "mean": (sum(values) / len(values)) if values else None,
    }


def _flags(row: Row) -> Any | None:
    ctx = _context(row)
    value = ctx.get("flags_in_effect") if ctx else None
    return value if isinstance(value, Mapping) and value else None


def _ctx_value(key: str) -> Callable[[Row], Any | None]:
    def read(row: Row) -> Any | None:
        ctx = _context(row)
        return ctx.get(key) if ctx else None

    return read


def _has_context(row: Row) -> bool:
    return _context(row) is not None


def _llm_was_called(row: Row) -> bool:
    calls = _usage(row).get("call_count")
    return isinstance(calls, int) and not isinstance(calls, bool) and calls > 0


def _total_tokens(row: Row) -> Any | None:
    total = _usage(row).get("total_tokens")
    return total if isinstance(total, int) and not isinstance(total, bool) else None


def _priced_with_usage(row: Row) -> bool:
    ctx = _context(row)
    return bool(ctx and ctx.get("price_basis")) and (_total_tokens(row) or 0) > 0


def _measured_ms(row: Row) -> Any | None:
    """A trusted duration exists only on rows that carry a run context."""
    if not _has_context(row):
        return None
    ms = row.get("generation_time_ms")
    return ms if isinstance(ms, int) and not isinstance(ms, bool) else None


def _osrm_possible(row: Row) -> bool:
    ctx = _context(row)
    return bool(ctx and ctx.get("routing_mode") in OSRM_ROUTING_MODES)


def _bool_column(name: str) -> Callable[[Row], Any | None]:
    def read(row: Row) -> Any | None:
        value = row.get(name)
        return value if isinstance(value, bool) else None

    return read


def _list_context(key: str) -> Callable[[Row], Any | None]:
    def read(row: Row) -> Any | None:
        ctx = _context(row)
        value = ctx.get(key) if ctx else None
        return list(value) if isinstance(value, list) and value else None

    return read


def _non_empty_context_list(key: str) -> Callable[[Row], bool]:
    def applies(row: Row) -> bool:
        ctx = _context(row)
        value = ctx.get(key) if ctx else None
        return isinstance(value, list) and bool(value)

    return applies


def _cost(row: Row) -> Any | None:
    value = row.get("llm_cost_estimate")
    return value if value is not None else None


PANELS: tuple[Panel, ...] = (
    Panel(
        key="terminal_outcome",
        title="Generate terminal outcome",
        source="run_context.terminal_status",
        applicability="rows with a run context",
        applies=_has_context,
        extract=_ctx_value("terminal_status"),
    ),
    Panel(
        key="flags_in_effect",
        title="Flags in effect",
        source="run_context.flags_in_effect",
        applicability="rows with a run context",
        applies=_has_context,
        extract=_flags,
    ),
    Panel(
        key="routing_mode",
        title="Routing mode",
        source="run_context.routing_mode",
        applicability="rows with a run context",
        applies=_has_context,
        extract=_ctx_value("routing_mode"),
    ),
    Panel(
        key="tokens_per_trip",
        title="Tokens per trip",
        source="token_usage.total_tokens",
        applicability="rows where the gateway made at least one call (call_count > 0)",
        applies=_llm_was_called,
        extract=_total_tokens,
    ),
    Panel(
        key="abort_rate",
        title="Abort rate",
        source="abort_triggered",
        applicability="every row",
        applies=lambda _row: True,
        extract=_bool_column("abort_triggered"),
        summarize=_summ_rate,
    ),
    Panel(
        key="latency",
        title="p50 / p95 latency",
        source="generation_time_ms",
        applicability="rows with a run context (measured duration); others are excluded and counted",
        applies=_has_context,
        extract=_measured_ms,
        summarize=_summ_latency,
    ),
    Panel(
        key="cost_per_trip",
        title="Cost per trip",
        source="llm_cost_estimate (price basis in run_context.price_basis)",
        applicability="priced rows whose usage was reported; unpriced rows are excluded and counted",
        applies=_priced_with_usage,
        extract=_cost,
        summarize=_summ_cost,
    ),
    Panel(
        key="routing_fallback",
        title="Routing (OSRM) fallback rate",
        source="used_osrm_fallback",
        applicability="rows whose routing mode calls OSRM (osrm, hybrid); not applicable under haversine",
        applies=_osrm_possible,
        extract=_bool_column("used_osrm_fallback"),
        summarize=_summ_rate,
    ),
    Panel(
        key="geo_fallback",
        title="Geo fallback rate",
        source="used_geo_fallback",
        applicability="every row",
        applies=lambda _row: True,
        extract=_bool_column("used_geo_fallback"),
        summarize=_summ_rate,
    ),
    Panel(
        key="validator_findings",
        title="Validator findings by code",
        source="run_context.validator_finding_codes",
        applicability="rows that recorded at least one finding; otherwise not applicable",
        applies=_non_empty_context_list("validator_finding_codes"),
        extract=_list_context("validator_finding_codes"),
        summarize=_summ_codes,
    ),
    Panel(
        key="soft_fallbacks",
        title="Soft fallback reasons",
        source="run_context.soft_fallbacks",
        applicability="rows that recorded at least one soft fallback; otherwise not applicable",
        applies=_non_empty_context_list("soft_fallbacks"),
        extract=_list_context("soft_fallbacks"),
        summarize=_summ_codes,
    ),
    Panel(
        key="location_ambiguity",
        title="Location ambiguity / search-area mismatch",
        source="none persisted",
        applicability="unavailable",
        available=False,
    ),
    Panel(
        key="replan_rate",
        title="Replan rate",
        source="none aggregated (tool_trace export not built)",
        applicability="unavailable",
        available=False,
    ),
    Panel(
        key="duplicate_persist",
        title="Duplicate-persist attempts",
        source="no counter exists",
        applicability="unavailable",
        available=False,
    ),
)


def evaluate_panel(panel: Panel, rows: Sequence[Row]) -> PanelResult:
    """One panel over a set of rows. Unavailable panels never produce a series."""
    if not panel.available:
        return PanelResult(key=panel.key, available=False)
    applicable = [row for row in rows if panel.applies(row)]
    series = [v for v in (panel.extract(row) for row in applicable) if v is not None]
    return PanelResult(
        key=panel.key,
        available=True,
        series=series,
        summary=panel.summarize(series),
        applicable_rows=len(applicable),
        excluded_rows=len(rows) - len(applicable),
        not_applicable=bool(rows) and not applicable,
    )


def evaluate_panels(rows: Sequence[Row]) -> dict[str, PanelResult]:
    return {panel.key: evaluate_panel(panel, rows) for panel in PANELS}


def check_panels(rows: Sequence[Row]) -> list[str]:
    """Failures for a set of real, persisted rows. Empty list means the check passes.

    A failure is an available panel whose applicable rows produced no series (its
    source is missing from data that should carry it). An unavailable panel that
    somehow carries a series also fails, since it would be a fabricated panel.
    """
    failures: list[str] = []
    for panel in PANELS:
        result = evaluate_panel(panel, rows)
        if not panel.available:
            if result.series:
                failures.append(f"{panel.key}: unavailable panel returned a series")
            continue
        if result.applicable_rows > 0 and not result.series:
            failures.append(
                f"{panel.key}: {result.applicable_rows} applicable row(s) but empty "
                f"series (source {panel.source})"
            )
    return failures


def row_from_evaluation(evaluation: Any) -> dict[str, Any]:
    """Plain dict view of a ``TripEvaluation`` for the pure functions above."""
    return {
        "abort_triggered": evaluation.abort_triggered,
        "generation_time_ms": evaluation.generation_time_ms,
        "token_usage": evaluation.token_usage,
        "llm_cost_estimate": evaluation.llm_cost_estimate,
        "used_geo_fallback": evaluation.used_geo_fallback,
        "used_osrm_fallback": evaluation.used_osrm_fallback,
        "run_context": evaluation.run_context,
    }
