"""Schema checks for evals/rollout/flag_dependencies.json."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPS_PATH = ROOT / "evals" / "rollout" / "flag_dependencies.json"
CELLS_PATH = ROOT / "evals" / "baselines" / "measured_cells.json"


KNOWN_CELL_NAMES = {
    "p50_latency_ms",
    "p95_latency_ms",
    "invalid_trip_rate",
    "llm_calls_per_trip",
    "cost_per_trip",
    "duplicate_stop_count",
    "schedule_feasibility",
    "geographic_coherence_km",
    "persistence_failures",
    "osrm_fallback_rate",
    "geo_fallback_rate",
}


def test_flag_dependencies_schema() -> None:
    deps = json.loads(DEPS_PATH.read_text(encoding="utf-8"))
    assert deps.get("version") == 1
    catalog = deps["drill_catalog"]
    assert isinstance(catalog, dict) and catalog
    for drill_id, meta in catalog.items():
        assert isinstance(drill_id, str) and drill_id
        assert meta.get("status") in {"exists", "pending"}
        if meta.get("satisfied_by") is not None:
            assert meta.get("satisfied_by") == "code"
            assert meta.get("status") == "exists"

    flags = deps["flags"]
    assert "REASONING_LAYER_ENABLED" in flags
    assert "LOCATION_V2_ENABLED" in flags

    for flag, spec in flags.items():
        stages = spec["stages"]
        assert isinstance(stages, dict) and stages
        for stage, stage_spec in stages.items():
            for drill in stage_spec.get("required_drills") or []:
                name = str(drill)
                if name.endswith(":pending") or name.startswith("pending:"):
                    base = name.removeprefix("pending:").removesuffix(":pending")
                    assert base in catalog, f"{flag}/{stage} pending drill {name}"
                    continue
                assert name in catalog, f"{flag}/{stage} unknown drill {name}"
            for cell in stage_spec.get("required_cells") or []:
                assert str(cell) in KNOWN_CELL_NAMES, (
                    f"{flag}/{stage} unknown cell {cell}"
                )

    assertion_map = deps.get("assertion_map") or {}
    for drill_id in assertion_map.values():
        assert drill_id in catalog

    fp = catalog["planner_cache_fingerprint"]
    assert fp.get("status") == "exists"
    assert fp.get("satisfied_by") == "code"
    for flag, spec in flags.items():
        for stage, stage_spec in spec["stages"].items():
            for drill in stage_spec.get("required_drills") or []:
                assert str(drill) != "planner_cache_fingerprint:pending", (
                    f"{flag}/{stage} still pending fingerprint"
                )


def test_measured_cells_file_schema() -> None:
    doc = json.loads(CELLS_PATH.read_text(encoding="utf-8"))
    assert doc.get("version") == 1
    assert isinstance(doc.get("cells"), dict)
