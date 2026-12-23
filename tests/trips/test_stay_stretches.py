"""Clustered stay stretches after save."""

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


async def _seed_two_stretches(db_session) -> tuple[User, Trip, Place, Place]:
    user = User(
        email=f"stretch-{uuid.uuid4().hex[:8]}@example.com",
        name="Stretch Tester",
        google_id=f"gid-{uuid.uuid4().hex[:8]}",
    )
    db_session.add(user)
    await db_session.flush()
    dest = Destination(
        name="Stretch City",
        country="IN",
        display_name="Stretch City",
        osm_place_id=f"relation/stretch-{uuid.uuid4().hex[:8]}",
        lat=27.041,
        lng=88.263,
    )
    db_session.add(dest)
    await db_session.flush()
    near_hotel = Place(
        osm_id=f"node/hotel-near-{uuid.uuid4().hex[:8]}",
        name="Near Hotel",
        category="lodging",
        tags={"tourism": "hotel"},
        location=from_shape(Point(88.265, 27.042), srid=4326),
        destination_id=dest.id,
    )
    far_hotel = Place(
        osm_id=f"node/hotel-far-{uuid.uuid4().hex[:8]}",
        name="Far Hotel",
        category="lodging",
        tags={"tourism": "hotel"},
        location=from_shape(Point(88.271, 27.152), srid=4326),
        destination_id=dest.id,
    )
    day1 = Place(
        osm_id=f"node/d1-{uuid.uuid4().hex[:8]}",
        name="Day 1 Stop",
        category="viewpoint",
        tags={},
        location=from_shape(Point(88.270, 27.045), srid=4326),
        destination_id=dest.id,
    )
    day2 = Place(
        osm_id=f"node/d2-{uuid.uuid4().hex[:8]}",
        name="Day 2 Stop",
        category="viewpoint",
        tags={},
        location=from_shape(Point(88.272, 27.046), srid=4326),
        destination_id=dest.id,
    )
    day3 = Place(
        osm_id=f"node/d3-{uuid.uuid4().hex[:8]}",
        name="Day 3 Stop",
        category="viewpoint",
        tags={},
        location=from_shape(Point(88.270, 27.151), srid=4326),
        destination_id=dest.id,
    )
    db_session.add_all([near_hotel, far_hotel, day1, day2, day3])
    await db_session.flush()
    trip = Trip(
        user_id=user.id,
        session_id=f"sess-{uuid.uuid4().hex[:8]}",
        destination_id=dest.id,
        days=3,
        preferences={"base_lat": 27.041, "base_lng": 88.263},
        status=TripStatus.DRAFT,
    )
    db_session.add(trip)
    await db_session.flush()
    for day, place in ((1, day1), (2, day2), (3, day3)):
        db_session.add(
            TripPlace(
                trip_id=trip.id,
                place_id=place.id,
                day_number=day,
                order_in_day=1,
                travel_time_min=0,
                visit_duration_min=60,
            )
        )
    await db_session.commit()
    return user, trip, near_hotel, far_hotel


@pytest.mark.asyncio
async def test_stay_stretches_flag_off_empty(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, trip, _near, _far = await _seed_two_stretches(db_session)
    monkeypatch.setattr(get_settings(), "STAY_STRETCH_V1_ENABLED", False)
    fetch = mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock())
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stay-stretches",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["stretches"] == []
    fetch.assert_not_called()


@pytest.mark.asyncio
async def test_nearby_days_share_one_stay_and_far_day_opens_another(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings

    user, trip, near_hotel, far_hotel = await _seed_two_stretches(db_session)
    monkeypatch.setattr(get_settings(), "STAY_STRETCH_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", False)
    mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock(return_value=[]))
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stay-stretches",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    stretches = response.json()["data"]["stretches"]
    assert len(stretches) == 2
    assert stretches[0]["start_day"] == 1
    assert stretches[0]["end_day"] == 2
    assert stretches[0]["stay"]["place_id"] == str(near_hotel.id)
    assert stretches[0]["stays"][0]["place_id"] == str(near_hotel.id)
    assert stretches[0]["stay"]["price_status"] == "unknown"
    assert stretches[1]["start_day"] == 3
    assert stretches[1]["end_day"] == 3
    assert stretches[1]["stay"]["place_id"] == str(far_hotel.id)
    geo = await client.get(f"/api/v1/trips/{trip.id}/geojson")
    assert geo.status_code == 200
    names = [
        feature.get("properties", {}).get("name")
        for feature in geo.json().get("features", [])
    ]
    assert "Near Hotel" not in names
    assert "Far Hotel" not in names


