"""Slice 4 flag-off vs flag-on report comparison. Pure."""

from __future__ import annotations

from typing import Any

from src.evaluation.measurement.core import agree_within_tolerance


# Lower is better for these three.
_LOWER_IS_BETTER = frozenset(
    {"duplicate_stop_count", "geographic_coherence_km", "duplicate_rate"}
)
# Higher is better.
_HIGHER_IS_BETTER = frozenset({"schedule_feasibility"})


def _metric(report: dict[str, Any], name: str) -> float | None:
    metrics = report.get("metrics") if isinstance(report, dict) else None
    if not isinstance(metrics, dict):
        return None
    value = metrics.get(name)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _improved(
    name: str,
    off: float | None,
    on: float | None,
    tolerance: float | None,
) -> bool:
    if off is None or on is None or tolerance is None:
        return False
    # Must move beyond tolerance (not merely disagree inside the band).
    if agree_within_tolerance(off, on, tolerance):
        return False
    if name in _LOWER_IS_BETTER:
        return on < off
    if name in _HIGHER_IS_BETTER:
        return on > off
    return False


def compare_reports(
    off: dict[str, Any],
    on: dict[str, Any],
    tolerances: dict[str, float],
    *,
    hard_gates_ok: bool,
    improvement_metrics: tuple[str, ...] = (
        "duplicate_stop_count",
        "schedule_feasibility",
        "geographic_coherence_km",
    ),
) -> dict[str, Any]:
    """Compare flag-off and flag-on reports. Claim exit only with ≥2 improved."""
    details: list[dict[str, Any]] = []
    improved: list[str] = []
    for name in improvement_metrics:
        off_v = _metric(off, name)
        on_v = _metric(on, name)
        tol = tolerances.get(name)
        ok = _improved(name, off_v, on_v, tol)
        details.append(
            {
                "metric": name,
                "off": off_v,
                "on": on_v,
                "tolerance": tol,
                "improved": ok,
            }
        )
        if ok:
            improved.append(name)

    claimed = hard_gates_ok and len(improved) >= 2
    return {
        "claimed": claimed,
        "hard_gates_ok": hard_gates_ok,
        "improved": improved,
        "improved_count": len(improved),
        "details": details,
    }
