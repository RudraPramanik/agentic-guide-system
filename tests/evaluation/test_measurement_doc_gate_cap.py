"""Doc block, gate checker, compare_reports, and spend-cap derivation."""

from __future__ import annotations

from decimal import Decimal

import pytest

from src.evaluation.measurement.cap import derive_spend_cap
from src.evaluation.measurement.compare import compare_reports
from src.evaluation.measurement.doc_block import (
    DOC_BLOCK_END,
    DOC_BLOCK_START,
    block_matches_cells,
    render_measured_cells_block,
    replace_measured_cells_block,
)
from src.evaluation.measurement.gate import check_rollout_gate


def test_doc_block_round_trip() -> None:
    cells = {
        "version": 1,
        "cells": {
            "p50_latency_ms": {
                "status": "measured",
                "value": 12000,
                "observation_count": 20,
                "tolerance": 0.05,
                "run_paths": ["a.json", "b.json"],
            }
        },
    }
    block = render_measured_cells_block(cells)
    assert DOC_BLOCK_START in block and DOC_BLOCK_END in block
    doc = "# Title\n\n" + block
    assert block_matches_cells(doc, cells)
    drifted = doc.replace("12000", "99999")
    assert block_matches_cells(drifted, cells) is False
    replaced = replace_measured_cells_block("# Title\n\nno markers\n", cells)
    assert block_matches_cells(replaced, cells)


def test_gate_holds_for_reasons() -> None:
    deps = {
        "flags": {
            "LOCATION_V2_ENABLED": {
                "stages": {
                    "internal": {
                        "required_drills": ["qdrant_unavailable"],
                        "required_cells": ["p50_latency_ms"],
                    }
                }
            },
            "REASONING_LAYER_ENABLED": {
                "stages": {"internal": {"required_drills": [], "required_cells": []}}
            },
        }
    }
    cells = {"cells": {}}
    result = check_rollout_gate(
        flag="LOCATION_V2_ENABLED",
        stage="internal",
        dependencies=deps,
        measured_cells=cells,
        drill_artifacts=[],
        suite_inventory={"suite_undersized": True},
        hard_gates_ok=False,
    )
    assert result["decision"] == "hold"
    assert "§11.3 hard gate failed" in result["reasons"]
    assert "suite undersized" in result["reasons"]
    assert "unmeasured cell p50_latency_ms" in result["reasons"]
    assert "missing or failed drill qdrant_unavailable" in result["reasons"]

    reasoning = check_rollout_gate(
        flag="REASONING_LAYER_ENABLED",
        stage="internal",
        dependencies=deps,
        measured_cells={"cells": {}},
        drill_artifacts=[],
        suite_inventory=None,
        hard_gates_ok=True,
    )
    assert reasoning["decision"] == "hold"
    assert "ADR-013 stay off" in reasoning["reasons"]


def test_gate_advance_when_evidence_present() -> None:
    deps = {
        "flags": {
            "LOCATION_V2_ENABLED": {
                "stages": {
                    "internal": {
                        "required_drills": ["qdrant_unavailable"],
                        "required_cells": ["p50_latency_ms"],
                    }
                }
            }
        }
    }
    cells = {
        "cells": {
            "p50_latency_ms": {"status": "measured", "value": 1000},
        }
    }
    drills = [{"outcome": "pass", "drills_passed": ["qdrant_unavailable"]}]
    before = __import__("copy").deepcopy(deps)
    result = check_rollout_gate(
        flag="LOCATION_V2_ENABLED",
        stage="internal",
        dependencies=deps,
        measured_cells=cells,
        drill_artifacts=drills,
        suite_inventory={"suite_undersized": False},
        hard_gates_ok=True,
    )
    assert result["decision"] == "advance"
    assert result["reasons"] == []
    assert deps == before


def test_compare_reports_improvement_rules() -> None:
    off = {
        "metrics": {
            "duplicate_stop_count": 4,
            "schedule_feasibility": 0.8,
            "geographic_coherence_km": 5.0,
        }
    }
    on_inside = {
        "metrics": {
            "duplicate_stop_count": 3.9,
            "schedule_feasibility": 0.81,
            "geographic_coherence_km": 4.9,
        }
    }
    tolerances = {
        "duplicate_stop_count": 0.5,
        "schedule_feasibility": 0.2,
        "geographic_coherence_km": 0.5,
    }
    inside = compare_reports(off, on_inside, tolerances, hard_gates_ok=True)
    assert inside["claimed"] is False
    assert inside["improved_count"] == 0

    on_two = {
        "metrics": {
            "duplicate_stop_count": 1.0,
            "schedule_feasibility": 1.0,
            "geographic_coherence_km": 2.0,
        }
    }
    two = compare_reports(off, on_two, tolerances, hard_gates_ok=True)
    assert two["claimed"] is True
    assert two["improved_count"] >= 2

    one = compare_reports(
        off,
        {
            "metrics": {
                "duplicate_stop_count": 1.0,
                "schedule_feasibility": 0.81,
                "geographic_coherence_km": 4.9,
            }
        },
        tolerances,
        hard_gates_ok=True,
    )
    assert one["claimed"] is False
    assert one["improved_count"] == 1


def test_derive_spend_cap_refusals_and_math() -> None:
    refuse = derive_spend_cap(
        cost_per_trip=None,
        expected_daily_volume=10,
        headroom=1.2,
        cost_source="cells",
        volume_source="ops",
        headroom_source="ops",
    )
    assert refuse["ok"] is False
    zero = derive_spend_cap(
        cost_per_trip=0,
        expected_daily_volume=10,
        headroom=1.2,
        cost_source="cells",
        volume_source="ops",
        headroom_source="ops",
    )
    assert zero["ok"] is False
    ok = derive_spend_cap(
        cost_per_trip=Decimal("0.50"),
        expected_daily_volume=100,
        headroom=Decimal("1.5"),
        cost_source="measured_cells",
        volume_source="product",
        headroom_source="product",
    )
    assert ok["ok"] is True
    assert Decimal(ok["recommended_cap"]) == Decimal("75.00")
