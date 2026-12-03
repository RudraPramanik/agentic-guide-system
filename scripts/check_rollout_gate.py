"""Report advance/hold for a flag+stage from recorded evidence. Never edits flags.

Usage:
  python scripts/check_rollout_gate.py --flag LOCATION_V2_ENABLED --stage internal
  python scripts/check_rollout_gate.py --flag LOCATION_V2_ENABLED --stage internal \\
      --drill-artifact evals/drills/resilience-20261202T180105Z.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.measurement.gate import check_rollout_gate  # noqa: E402

DEFAULT_DEPS = ROOT / "evals" / "rollout" / "flag_dependencies.json"
DEFAULT_CELLS = ROOT / "evals" / "baselines" / "measured_cells.json"


def _normalize_drill_artifact(
    raw: dict[str, Any],
    assertion_map: dict[str, str],
) -> dict[str, Any]:
    """Attach drills_passed from assertion names when the catalog map matches."""
    art = dict(raw)
    passed: list[str] = list(art.get("drills_passed") or [])
    for assertion in art.get("assertions") or []:
        if not isinstance(assertion, dict):
            continue
        if assertion.get("outcome") not in {"passed", "pass"}:
            continue
        name = str(assertion.get("name") or "")
        for needle, drill_id in assertion_map.items():
            if needle in name and drill_id not in passed:
                passed.append(drill_id)
    if art.get("outcome") == "pass" and not passed and art.get("drills_passed"):
        passed = list(art["drills_passed"])
    art["drills_passed"] = passed
    return art


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flag", required=True)
    parser.add_argument("--stage", required=True)
    parser.add_argument("--dependencies", type=Path, default=DEFAULT_DEPS)
    parser.add_argument("--cells", type=Path, default=DEFAULT_CELLS)
    parser.add_argument(
        "--drill-artifact",
        action="append",
        default=[],
        dest="drill_artifacts",
    )
    parser.add_argument(
        "--hard-gates-ok",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--suite-undersized",
        action=argparse.BooleanOptionalAction,
        default=False,
    )
    args = parser.parse_args()

    deps = json.loads(args.dependencies.read_text(encoding="utf-8"))
    cells = (
        json.loads(args.cells.read_text(encoding="utf-8"))
        if args.cells.is_file()
        else {"version": 1, "cells": {}}
    )
    assertion_map = deps.get("assertion_map") if isinstance(deps, dict) else {}
    if not isinstance(assertion_map, dict):
        assertion_map = {}
    drills: list[dict[str, Any]] = []
    for path in args.drill_artifacts:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            drills.append(_normalize_drill_artifact(raw, assertion_map))

    result = check_rollout_gate(
        flag=args.flag,
        stage=args.stage,
        dependencies=deps,
        measured_cells=cells,
        drill_artifacts=drills,
        suite_inventory={"suite_undersized": bool(args.suite_undersized)},
        hard_gates_ok=bool(args.hard_gates_ok),
    )
    # Drop the fingerprint clone from stdout; keep decision/reasons.
    out = {
        "decision": result["decision"],
        "reasons": result["reasons"],
        "flag": result["flag"],
        "stage": result["stage"],
        "settings_modified": False,
    }
    print(json.dumps(out, indent=2))
    return 0 if result["decision"] == "advance" else 2


if __name__ == "__main__":
    raise SystemExit(main())
