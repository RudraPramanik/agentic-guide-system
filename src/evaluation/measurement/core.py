"""Percentiles, rates, agreement, and tolerance derivation. Pure."""

from __future__ import annotations

import math
from typing import Any

from src.evaluation.measurement.constants import PERCENTILE_MIN_OBSERVATIONS


def nearest_rank_percentile(values: list[float], percentile: float) -> float | None:
    """Nearest-rank percentile in [0, 100]. None when below the sample floor."""
    if percentile < 0 or percentile > 100:
        raise ValueError("percentile must be between 0 and 100")
    if len(values) < PERCENTILE_MIN_OBSERVATIONS:
        return None
    ordered = sorted(values)
    # Nearest rank: ceil(p/100 * n), 1-indexed, clamped to n.
    rank = max(1, min(len(ordered), math.ceil(percentile / 100.0 * len(ordered))))
    return float(ordered[rank - 1])


def rate(true_count: int, total: int) -> float | None:
    """true_count / total, or None when total is 0."""
    if total <= 0:
        return None
    if true_count < 0 or true_count > total:
        raise ValueError("true_count must be between 0 and total")
    return true_count / total


def agree_within_tolerance(
    left: float | None,
    right: float | None,
    tolerance: float | None,
) -> bool:
    """True when both are numbers and |left-right| <= tolerance * max(|left|,|right|,1e-12).

    Relative spread against the larger magnitude. Missing values or missing
    tolerance never agree.
    """
    if left is None or right is None or tolerance is None:
        return False
    if math.isnan(left) or math.isnan(right) or math.isnan(tolerance):
        return False
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")
    scale = max(abs(left), abs(right), 1e-12)
    return abs(left - right) <= tolerance * scale


def derive_tolerance(values: list[float]) -> float:
    """Max pairwise relative spread. Requires at least three values."""
    if len(values) < 3:
        raise ValueError("derive_tolerance requires at least three values")
    if any(math.isnan(v) for v in values):
        raise ValueError("derive_tolerance rejects NaN")
    worst = 0.0
    for i, left in enumerate(values):
        for right in values[i + 1 :]:
            scale = max(abs(left), abs(right), 1e-12)
            worst = max(worst, abs(left - right) / scale)
    return worst


def metric_values_from_artifacts(
    artifacts: list[dict[str, Any]], metric: str
) -> list[float]:
    """Pull a numeric metric from measurement artifacts. Skips missing/null."""
    found: list[float] = []
    for art in artifacts:
        metrics = art.get("metrics") if isinstance(art, dict) else None
        if not isinstance(metrics, dict):
            continue
        value = metrics.get(metric)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            found.append(float(value))
    return found
