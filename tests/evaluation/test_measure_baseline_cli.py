"""Measure CLI, promote path, derive-tolerance, and doc drift."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from src.evaluation.measurement.doc_block import (
    block_matches_cells,
    replace_measured_cells_block,
)
from src.evaluation.measurement.promote import promote_cell

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "measure_baseline.py"


def _run(args: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _sample_rows(n: int = 20) -> list[dict]:
    rows = []
    for i in range(n):
        rows.append(
            {
                "id": f"r{i}",
                "generation_time_ms": 1000 + i * 10,
                "llm_model": "test-model",
                "run_context": {
                    "routing_mode": "haversine",
                    "enabled_flags": [],
                },
                "used_geo_fallback": False,
                "used_osrm_fallback": False,
                "token_usage": {},
                "llm_cost_estimate": None,
                "tool_loop_count": 1,
            }
        )
    return rows


def test_measure_identical_inputs_identical_metrics(tmp_path: Path) -> None:
    rows_path = tmp_path / "rows.json"
    rows_path.write_text(json.dumps(_sample_rows()), encoding="utf-8")
    out1 = tmp_path / "a.json"
    out2 = tmp_path / "b.json"
    r1 = _run(["--from-json", str(rows_path), "--out", str(out1)])
    r2 = _run(["--from-json", str(rows_path), "--out", str(out2)])
    assert r1.returncode == 0, r1.stderr
    assert r2.returncode == 0, r2.stderr
    a = json.loads(out1.read_text(encoding="utf-8"))
    b = json.loads(out2.read_text(encoding="utf-8"))
    assert a["metrics"] == b["metrics"]
    assert a["partition"] == b["partition"]
    assert a["excluded_legacy_rows"] == b["excluded_legacy_rows"]


def test_measure_from_json_does_not_need_db(tmp_path: Path) -> None:
    rows_path = tmp_path / "rows.json"
    rows_path.write_text(json.dumps(_sample_rows(5)), encoding="utf-8")
    out = tmp_path / "out.json"
    result = _run(["--from-json", str(rows_path), "--out", str(out)])
    assert result.returncode == 0, result.stderr
    art = json.loads(out.read_text(encoding="utf-8"))
    assert "git_sha" in art
    assert "timestamp" in art
    assert art["window"].startswith("from-json:")
    assert art["partition_count"] >= 1


def test_derive_tolerance_refuses_fewer_than_three(tmp_path: Path) -> None:
    arts = []
    for i in range(2):
        p = tmp_path / f"m{i}.json"
        p.write_text(
            json.dumps({"metrics": {"p50_latency_ms": 1000 + i}}),
            encoding="utf-8",
        )
        arts.append(str(p))
    result = _run(["--derive-tolerance", *arts, "--metric", "p50_latency_ms"])
    assert result.returncode == 2
    assert "refuse" in result.stderr.lower()


def test_derive_tolerance_prints_and_writes_nothing(tmp_path: Path) -> None:
    arts = []
    for i, v in enumerate([1000.0, 1100.0, 1050.0]):
        p = tmp_path / f"m{i}.json"
        p.write_text(json.dumps({"metrics": {"p50_latency_ms": v}}), encoding="utf-8")
        arts.append(str(p))
    before_names = {p.name for p in tmp_path.iterdir()}
    result = _run(["--derive-tolerance", *arts, "--metric", "p50_latency_ms"])
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["wrote"] is False
    assert payload["proposed_tolerance"] is not None
    assert {p.name for p in tmp_path.iterdir()} == before_names


def test_promote_refuses_disagreement(tmp_path: Path) -> None:
    left = tmp_path / "left.json"
    right = tmp_path / "right.json"
    left.write_text(
        json.dumps(
            {
                "metrics": {"p50_latency_ms": 1000, "observation_count": 20},
                "partition": {"routing_mode": "haversine"},
            }
        ),
        encoding="utf-8",
    )
    right.write_text(
        json.dumps(
            {
                "metrics": {"p50_latency_ms": 5000, "observation_count": 20},
                "partition": {"routing_mode": "haversine"},
            }
        ),
        encoding="utf-8",
    )
    cells = tmp_path / "cells.json"
    cells.write_text(json.dumps({"version": 1, "cells": {}}), encoding="utf-8")
    result = _run(
        [
            "--promote",
            "--metric",
            "p50_latency_ms",
            "--left",
            str(left),
            "--right",
            str(right),
            "--tolerance",
            "0.05",
            "--cells",
            str(cells),
        ]
    )
    assert result.returncode == 2
    assert json.loads(cells.read_text(encoding="utf-8"))["cells"] == {}


def test_promote_cell_pure_agrees() -> None:
    cell = promote_cell(
        metric="p50_latency_ms",
        left=1000.0,
        right=1010.0,
        tolerance=0.05,
        left_path="a.json",
        right_path="b.json",
        partition={"routing_mode": "haversine"},
        observation_count=20,
        measurement_date="2026-12-03",
    )
    assert cell["status"] == "measured"
    assert cell["value"] == 1000.0


def test_measured_cells_doc_drift() -> None:
    cells_path = ROOT / "evals" / "baselines" / "measured_cells.json"
    doc_path = ROOT / "docs" / "v8.2" / "baseline_metrics.md"
    cells = json.loads(cells_path.read_text(encoding="utf-8"))
    doc = doc_path.read_text(encoding="utf-8")
    assert block_matches_cells(doc, cells), (
        "docs/v8.2/baseline_metrics.md measured-cells block drifted from "
        "evals/baselines/measured_cells.json — run measure_baseline --sync-doc"
    )
    # Sanity: a mutated doc would fail
    mutated = doc.replace("<!-- measured-cells:start -->", "<!-- measured-cells:start -->\nx")
    if "<!-- measured-cells:start -->" in doc:
        assert block_matches_cells(mutated, cells) is False or mutated == doc


def test_replace_block_keeps_markers() -> None:
    cells = {"version": 1, "cells": {}}
    text = "# H\n\n<!-- measured-cells:start -->\nold\n<!-- measured-cells:end -->\n\n## Next\n"
    out = replace_measured_cells_block(text, cells)
    assert block_matches_cells(out, cells)
    assert "## Next" in out
