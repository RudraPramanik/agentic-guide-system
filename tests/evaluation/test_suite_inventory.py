"""Schema-v2 suite inventory and SUITE_UNDERSIZED marker."""

from __future__ import annotations

import json
from pathlib import Path

from src.evaluation.suite_inventory import (
    COMPOSITION_MINIMA,
    MIN_DESTINATIONS,
    MIN_NON_QUARANTINED_CASES,
    inventory_schema_v2,
    suite_undersized_marker,
)


def _write_case(
    folder: Path,
    *,
    case_id: str,
    destination: str,
    case_type: str = "itinerary_preference",
    quarantined: bool = False,
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 2,
        "id": case_id,
        "destination": destination,
        "raw_input": "3 days",
        "case_type": case_type,
        "labels": [destination.lower()],
        "quarantined": quarantined,
        "assertions": {"validation_passed": True},
    }
    if quarantined:
        payload["quarantine_owner"] = "test"
    (folder / f"{case_id}.json").write_text(
        json.dumps(payload) + "\n",
        encoding="utf-8",
    )


def test_undersized_when_below_minima(tmp_path: Path) -> None:
    golden = tmp_path / "golden"
    _write_case(golden / "only", case_id="a-001", destination="OnlyTown")
    inv = inventory_schema_v2(golden)
    assert inv["non_quarantined_count"] == 1
    assert inv["destination_count"] == 1
    assert inv["suite_undersized"] is True
    assert suite_undersized_marker(inv) == "SUITE_UNDERSIZED"


def test_meets_minima_omits_marker(tmp_path: Path) -> None:
    golden = tmp_path / "golden"
    destinations = [f"Dest{i}" for i in range(MIN_DESTINATIONS)]
    for i in range(MIN_NON_QUARANTINED_CASES):
        dest = destinations[i % len(destinations)]
        _write_case(
            golden / dest.lower(),
            case_id=f"c-{i:03d}",
            destination=dest,
        )
    inv = inventory_schema_v2(golden)
    assert inv["non_quarantined_count"] >= MIN_NON_QUARANTINED_CASES
    assert inv["destination_count"] >= MIN_DESTINATIONS
    assert inv["suite_undersized"] is False
    assert suite_undersized_marker(inv) is None


def test_quarantined_does_not_count_toward_minima(tmp_path: Path) -> None:
    golden = tmp_path / "golden"
    for i in range(MIN_NON_QUARANTINED_CASES):
        _write_case(
            golden / "a",
            case_id=f"ok-{i:03d}",
            destination="A",
            quarantined=False,
        )
    _write_case(
        golden / "a",
        case_id="q-001",
        destination="A",
        quarantined=True,
    )
    # Still one destination → undersized on destinations.
    inv = inventory_schema_v2(golden)
    assert inv["non_quarantined_count"] == MIN_NON_QUARANTINED_CASES
    assert inv["total_loaded"] == MIN_NON_QUARANTINED_CASES + 1
    assert inv["suite_undersized"] is True


def test_composition_gap_listed(tmp_path: Path) -> None:
    golden = tmp_path / "golden"
    _write_case(
        golden / "x",
        case_id="x-001",
        destination="X",
        case_type="sparse_data",
    )
    inv = inventory_schema_v2(golden)
    assert inv["composition_gaps"]["sparse_data"] == COMPOSITION_MINIMA["sparse_data"] - 1


def test_repo_golden_meets_s2_minima() -> None:
    """Living check: Slice 8 Phase 0 closed the §11.2 S2 floor on disk."""
    root = Path(__file__).resolve().parents[2] / "evals" / "golden"
    inv = inventory_schema_v2(root)
    assert inv["non_quarantined_count"] >= MIN_NON_QUARANTINED_CASES
    assert inv["destination_count"] >= MIN_DESTINATIONS
    assert inv["suite_undersized"] is False
    assert inv["composition_gaps"] == {}
