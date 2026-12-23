"""Post-save planned flight sketch."""

from __future__ import annotations

import uuid
from datetime import date
from unittest.mock import AsyncMock

import pytest

from src.auth.models import User
from src.auth.router import COOKIE_SESSION
from src.core.security.jwt import create_access_token
from src.destinations.models import Destination
from src.geo.ip_origin import IpOrigin
from src.trips.models import Trip, TripStatus


async def _seed(db_session, *, start: date | None, end: date | None) -> tuple[User, Trip]:
    user = User(
        email=f"flight-{uuid.uuid4().hex[:8]}@example.com",
        name="Flight Tester",
        google_id=f"gid-{uuid.uuid4().hex[:8]}",
    )
    db_session.add(user)
    await db_session.flush()
    dest = Destination(
        name="Darjeeling",
        country="IN",
        display_name="Darjeeling",
        osm_place_id=f"relation/flight-{uuid.uuid4().hex[:8]}",
        lat=27.041,
        lng=88.263,
    )
    db_session.add(dest)
    await db_session.flush()
    trip = Trip(
        user_id=user.id,
        session_id=f"sess-{uuid.uuid4().hex[:8]}",
        destination_id=dest.id,
        days=4,
        start_date=start,
        end_date=end,
        preferences={},
        status=TripStatus.DRAFT,
    )
    db_session.add(trip)
    await db_session.commit()
    return user, trip


@pytest.mark.asyncio
async def test_flight_plan_flag_off_skips_lookup(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, trip = await _seed(
        db_session, start=date(2027, 1, 12), end=date(2027, 1, 15)
    )
    monkeypatch.setattr(get_settings(), "FLIGHT_PLAN_V1_ENABLED", False)
    lookup = mocker.patch(
        "src.trips.service.resolve_ip_origin", new=AsyncMock()
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/flight-plan",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["available"] is False
    assert data["enabled"] is False
    lookup.assert_not_called()


@pytest.mark.asyncio
async def test_flight_plan_unresolved_ip_omits_airports(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, trip = await _seed(
        db_session, start=date(2027, 1, 12), end=date(2027, 1, 15)
    )
    monkeypatch.setattr(get_settings(), "FLIGHT_PLAN_V1_ENABLED", True)
    mocker.patch(
        "src.trips.service.resolve_ip_origin",
        new=AsyncMock(return_value=None),
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/flight-plan",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}", "X-Forwarded-For": "8.8.8.8"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["available"] is False
    assert data["enabled"] is True
    assert data["origin_needed"] is True
    assert data["origin_airport"] is None


@pytest.mark.asyncio
async def test_flight_plan_names_airports_and_unknown_fare(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, trip = await _seed(
        db_session, start=date(2027, 1, 12), end=date(2027, 1, 15)
    )
    monkeypatch.setattr(get_settings(), "FLIGHT_PLAN_V1_ENABLED", True)
    mocker.patch(
        "src.trips.service.resolve_ip_origin",
        new=AsyncMock(
            return_value=IpOrigin(city="Dhaka", country="BD", lat=23.8103, lng=90.4125)
        ),
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/flight-plan",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}", "X-Forwarded-For": "8.8.8.8"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["available"] is True
    assert data["enabled"] is True
    assert data["origin_needed"] is False
    assert data["origin_city"] == "Dhaka"
    assert data["origin_airport"]["iata"]
    assert data["destination_airport"]["iata"]
    assert data["outbound"]["date"] == "2027-01-12"
    assert data["inbound"]["date"] == "2027-01-15"
    assert data["fare_status"] == "unknown"
    assert data["flight_number_status"] == "unknown"
    assert "booking" not in data


@pytest.mark.asyncio
async def test_stored_origin_skips_ip_lookup(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, trip = await _seed(
        db_session, start=date(2027, 1, 12), end=date(2027, 1, 15)
    )
    trip.origin_city = "Dhaka"
    trip.origin_iata = "DAC"
    await db_session.commit()
    monkeypatch.setattr(get_settings(), "FLIGHT_PLAN_V1_ENABLED", True)
    lookup = mocker.patch(
        "src.trips.service.resolve_ip_origin", new=AsyncMock()
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/flight-plan",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["available"] is True
    assert data["origin_airport"]["iata"] == "DAC"
    lookup.assert_not_called()


@pytest.mark.asyncio
async def test_owner_can_set_origin_dac(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, trip = await _seed(
        db_session, start=date(2027, 1, 12), end=date(2027, 1, 15)
    )
    monkeypatch.setattr(get_settings(), "FLIGHT_PLAN_V1_ENABLED", True)
    mocker.patch(
        "src.trips.service.resolve_ip_origin",
        new=AsyncMock(return_value=None),
    )
    token = create_access_token(user.id, user.email)
    response = await client.post(
        f"/api/v1/trips/{trip.id}/flight-origin",
        json={"origin": "DAC"},
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["available"] is True
    assert data["origin_needed"] is False
    assert data["origin_airport"]["iata"] == "DAC"


@pytest.mark.asyncio
async def test_bad_origin_write_does_not_invent_airport(
    client, db_session, monkeypatch
) -> None:
    from src.config import get_settings

    user, trip = await _seed(
        db_session, start=date(2027, 1, 12), end=date(2027, 1, 15)
    )
    monkeypatch.setattr(get_settings(), "FLIGHT_PLAN_V1_ENABLED", True)
    token = create_access_token(user.id, user.email)
    response = await client.post(
        f"/api/v1/trips/{trip.id}/flight-origin",
        json={"origin": "not a real origin xyz"},
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422
    await db_session.refresh(trip)
    assert trip.origin_iata is None
