"""Lodging place upsert — Slice 9.1."""

from __future__ import annotations

import uuid

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.destinations.models import Destination
from src.geo.schemas import RawPOI
from src.places.models import Place
from src.places.repository import PlaceRepository


async def _destination(db_session) -> Destination:
    dest = Destination(
        name="Lodging City",
        country="IN",
        display_name="Lodging City",
        osm_place_id=f"relation/lodging-{uuid.uuid4().hex[:8]}",
        lat=27.041,
        lng=88.263,
    )
    db_session.add(dest)
    await db_session.flush()
    return dest


@pytest.mark.asyncio
async def test_upsert_lodging_inserts_hotel(db_session) -> None:
    dest = await _destination(db_session)
    repo = PlaceRepository(db_session)
    poi = RawPOI(
        osm_id=f"node/hotel-{uuid.uuid4().hex[:8]}",
        name="Hill Hotel",
        lat=27.04,
        lng=88.26,
        category="lodging",
        raw_tags={"tourism": "hotel"},
    )
    place = await repo.upsert_lodging(poi, dest.id)
    assert place.category == "lodging"
    assert place.name == "Hill Hotel"


@pytest.mark.asyncio
async def test_upsert_lodging_does_not_overwrite_attraction(db_session) -> None:
    dest = await _destination(db_session)
    osm_id = f"node/shared-{uuid.uuid4().hex[:8]}"
    existing = Place(
        osm_id=osm_id,
        name="Tea Museum",
        category="museum",
        tags={"tourism": "museum"},
        location=from_shape(Point(88.26, 27.04), srid=4326),
        destination_id=dest.id,
    )
    db_session.add(existing)
    await db_session.flush()

    repo = PlaceRepository(db_session)
    poi = RawPOI(
        osm_id=osm_id,
        name="Hill Hotel",
        lat=27.05,
        lng=88.27,
        category="lodging",
        raw_tags={"tourism": "hotel"},
    )
    result = await repo.upsert_lodging(poi, dest.id)
    assert result.id == existing.id
    assert result.category == "museum"
    assert result.name == "Tea Museum"


@pytest.mark.asyncio
async def test_list_by_destination_excludes_lodging(db_session) -> None:
    dest = await _destination(db_session)
    museum = Place(
        osm_id=f"node/museum-{uuid.uuid4().hex[:8]}",
        name="Tea Museum",
        category="museum",
        tags={},
        location=from_shape(Point(88.26, 27.04), srid=4326),
        destination_id=dest.id,
    )
    hotel = Place(
        osm_id=f"node/hotel-{uuid.uuid4().hex[:8]}",
        name="Hill Hotel",
        category="lodging",
        tags={},
        location=from_shape(Point(88.27, 27.05), srid=4326),
        destination_id=dest.id,
    )
    db_session.add_all([museum, hotel])
    await db_session.flush()

    repo = PlaceRepository(db_session)
    from src.core.pagination import PageParams

    items, total = await repo.list_by_destination(dest.id, PageParams(page=1, size=20))
    assert total == 1
    assert items[0].id == museum.id
    lodging = await repo.list_lodging_for_destination(dest.id)
    assert len(lodging) == 1
    assert lodging[0].id == hotel.id
