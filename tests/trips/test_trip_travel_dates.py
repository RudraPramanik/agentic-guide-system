"""Persist validated travel dates on save_from_state."""

from __future__ import annotations

import pytest

from src.trips.schemas import TripOut
from src.trips.service import TripService
from tests.trips.test_save_from_state import _complete_state, _seed_dest_and_places


@pytest.mark.asyncio
async def test_save_from_state_persists_validated_dates(db_session) -> None:
    dest, places = await _seed_dest_and_places(db_session)
    state = _complete_state(dest.id, places)
    state["start_date"] = "2027-01-12"
    state["end_date"] = "2027-01-15"
    trip = await TripService(db_session).save_from_state(
        state, user_id=None, session_id="sess-dates"
    )
    assert trip is not None
    assert str(trip.start_date) == "2027-01-12"
    assert str(trip.end_date) == "2027-01-15"
    assert trip.days == 4
    payload = TripOut.from_trip(trip).model_dump(mode="json")
    assert payload["start_date"] == "2027-01-12"
    assert payload["end_date"] == "2027-01-15"


@pytest.mark.asyncio
async def test_undated_trip_omits_date_fields(db_session) -> None:
    dest, places = await _seed_dest_and_places(db_session)
    trip = await TripService(db_session).save_from_state(
        _complete_state(dest.id, places), user_id=None, session_id="sess-plain"
    )
    assert trip is not None
    payload = TripOut.from_trip(trip).model_dump(mode="json")
    assert "start_date" not in payload
    assert "end_date" not in payload
