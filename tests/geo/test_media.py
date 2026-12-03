"""Place media facade — Slice 9.4."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.geo.media import resolve_place_media
from src.geo.media.osm_image import resolve_osm_image
from src.geo.media.outcome import ProviderResult
from src.geo.media.schemas import PlaceMedia
from src.geo.media.snapshot import PlaceSnapshot
from src.places.models import Place


def _place(**kwargs) -> PlaceSnapshot:
    defaults = dict(
        id=uuid.uuid4(),
        osm_id=f"node/{uuid.uuid4().hex[:8]}",
        name="Tiger Hill",
        category="viewpoint",
        tags={},
        location=from_shape(Point(88.28, 27.0), srid=4326),
        destination_id=uuid.uuid4(),
    )
    defaults.update(kwargs)
    return PlaceSnapshot.from_place(Place(**defaults))


def test_osm_image_requires_attribution() -> None:
    place = _place(tags={"image": "https://upload.wikimedia.org/a.jpg"})
    assert resolve_osm_image(place).item is None


def test_osm_image_with_attribution() -> None:
    place = _place(
        tags={
            "image": "https://upload.wikimedia.org/a.jpg",
            "attribution": "OSM contributor",
        }
    )
    item = resolve_osm_image(place).item
    assert item is not None
    assert item.source == "osm"
    assert item.attribution == "OSM contributor"


@pytest.mark.asyncio
async def test_resolve_place_media_flag_order(mocker, monkeypatch) -> None:
    from src.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "MEDIA_SOURCES", "osm,wikimedia,opentripmap")
    mocker.patch(
        "src.geo.media.resolve_osm_image",
        return_value=ProviderResult.miss(),
    )
    mocker.patch(
        "src.geo.media.resolve_wikimedia",
        new=AsyncMock(
            return_value=ProviderResult.hit(
                PlaceMedia(
                    url="https://commons.example/x.jpg",
                    source="wikimedia",
                    attribution="Wikimedia Commons",
                    fetched_at=datetime.now(timezone.utc),
                )
            )
        ),
    )
    otm = mocker.patch(
        "src.geo.media.resolve_opentripmap",
        new=AsyncMock(return_value=ProviderResult.miss()),
    )
    items = await resolve_place_media(_place())
    assert len(items) == 1
    assert items[0].source == "wikimedia"
    otm.assert_not_awaited()


@pytest.mark.asyncio
async def test_resolve_place_media_provider_miss(mocker, monkeypatch) -> None:
    from src.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "MEDIA_SOURCES", "osm,wikimedia,opentripmap")
    mocker.patch("src.geo.media.resolve_osm_image", return_value=ProviderResult.miss())
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(return_value=ProviderResult.miss()))
    mocker.patch("src.geo.media.resolve_opentripmap", new=AsyncMock(return_value=ProviderResult.miss()))
    assert await resolve_place_media(_place()) == []