@pytest.mark.asyncio
async def test_stay_stretch_nuitee_primary_hotel(
    client, db_session, monkeypatch, mocker
) -> None:
    from datetime import date

    from src.config import get_settings
    from src.geo.nuitee import NuiteeStay

    user, trip, _near, _far = await _seed_two_stretches(db_session)
    trip.start_date = date(2027, 1, 12)
    trip.end_date = date(2027, 1, 15)
    await db_session.commit()
    monkeypatch.setattr(get_settings(), "STAY_STRETCH_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_API_KEY", "sand_test")
    mocker.patch(
        "src.trips.service.fetch_nuitee_stays",
        new=AsyncMock(
            return_value=[
                NuiteeStay(
                    hotel_id="lp-near",
                    name="Sourced Near Hotel",
                    lat=27.042,
                    lng=88.265,
                    photo_url="https://static.cupid.travel/hotels/near.jpg",
                    star_rating=4,
                    price_total=170.0,
                    price_currency="USD",
                    sandbox=True,
                    available=True,
                )
            ]
        ),
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stay-stretches",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    stretches = response.json()["data"]["stretches"]
    assert stretches[0]["stay"]["name"] == "Sourced Near Hotel"
    assert stretches[0]["stay"]["price_total"] == 170.0
    assert stretches[0]["stay"]["quote_kind"] == "sandbox"
    geo = await client.get(f"/api/v1/trips/{trip.id}/geojson")
    names = [
        feature.get("properties", {}).get("name")
        for feature in geo.json().get("features", [])
    ]
    assert "Sourced Near Hotel" not in names


@pytest.mark.asyncio
async def test_stay_stretch_returns_three_picks_including_lowest_price(
    client, db_session, monkeypatch, mocker
) -> None:
    from datetime import date

    from src.config import get_settings
    from src.geo.nuitee import NuiteeStay

    user, trip, _near, _far = await _seed_two_stretches(db_session)
    trip.start_date = date(2027, 1, 12)
    trip.end_date = date(2027, 1, 15)
    await db_session.commit()
    monkeypatch.setattr(get_settings(), "STAY_STRETCH_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_API_KEY", "prod_test")
    mocker.patch(
        "src.trips.service.fetch_nuitee_stays",
        new=AsyncMock(
            return_value=[
                NuiteeStay(
                    hotel_id="lp-a",
                    name="Near A",
                    lat=27.042,
                    lng=88.265,
                    price_total=220.0,
                    price_currency="USD",
                    available=True,
                ),
                NuiteeStay(
                    hotel_id="lp-b",
                    name="Near B",
                    lat=27.043,
                    lng=88.266,
                    price_total=190.0,
                    price_currency="USD",
                    available=True,
                ),
                NuiteeStay(
                    hotel_id="lp-c",
                    name="Near C",
                    lat=27.044,
                    lng=88.267,
                    price_total=180.0,
                    price_currency="USD",
                    available=True,
                ),
                NuiteeStay(
                    hotel_id="lp-cheap",
                    name="Far Cheap",
                    lat=27.050,
                    lng=88.275,
                    price_total=120.0,
                    price_currency="USD",
                    available=True,
                ),
            ]
        ),
    )
    token = create_access_token(user.id, user.email)
    response = await client.get(
        f"/api/v1/trips/{trip.id}/stay-stretches",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    stays = response.json()["data"]["stretches"][0]["stays"]
    assert len(stays) == 3
    names = [row["name"] for row in stays]
    assert "Far Cheap" in names
    assert min(row["price_total"] for row in stays) == 120.0


@pytest.mark.asyncio
async def test_confirm_stretch_pick_sets_base(
    client, db_session, monkeypatch, mocker
) -> None:
    from src.config import get_settings
    from src.trips.service import TripService

    user, trip, near_hotel, _far = await _seed_two_stretches(db_session)
    monkeypatch.setattr(get_settings(), "STAY_STRETCH_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "LODGING_V1_ENABLED", True)
    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", False)
    mocker.patch("src.trips.service.fetch_lodging", new=AsyncMock(return_value=[]))
    mocker.patch.object(TripService, "_validate_full_trip", lambda *a, **k: None)
    token = create_access_token(user.id, user.email)
    stretches = await client.get(
        f"/api/v1/trips/{trip.id}/stay-stretches",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert stretches.status_code == 200
    place_id = stretches.json()["data"]["stretches"][0]["stays"][0]["place_id"]
    assert place_id == str(near_hotel.id)
    response = await client.post(
        f"/api/v1/trips/{trip.id}/stays/{place_id}/base",
        cookies={COOKIE_SESSION: trip.session_id},
        headers={"Authorization": f"Bearer {token}"},
        json={},
    )
    assert response.status_code == 200, response.text
    prefs = response.json()["data"]["preferences"]
    assert prefs["base_lat"] == pytest.approx(27.042, abs=1e-3)
    assert prefs["base_lng"] == pytest.approx(88.265, abs=1e-3)
