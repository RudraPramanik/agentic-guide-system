"""Rollout gate check over recorded evidence. Pure; never mutates inputs."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from src.evaluation.measurement.aggregates import UNMEASURED


def _drill_passed(artifacts: list[dict[str, Any]], required: str) -> bool:
    for art in artifacts:
        if not isinstance(art, dict) or art.get("outcome") != "pass":
            continue
        if art.get("drill") == required or art.get("catalog") == required:
            return True
        passed = art.get("drills_passed") or []
        if isinstance(passed, list) and required in passed:
            return True
    return False


def _catalog_code_satisfied(dependencies: dict[str, Any], required: str) -> bool:
    """True when reviewed catalog marks this dependency as code-verified (not a live drill)."""
    catalog = dependencies.get("drill_catalog")
    if not isinstance(catalog, dict):
        return False
    entry = catalog.get(required)
    if not isinstance(entry, dict):
        return False
    return (
        entry.get("status") == "exists"
        and str(entry.get("satisfied_by") or "") == "code"
    )


def check_rollout_gate(
    *,
    flag: str,
    stage: str,
    dependencies: dict[str, Any],
    measured_cells: dict[str, Any],
    drill_artifacts: list[dict[str, Any]],
    suite_inventory: dict[str, Any] | None,
    hard_gates_ok: bool,
) -> dict[str, Any]:
    """Return {decision: advance|hold, reasons: [...]}. Never edits dependencies."""
    reasons: list[str] = []
    flags = dependencies.get("flags") if isinstance(dependencies, dict) else None
    if not isinstance(flags, dict) or flag not in flags:
        return {
            "decision": "hold",
            "reasons": [f"unknown flag {flag}"],
            "flag": flag,
            "stage": stage,
        }

    if flag == "REASONING_LAYER_ENABLED":
        reasons.append("ADR-013 stay off")

    flag_spec = flags[flag]
    stages = flag_spec.get("stages") if isinstance(flag_spec, dict) else None
    stage_spec = stages.get(stage) if isinstance(stages, dict) else None
    if not isinstance(stage_spec, dict):
        reasons.append(f"unknown stage {stage} for {flag}")
        return {
            "decision": "hold",
            "reasons": reasons,
            "flag": flag,
            "stage": stage,
        }

    if not hard_gates_ok:
        reasons.append("§11.3 hard gate failed")

    if suite_inventory and suite_inventory.get("suite_undersized"):
        reasons.append("suite undersized")

    cells = measured_cells.get("cells") if isinstance(measured_cells, dict) else {}
    if not isinstance(cells, dict):
        cells = {}
    for cell_name in stage_spec.get("required_cells") or []:
        cell = cells.get(str(cell_name))
        status = cell.get("status") if isinstance(cell, dict) else None
        if status != "measured":
            reasons.append(f"unmeasured cell {cell_name}")

    required_drills = [str(d) for d in (stage_spec.get("required_drills") or [])]
    for drill in required_drills:
        if drill.endswith(":pending") or drill.startswith("pending:"):
            reasons.append(f"drill pending {drill}")
            continue
        if _catalog_code_satisfied(dependencies, drill):
            continue
        if not _drill_passed(drill_artifacts, drill):
            reasons.append(f"missing or failed drill {drill}")

    decision = "hold" if reasons else "advance"
    return {
        "decision": decision,
        "reasons": reasons,
        "flag": flag,
        "stage": stage,
        # Prove the checker did not mutate the dependency document.
        "dependencies_fingerprint": deepcopy(dependencies),
    }


def cell_is_measured(measured_cells: dict[str, Any], name: str) -> bool:
    cells = measured_cells.get("cells") if isinstance(measured_cells, dict) else {}
    if not isinstance(cells, dict):
        return False
    cell = cells.get(name)
    return isinstance(cell, dict) and cell.get("status") == "measured"


def cell_status(measured_cells: dict[str, Any], name: str) -> str:
    cells = measured_cells.get("cells") if isinstance(measured_cells, dict) else {}
    if not isinstance(cells, dict):
        return UNMEASURED
    cell = cells.get(name)
    if not isinstance(cell, dict):
        return UNMEASURED
    return str(cell.get("status") or UNMEASURED)
