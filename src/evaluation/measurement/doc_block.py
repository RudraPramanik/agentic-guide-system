"""Render the marked measured-cells block for baseline_metrics.md. Pure."""

from __future__ import annotations

import json
from typing import Any

DOC_BLOCK_START = "<!-- measured-cells:start -->"
DOC_BLOCK_END = "<!-- measured-cells:end -->"


def render_measured_cells_block(cells: dict[str, Any]) -> str:
    """Markdown table between markers. Stable key order for drift tests."""
    lines = [
        DOC_BLOCK_START,
        "",
        "| Metric | Status | Value | Observations | Tolerance | Evidence |",
        "|---|---|---|---|---|---|",
    ]
    entries = cells.get("cells") if isinstance(cells, dict) else None
    if not isinstance(entries, dict):
        entries = {}
    for name in sorted(entries):
        cell = entries[name]
        if not isinstance(cell, dict):
            continue
        status = str(cell.get("status") or "unmeasured")
        value = cell.get("value")
        value_s = "—" if value is None else str(value)
        if status == "not_applicable":
            value_s = "not_applicable"
        obs = cell.get("observation_count")
        obs_s = "—" if obs is None else str(obs)
        tol = cell.get("tolerance")
        tol_s = "—" if tol is None else str(tol)
        paths = cell.get("run_paths") or []
        evidence = ", ".join(str(p) for p in paths) if paths else "—"
        lines.append(
            f"| {name} | {status} | {value_s} | {obs_s} | {tol_s} | {evidence} |"
        )
    if not entries:
        lines.append("| _(none)_ | unmeasured | — | — | — | — |")
    lines.extend(["", DOC_BLOCK_END, ""])
    return "\n".join(lines)


def replace_measured_cells_block(doc: str, cells: dict[str, Any]) -> str:
    """Replace or append the marked block in a markdown document."""
    block = render_measured_cells_block(cells).rstrip() + "\n"
    start = doc.find(DOC_BLOCK_START)
    end = doc.find(DOC_BLOCK_END)
    if start >= 0 and end >= 0 and end > start:
        end_line = end + len(DOC_BLOCK_END)
        return doc[:start] + block + doc[end_line:].lstrip("\n")
    return doc.rstrip() + "\n\n## Measured cells (generated)\n\n" + block


def block_matches_cells(doc: str, cells: dict[str, Any]) -> bool:
    """True when the doc's marked block equals a fresh render of cells."""
    expected = render_measured_cells_block(cells).strip()
    start = doc.find(DOC_BLOCK_START)
    end = doc.find(DOC_BLOCK_END)
    if start < 0 or end < 0 or end < start:
        return False
    actual = doc[start : end + len(DOC_BLOCK_END)].strip()
    return actual == expected


def cells_fingerprint(cells: dict[str, Any]) -> str:
    """Stable JSON for tests."""
    return json.dumps(cells, sort_keys=True, separators=(",", ":"))
