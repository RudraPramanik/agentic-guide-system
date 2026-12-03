"""Promote a measured cell only with agreement evidence. Pure."""

from __future__ import annotations

from typing import Any

from src.evaluation.measurement.aggregates import (
    INSUFFICIENT_SAMPLES,
    NOT_APPLICABLE,
    UNMEASURED,
)
from src.evaluation.measurement.core import agree_within_tolerance


def promote_cell(
    *,
    metric: str,
    left: Any,
    right: Any,
    tolerance: float | None,
    left_path: str,
    right_path: str,
    partition: dict[str, Any],
    observation_count: int,
    measurement_date: str,
) -> dict[str, Any]:
    """Return a promoted cell dict, or raise ValueError when promotion is refused."""
    if left in (UNMEASURED, INSUFFICIENT_SAMPLES, NOT_APPLICABLE) or right in (
        UNMEASURED,
        INSUFFICIENT_SAMPLES,
        NOT_APPLICABLE,
    ):
        raise ValueError(f"refuse promote {metric}: value is not a measured number")
    if not isinstance(left, (int, float)) or not isinstance(right, (int, float)):
        raise ValueError(f"refuse promote {metric}: values must be numeric")
    if tolerance is None:
        raise ValueError(f"refuse promote {metric}: no derived tolerance")
    if not agree_within_tolerance(float(left), float(right), tolerance):
        raise ValueError(f"refuse promote {metric}: runs disagree beyond tolerance")
    return {
        "metric": metric,
        "status": "measured",
        "value": float(left),  # either agreeing value; left is canonical
        "partition": partition,
        "observation_count": observation_count,
        "run_paths": [left_path, right_path],
        "tolerance": tolerance,
        "measurement_date": measurement_date,
    }
