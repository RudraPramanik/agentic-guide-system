"""Media persistence rules and the trip-read budget, concurrency cap, dedupe and order.

Covers the fix-place-media-accuracy rules: store [] only on a clean miss; leave the place NULL
after a provider error with nothing found; keep a found item even when another provider errored.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.auth.router import COOKIE_SESSION
from src.config import get_settings
from src.destinations.models import Destination
from src.geo.media import MediaResolution
from src.geo.media.schemas import PlaceMedia
from src.places.models import Place
from src.trips.models import Trip, TripPlace, TripStatus

_RESOLVER = "src.places.media_service.resolve_place_media_detailed"


def _item(name: str = "Tiger Hill") -> PlaceMedia:
    return PlaceMedia(
        url=f"https://upload.wikimedia.org/wikipedia/commons/a/ab/{uuid.uuid4().hex}.jpg",
        source="wikimedia",
        attribution=f"Photo of {name}",
        fetched_at=datetime.now(timezone.utc),
    )


async def _destination(db_session) -> Destination:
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
    return dest


async def _place(db_session, dest: Destination, name: str, lon: float = 88.28) -> Place:
    place = Place(
        osm_id=f"node/p-{uuid.uuid4().hex[:8]}",
        name=name,
        category="viewpoint",
        tags={},
        location=from_shape(Point(lon, 27.0), srid=4326),
        destination_id=dest.id,
    )
    db_session.add(place)
    await db_session.commit()
    return place


async def _trip(db_session, dest: Destination, stops: list[tuple[Place, int, int]]) -> Trip:
    trip = Trip(
        user_id=None,
        session_id=f"sess-{uuid.uuid4().hex[:8]}",
        destination_id=dest.id,
        days=2,
        preferences={},
        status=TripStatus.DRAFT,
    )
    db_session.add(trip)
    await db_session.flush()
    for place, day, order in stops:
        db_session.add(
            TripPlace(
                trip_id=trip.id,
                place_id=place.id,
                day_number=day,
                order_in_day=order,
                travel_time_min=0,
                visit_duration_min=60,
            )
        )
    await db_session.commit()
    return trip


@pytest.fixture
def media_on(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MEDIA_ENRICH_ENABLED", True)
    return settings


def _patch_resolver(monkeypatch, fake) -> None:
    monkeypatch.setattr(_RESOLVER, fake)


@pytest.mark.asyncio
async def test_clean_empty_resolution_is_stored(client, db_session, monkeypatch, media_on) -> None:
    async def fake(snapshot):
        return MediaResolution(items=[], clean=True)

    _patch_resolver(monkeypatch, fake)
    dest = await _destination(db_session)
    place = await _place(db_session, dest, "Tiger Hill")

    response = await client.get(f"/api/v1/places/{place.id}/media")

    assert response.status_code == 200
    assert response.json()["data"] == []
    await db_session.refresh(place)
    assert place.media == []


@pytest.mark.asyncio
async def test_error_with_nothing_found_stays_unresolved(
    client, db_session, monkeypatch, media_on
) -> None:
    async def fake(snapshot):
        return MediaResolution(items=[], clean=False)

    _patch_resolver(monkeypatch, fake)
    dest = await _destination(db_session)
    place = await _place(db_session, dest, "Tiger Hill")

    response = await client.get(f"/api/v1/places/{place.id}/media")

    assert response.status_code == 200
    assert response.json()["data"] == []
    await db_session.refresh(place)
    assert place.media is None


@pytest.mark.asyncio
async def test_found_item_is_stored_even_if_another_provider_errored(
    client, db_session, monkeypatch, media_on
) -> None:
    async def fake(snapshot):
        return MediaResolution(items=[_item(snapshot.name)], clean=False)

    _patch_resolver(monkeypatch, fake)
    dest = await _destination(db_session)
    place = await _place(db_session, dest, "Tiger Hill")

    response = await client.get(f"/api/v1/places/{place.id}/media")

    assert response.status_code == 200
    assert len(response.json()["data"]) == 1
    await db_session.refresh(place)
    assert len(place.media) == 1


@pytest.mark.asyncio
async def test_trip_budget_leaves_slow_stop_unresolved_and_next_read_resolves_it(
    client, db_session, monkeypatch, media_on
) -> None:
    settings = media_on
    monkeypatch.setattr(settings, "MEDIA_TRIP_BUDGET_SECONDS", 0.3)
    slow_allowed = {"value": False}

    async def fake(snapshot):
        if snapshot.name == "Slow Stop" and not slow_allowed["value"]:
            await asyncio.sleep(30)
        return MediaResolution(items=[_item(snapshot.name)], clean=True)

    _patch_resolver(monkeypatch, fake)
    dest = await _destination(db_session)
    fast = await _place(db_session, dest, "Fast Stop")
    slow = await _place(db_session, dest, "Slow Stop", lon=88.29)
    trip = await _trip(db_session, dest, [(fast, 1, 1), (slow, 1, 2)])
    cookies = {COOKIE_SESSION: trip.session_id}

    started = time.monotonic()
    response = await client.get(f"/api/v1/trips/{trip.id}/media", cookies=cookies)
    elapsed = time.monotonic() - started

    assert response.status_code == 200
    assert [len(row["items"]) for row in response.json()["data"]] == [1, 0]
    assert elapsed < 5
    await db_session.refresh(fast)
    await db_session.refresh(slow)
    assert fast.media is not None
    assert slow.media is None

    # The next read has budget and a provider that answers; the unfinished stop resolves now.
    slow_allowed["value"] = True
    monkeypatch.setattr(settings, "MEDIA_TRIP_BUDGET_SECONDS", 5)
    response = await client.get(f"/api/v1/trips/{trip.id}/media", cookies=cookies)

    assert [len(row["items"]) for row in response.json()["data"]] == [1, 1]


@pytest.mark.asyncio
async def test_trip_read_caps_concurrency_and_keeps_trip_order(
    client, db_session, monkeypatch, media_on
) -> None:
    settings = media_on
    monkeypatch.setattr(settings, "MEDIA_RESOLVE_CONCURRENCY", 2)
    monkeypatch.setattr(settings, "MEDIA_TRIP_BUDGET_SECONDS", 10)
    state = {"in_flight": 0, "peak": 0}
    calls: list[uuid.UUID] = []

    async def fake(snapshot):
        calls.append(snapshot.id)
        state["in_flight"] += 1
        state["peak"] = max(state["peak"], state["in_flight"])
        try:
            await asyncio.sleep(0.05)
        finally:
            state["in_flight"] -= 1
        return MediaResolution(items=[_item(snapshot.name)], clean=True)

    _patch_resolver(monkeypatch, fake)
    dest = await _destination(db_session)
    places = [await _place(db_session, dest, f"Stop {i}", lon=88.28 + i * 0.01) for i in range(6)]
    place_ids = [str(p.id) for p in places]
    # Trip order is (day, order). Day 2 comes first in the list to prove the read sorts.
    trip = await _trip(
        db_session,
        dest,
        [
            (places[4], 2, 2),
            (places[5], 2, 3),
            (places[0], 1, 1),
            (places[1], 1, 2),
            (places[2], 1, 3),
            (places[3], 1, 4),
        ],
    )

    response = await client.get(
        f"/api/v1/trips/{trip.id}/media", cookies={COOKIE_SESSION: trip.session_id}
    )

    assert response.status_code == 200
    rows = response.json()["data"]
    assert state["peak"] == 2
    assert len(calls) == 6
    assert [row["place_id"] for row in rows] == [
        place_ids[0],
        place_ids[1],
        place_ids[2],
        place_ids[3],
        place_ids[4],
        place_ids[5],
    ]
    assert all(len(row["items"]) == 1 for row in rows)
