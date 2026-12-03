"""Schema-v2 golden suite inventory — no LLM, network, or database I/O."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from src.evaluation.golden import CASE_TYPES, GoldenCaseError, load_golden_cases

# Blueprint §11.2 S2 minima (Slice 8 entry).
MIN_NON_QUARANTINED_CASES = 24
MIN_DESTINATIONS = 3

# Blueprint §11.2 composition minima (non-quarantined).
COMPOSITION_MINIMA: dict[str, int] = {
    "landmark_vs_city": 4,
    "ambiguous_name": 3,
    "map_pin_radius": 2,
    "neighborhood_or_address": 2,
    "sparse_data": 3,
    "multi_day": 4,
    "duplicate_prone": 3,
    "routing_failure": 2,
    "llm_unavailable": 2,
    "over_travel_budget": 2,
    "unknown_opening_hours": 2,
    "guide_suggestion": 2,
}


def iter_schema_v2_folders(golden_root: Path) -> list[Path]:
    """Destination folders that contain schema-v2 itinerary JSON (not location/retrieval)."""
    if not golden_root.is_dir():
        return []
    skip = {"location", "retrieval"}
    folders: list[Path] = []
    for path in sorted(golden_root.iterdir()):
        if not path.is_dir() or path.name in skip:
            continue
        if any(path.glob("*.json")):
            folders.append(path)
    return folders


def load_all_schema_v2_cases(golden_root: Path) -> list[dict[str, Any]]:
    """Load every schema-v2 case under golden_root destination folders."""
    cases: list[dict[str, Any]] = []
    for folder in iter_schema_v2_folders(golden_root):
        cases.extend(load_golden_cases(folder))
    return cases


def inventory_schema_v2(golden_root: Path) -> dict[str, Any]:
    """Count non-quarantined cases, destinations, composition gaps, undersized flag."""
    try:
        cases = load_all_schema_v2_cases(golden_root)
    except GoldenCaseError:
        raise

    non_q = [c for c in cases if c.get("quarantined") is not True]
    destinations = sorted(
        {str(c["destination"]).strip() for c in non_q if c.get("destination")}
    )
    type_counts: Counter[str] = Counter(str(c["case_type"]) for c in non_q)
    gaps: dict[str, int] = {}
    for case_type, minimum in COMPOSITION_MINIMA.items():
        have = int(type_counts.get(case_type, 0))
        if have < minimum:
            gaps[case_type] = minimum - have

    non_q_count = len(non_q)
    dest_count = len(destinations)
    undersized = non_q_count < MIN_NON_QUARANTINED_CASES or dest_count < MIN_DESTINATIONS

    return {
        "total_loaded": len(cases),
        "non_quarantined_count": non_q_count,
        "destination_count": dest_count,
        "destinations": destinations,
        "case_type_counts": {k: type_counts[k] for k in sorted(type_counts)},
        "composition_gaps": gaps,
        "min_non_quarantined_cases": MIN_NON_QUARANTINED_CASES,
        "min_destinations": MIN_DESTINATIONS,
        "suite_undersized": undersized,
        "known_case_types": sorted(CASE_TYPES),
    }


def suite_undersized_marker(inventory: dict[str, Any]) -> str | None:
    """Return the report marker string when the suite is undersized."""
    if inventory.get("suite_undersized"):
        return "SUITE_UNDERSIZED"
    return None
