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


@pytest.fixture(autouse=True)
def _disable_nuitee_flights(monkeypatch) -> None:
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "NUITEE_FLIGHT_V1_ENABLED", False)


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


@pytest.mark.asyncio
async def test_flight_plan_uses_sourced_nuitee_facts(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings
    from src.geo.nuitee import NuiteeFlightLeg, NuiteeFlightQuote

    user, trip = await _seed(
        db_session, start=date(2027, 1, 12), end=date(2027, 1, 15)
    )
    trip.origin_city = "Dhaka"
    trip.origin_iata = "DAC"
    await db_session.commit()
    monkeypatch.setattr(get_settings(), "FLIGHT_PLAN_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_FLIGHT_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_API_KEY", "prod_test")
    mocker.patch(
        "src.trips.service.fetch_nuitee_flights",
        new=AsyncMock(
            return_value=NuiteeFlightQuote(
                fare_total=390.45,
                fare_currency="USD",
                outbound=NuiteeFlightLeg(
                    flight_number="AI 2228 / AI 123",
                    airline="Air India",
                    departure_at="2027-01-12T15:45:00",
                    arrival_at="2027-01-13T10:00:00",
                    connection_airports=("DEL",),
                    connection_status="connecting",
                ),
                inbound=NuiteeFlightLeg(
                    flight_number="AI 456 / AI 2229",
                    airline="Air India",
                    departure_at="2027-01-15T19:55:00",
                    arrival_at="2027-01-16T14:00:00",
                    connection_airports=("DEL",),
                    connection_status="connecting",
                ),
            )
        ),
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/flight-plan",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["fare_total"] == 390.45
    assert data["fare_currency"] == "USD"
    assert data["fare_status"] == "quoted"
    assert data["flight_number_status"] == "known"
    assert data["schedule_status"] == "known"
    assert data["outbound"]["flight_number"] == "AI 2228 / AI 123"
    assert data["outbound"]["airline"] == "Air India"
    assert data["outbound"]["connection_airports"] == ["DEL"]
    assert "offer" not in data
    assert "booking" not in data


@pytest.mark.asyncio
async def test_flight_plan_empty_nuitee_keeps_unknown_copy(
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
    monkeypatch.setattr(get_settings(), "NUITEE_FLIGHT_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_API_KEY", "prod_test")
    mocker.patch(
        "src.trips.service.fetch_nuitee_flights", new=AsyncMock(return_value=None)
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
    assert data["fare_status"] == "unknown"
    assert data["fare_total"] is None
    assert data["outbound"]["origin_iata"] == "DAC"
