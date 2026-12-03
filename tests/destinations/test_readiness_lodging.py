"""Lodging rows must not inflate readiness supply — Slice 9."""

from __future__ import annotations

import uuid

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.destinations.models import Destination
from src.destinations.service import DestinationService
from src.places.models import Place


@pytest.mark.asyncio
async def test_readiness_v2_excludes_lodging(db_session, monkeypatch) -> None:
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "READINESS_V2_ENABLED", True)
    dest = Destination(
        name="Ready City",
        country="IN",
        display_name="Ready City",
        osm_place_id=f"relation/ready-{uuid.uuid4().hex[:8]}",
        lat=27.041,
        lng=88.263,
        place_count=1,
        enriched_count=0,
        indexed_count=0,
    )
    db_session.add(dest)
    await db_session.flush()
    attraction = Place(
        osm_id=f"node/attr-{uuid.uuid4().hex[:8]}",
        name="Museum",
        category="museum",
        tags={},
        location=from_shape(Point(88.26, 27.04), srid=4326),
        destination_id=dest.id,
    )
    hotel = Place(
        osm_id=f"node/hot-{uuid.uuid4().hex[:8]}",
        name="Hotel",
        category="lodging",
        tags={},
        location=from_shape(Point(88.27, 27.05), srid=4326),
        destination_id=dest.id,
    )
    db_session.add_all([attraction, hotel])
    await db_session.commit()

    result = await DestinationService(db_session).get_readiness(dest.id, days=1)
    # Only the attraction is supply; lodging must not count as a second usable place.
    assert result.place_count == 1
