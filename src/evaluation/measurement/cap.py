"""Recommended daily spend cap derivation. Pure; never writes settings."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.evaluation.measurement.aggregates import UNMEASURED


def derive_spend_cap(
    *,
    cost_per_trip: Any,
    expected_daily_volume: Decimal | float | int,
    headroom: Decimal | float | int,
    cost_source: str,
    volume_source: str,
    headroom_source: str,
) -> dict[str, Any]:
    """Return recommendation or refusal. Does not enable the spend cap."""
    volume = Decimal(str(expected_daily_volume))
    factor = Decimal(str(headroom))
    inputs = {
        "cost_per_trip": cost_per_trip,
        "expected_daily_volume": str(volume),
        "headroom": str(factor),
        "cost_source": cost_source,
        "volume_source": volume_source,
        "headroom_source": headroom_source,
    }
    if cost_per_trip in (None, UNMEASURED, "unpriced"):
        return {
            "ok": False,
            "reason": "cost per trip is unmeasured or unpriced",
            "inputs": inputs,
            "recommended_cap": None,
        }
    try:
        cost = Decimal(str(cost_per_trip))
    except Exception:
        return {
            "ok": False,
            "reason": "cost per trip is not numeric",
            "inputs": inputs,
            "recommended_cap": None,
        }
    if cost <= 0:
        return {
            "ok": False,
            "reason": "cost per trip is zero or negative",
            "inputs": inputs,
            "recommended_cap": None,
        }
    if volume <= 0 or factor <= 0:
        return {
            "ok": False,
            "reason": "volume and headroom must be positive",
            "inputs": inputs,
            "recommended_cap": None,
        }
    recommended = cost * volume * factor
    return {
        "ok": True,
        "reason": None,
        "inputs": inputs,
        "recommended_cap": str(recommended),
    }
