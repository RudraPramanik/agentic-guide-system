"""Place and trip media HTTP — Slice 9.5."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.auth.models import User
from src.auth.router import COOKIE_SESSION
from src.core.security.jwt import create_access_token
from src.destinations.models import Destination
from src.places.models import Place
from src.trips.models import Trip, TripPlace, TripStatus


async def _seed_place(db_session, *, with_media: list | None = None) -> Place:
    dest = Destination(
        name="Media City",
        country="IN",
        display_name="Media City",
        osm_place_id=f"relation/media-{uuid.uuid4().hex[:8]}",
        lat=27.041,
        lng=88.263,
    )
    db_session.add(dest)
    await db_session.flush()
    place = Place(
        osm_id=f"node/media-{uuid.uuid4().hex[:8]}",
        name="Tiger Hill",
        category="viewpoint",
        tags={
            "image": "https://upload.wikimedia.org/tiger.jpg",
            "attribution": "OSM contributor",
        },
        location=from_shape(Point(88.28, 27.0), srid=4326),
        destination_id=dest.id,
        media=with_media,
    )
    db_session.add(place)
    await db_session.commit()
    return place


@pytest.mark.asyncio
async def test_place_media_flag_off_empty(client, db_session, monkeypatch) -> None:
    from src.config import get_settings

    place = await _seed_place(db_session, with_media=None)
    monkeypatch.setattr(get_settings(), "MEDIA_ENRICH_ENABLED", False)
    response = await client.get(f"/api/v1/places/{place.id}/media")
    assert response.status_code == 200
    assert response.json()["data"] == []


@pytest.mark.asyncio
async def test_place_media_cached_item(client, db_session, monkeypatch) -> None:
    from src.config import get_settings

    fetched = datetime.now(timezone.utc).isoformat()
    place = await _seed_place(
        db_session,
        with_media=[
            {
                "url": "https://upload.wikimedia.org/tiger.jpg",
                "source": "osm",
                "attribution": "OSM contributor",
                "fetched_at": fetched,
            }
        ],
    )
    monkeypatch.setattr(get_settings(), "MEDIA_ENRICH_ENABLED", True)
    response = await client.get(f"/api/v1/places/{place.id}/media")
    assert response.status_code == 200
    items = response.json()["data"]
    assert len(items) == 1
    assert items[0]["source"] == "osm"
    assert items[0]["attribution"] == "OSM contributor"


@pytest.mark.asyncio
async def test_place_out_has_no_media(client, db_session) -> None:
    place = await _seed_place(
        db_session,
        with_media=[
            {
                "url": "https://upload.wikimedia.org/tiger.jpg",
                "source": "osm",
                "attribution": "OSM contributor",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        ],
    )
    response = await client.get(f"/api/v1/places/{place.id}")
    assert response.status_code == 200
    assert "media" not in response.json()["data"]


@pytest.mark.asyncio
async def test_trip_media_guest_mismatch_403(client, db_session, monkeypatch) -> None:
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "MEDIA_ENRICH_ENABLED", False)
    user = User(
        email=f"media-{uuid.uuid4().hex[:8]}@example.com",
        name="Media",
        google_id=f"gid-{uuid.uuid4().hex[:8]}",
    )
    db_session.add(user)
    await db_session.flush()
    place = await _seed_place(db_session)
    trip = Trip(
        user_id=None,
        session_id=f"sess-{uuid.uuid4().hex[:8]}",
        destination_id=place.destination_id,
        days=1,
        preferences={},
        status=TripStatus.DRAFT,
    )
    db_session.add(trip)
    await db_session.flush()
    db_session.add(
        TripPlace(
            trip_id=trip.id,
            place_id=place.id,
            day_number=1,
            order_in_day=1,
            travel_time_min=0,
            visit_duration_min=60,
        )
    )
    await db_session.commit()

    response = await client.get(
        f"/api/v1/trips/{trip.id}/media",
        cookies={COOKIE_SESSION: "wrong-session"},
    )
    assert response.status_code == 403
