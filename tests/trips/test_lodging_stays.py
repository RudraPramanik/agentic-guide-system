"""Trip stays and confirm-as-base — Slice 9.2 / 9.3."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.auth.models import User
from src.auth.router import COOKIE_SESSION
from src.core.security.jwt import create_access_token
from src.destinations.models import Destination
from src.places.models import Place
from src.trips.models import Trip, TripPlace, TripStatus
from src.trips.service import TripService


async def _seed(db_session) -> tuple[User, Destination, Trip, Place]:
    user = User(
        email=f"stay-{uuid.uuid4().hex[:8]}@example.com",
        name="Stay Tester",
        google_id=f"gid-{uuid.uuid4().hex[:8]}",
    )
    db_session.add(user)
    await db_session.flush()

    dest = Destination(
        name="Stay City",
        country="IN",
        display_name="Stay City",
        osm_place_id=f"relation/stay-{uuid.uuid4().hex[:8]}",
        lat=27.041,
        lng=88.263,
    )
    db_session.add(dest)
    await db_session.flush()

    hotel = Place(
        osm_id=f"node/hotel-{uuid.uuid4().hex[:8]}",
        name="Hill Hotel",
        category="lodging",
        tags={"tourism": "hotel"},
        location=from_shape(Point(88.265, 27.042), srid=4326),
        destination_id=dest.id,
    )
    stop = Place(
        osm_id=f"node/stop-{uuid.uuid4().hex[:8]}",
        name="Viewpoint",
        category="viewpoint",
        tags={},
        location=from_shape(Point(88.270, 27.045), srid=4326),
        destination_id=dest.id,
    )
    db_session.add_all([hotel, stop])
    await db_session.flush()

    trip = Trip(
        user_id=user.id,
        session_id=f"sess-{uuid.uuid4().hex[:8]}",
        destination_id=dest.id,
        days=1,
        preferences={"base_lat": 27.041, "base_lng": 88.263},
        status=TripStatus.DRAFT,
    )
    db_session.add(trip)
    await db_session.flush()
    db_session.add(
        TripPlace(
            trip_id=trip.id,
            place_id=stop.id,
            day_number=1,
            order_in_day=1,
            travel_time_min=0,
            visit_duration_min=60,
        )
    )
    await db_session.commit()
    return user, dest, trip, hotel


@pytest.mark.asyncio
async def test_list_stays_flag_off_empty(client, db_session, monkeypatch) -> None:
    from src.config import get_settings

    user, _dest, trip, _hotel = await _seed(db_session)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", False)
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stays",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["suggestions"] == []
    assert body["data"]["fallback_used"] is False


@pytest.mark.asyncio
async def test_list_stays_returns_unknown_price(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, _dest, trip, hotel = await _seed(db_session)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", False)
    mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock(return_value=[]))
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stays",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    suggestions = response.json()["data"]["suggestions"]
    assert len(suggestions) == 1
    assert suggestions[0]["place_id"] == str(hotel.id)
    assert suggestions[0]["price_status"] == "unknown"
    assert suggestions[0]["availability_status"] == "unknown"
    assert suggestions[0].get("price_total") is None
    assert "booking" not in suggestions[0]
    assert "offerId" not in suggestions[0]


@pytest.mark.asyncio
async def test_list_stays_suggestion_not_a_stop(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, _dest, trip, hotel = await _seed(db_session)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", False)
    mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock(return_value=[]))
    token = create_access_token(user.id, user.email)
    stays = await client.get(
        f"/api/v1/trips/{trip.id}/stays",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    trip_resp = await client.get(
        f"/api/v1/trips/{trip.id}",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    place_ids = {p["place_id"] for p in trip_resp.json()["data"]["places"]}
    assert str(hotel.id) not in place_ids
    assert stays.json()["data"]["suggestions"][0]["place_id"] == str(hotel.id)


@pytest.mark.asyncio
async def test_confirm_base_flag_off_404(client, db_session, monkeypatch) -> None:
    from src.config import get_settings

    user, _dest, trip, hotel = await _seed(db_session)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", False)
    token = create_access_token(user.id, user.email)
    response = await client.post(
        f"/api/v1/trips/{trip.id}/stays/{hotel.id}/base",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_confirm_base_updates_preferences(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, _dest, trip, hotel = await _seed(db_session)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", False)
    mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock(return_value=[]))
    mocker.patch.object(TripService, "_validate_full_trip", lambda *a, **k: None)

    token = create_access_token(user.id, user.email)
    response = await client.post(
        f"/api/v1/trips/{trip.id}/stays/{hotel.id}/base",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert response.status_code == 200, response.text
    prefs = response.json()["data"]["preferences"]
    assert prefs["base_lat"] == pytest.approx(27.042, abs=1e-3)
    assert prefs["base_lng"] == pytest.approx(88.265, abs=1e-3)
    place_ids = {p["place_id"] for p in response.json()["data"]["places"]}
    assert str(hotel.id) not in place_ids


@pytest.mark.asyncio
async def test_confirm_unknown_place_404(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, _dest, trip, _hotel = await _seed(db_session)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", False)
    mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock(return_value=[]))
    token = create_access_token(user.id, user.email)
    response = await client.post(
        f"/api/v1/trips/{trip.id}/stays/{uuid.uuid4()}/base",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_stays_nuitee_sourced_card(
    client, db_session, monkeypatch, mocker
) -> None:
    from datetime import date

    from src.config import get_settings
    from src.geo.nuitee import NuiteeStay

    user, _dest, trip, _hotel = await _seed(db_session)
    trip.start_date = date(2027, 1, 12)
    trip.end_date = date(2027, 1, 15)
    await db_session.commit()
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_API_KEY", "sand_test")
    mocker.patch(
        "src.trips.service.fetch_nuitee_stays",
        new=AsyncMock(
            return_value=[
                NuiteeStay(
                    hotel_id="lp5ac56",
                    name="Sterling Darjeeling",
                    lat=27.042,
                    lng=88.265,
                    photo_url="https://static.cupid.travel/hotels/54491262.jpg",
                    star_rating=4,
                    price_total=168.09,
                    price_currency="USD",
                    sandbox=True,
                    available=True,
                )
            ]
        ),
    )
    fetch_osm = mocker.patch(
        "src.trips.service.fetch_lodging", new=AsyncMock(return_value=[])
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stays",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    suggestions = response.json()["data"]["suggestions"]
    sourced = [row for row in suggestions if row["name"] == "Sterling Darjeeling"]
    assert len(sourced) == 1
    card = sourced[0]
    assert card["place_id"]
    assert card["photo_url"] == "https://static.cupid.travel/hotels/54491262.jpg"
    assert card["star_rating"] == 4
    assert card["price_total"] == 168.09
    assert card["price_currency"] == "USD"
    assert card["price_status"] == "quoted"
    assert card["quote_kind"] == "sandbox"
    assert "booking" not in card
    fetch_osm.assert_not_called()


@pytest.mark.asyncio
async def test_list_stays_nuitee_live_quote(
    client, db_session, monkeypatch, mocker
) -> None:
    from datetime import date

    from src.config import get_settings
    from src.geo.nuitee import NuiteeStay

    user, _dest, trip, _hotel = await _seed(db_session)
    trip.start_date = date(2027, 1, 12)
    trip.end_date = date(2027, 1, 15)
    await db_session.commit()
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_API_KEY", "prod_test")
    mocker.patch(
        "src.trips.service.fetch_nuitee_stays",
        new=AsyncMock(
            return_value=[
                NuiteeStay(
                    hotel_id="lp5ac56",
                    name="Sterling Darjeeling",
                    lat=27.042,
                    lng=88.265,
                    photo_url="https://static.cupid.travel/hotels/54491262.jpg",
                    star_rating=4,
                    price_total=182.08,
                    price_currency="USD",
                    sandbox=False,
                    available=True,
                )
            ]
        ),
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stays",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    suggestions = response.json()["data"]["suggestions"]
    sourced = [row for row in suggestions if row["name"] == "Sterling Darjeeling"]
    assert len(sourced) == 1
    assert sourced[0]["price_total"] == 182.08
    assert sourced[0]["quote_kind"] == "live"
    assert sourced[0]["price_status"] == "quoted"


@pytest.mark.asyncio
async def test_list_stays_nuitee_miss_falls_back_to_osm(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, _dest, trip, hotel = await _seed(db_session)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_API_KEY", "sand_test")
    mocker.patch(
        "src.trips.service.fetch_nuitee_stays", new=AsyncMock(return_value=[])
    )
    mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock(return_value=[]))
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stays",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    suggestions = response.json()["data"]["suggestions"]
    assert suggestions[0]["place_id"] == str(hotel.id)
    assert suggestions[0]["price_status"] == "unknown"
