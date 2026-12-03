"""Facade clean-answer flag and provider crash containment (tasks 4.2, 4.1). Providers are mocked."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from geoalchemy2.shape import from_shape
from shapely.geometry import Point

from src.config import get_settings
from src.geo.media import resolve_place_media_detailed
from src.geo.media.outcome import ProviderResult
from src.geo.media.schemas import PlaceMedia
from src.geo.media.snapshot import PlaceSnapshot
from src.places.models import Place


def _place() -> PlaceSnapshot:
    return PlaceSnapshot.from_place(_orm_place())


def _orm_place() -> Place:
    return Place(
        id=uuid.uuid4(),
        osm_id=f"node/{uuid.uuid4().hex[:8]}",
        name="Tiger Hill",
        category="viewpoint",
        tags={},
        location=from_shape(Point(88.28, 27.0), srid=4326),
        destination_id=uuid.uuid4(),
    )


def _item(source: str = "wikimedia") -> PlaceMedia:
    return PlaceMedia(
        url="https://upload.wikimedia.org/wikipedia/commons/a/ab/x.jpg",
        source=source,
        attribution="Jane Doe",
        fetched_at=datetime.now(timezone.utc),
    )


@pytest.fixture(autouse=True)
def _all_sources(monkeypatch):
    monkeypatch.setattr(get_settings(), "MEDIA_SOURCES", "osm,wikimedia,opentripmap")


@pytest.mark.asyncio
async def test_all_clean_misses_is_clean(mocker) -> None:
    mocker.patch("src.geo.media.resolve_osm_image", return_value=ProviderResult.miss())
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(return_value=ProviderResult.miss()))
    mocker.patch("src.geo.media.resolve_opentripmap", new=AsyncMock(return_value=ProviderResult.skipped()))
    result = await resolve_place_media_detailed(_place())
    assert result.items == []
    assert result.clean is True


@pytest.mark.asyncio
async def test_error_with_no_item_is_not_clean(mocker) -> None:
    mocker.patch("src.geo.media.resolve_osm_image", return_value=ProviderResult.miss())
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(return_value=ProviderResult.error()))
    mocker.patch("src.geo.media.resolve_opentripmap", new=AsyncMock(return_value=ProviderResult.miss()))
    result = await resolve_place_media_detailed(_place())
    assert result.items == []
    assert result.clean is False


@pytest.mark.asyncio
async def test_hit_after_an_error_is_returned(mocker) -> None:
    mocker.patch("src.geo.media.resolve_osm_image", return_value=ProviderResult.miss())
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(return_value=ProviderResult.error()))
    mocker.patch("src.geo.media.resolve_opentripmap", new=AsyncMock(return_value=ProviderResult.hit(_item("opentripmap"))))
    result = await resolve_place_media_detailed(_place())
    assert [i.source for i in result.items] == ["opentripmap"]


@pytest.mark.asyncio
async def test_crashing_provider_is_contained_as_an_error(mocker) -> None:
    mocker.patch("src.geo.media.resolve_osm_image", return_value=ProviderResult.miss())
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(side_effect=RuntimeError("bug")))
    mocker.patch("src.geo.media.resolve_opentripmap", new=AsyncMock(return_value=ProviderResult.miss()))
    result = await resolve_place_media_detailed(_place())
    assert result.items == []
    assert result.clean is False


@pytest.mark.asyncio
async def test_error_in_an_earlier_source_is_not_clean(mocker) -> None:
    mocker.patch("src.geo.media.resolve_osm_image", return_value=ProviderResult.error())
    mocker.patch("src.geo.media.resolve_wikimedia", new=AsyncMock(return_value=ProviderResult.miss()))
    mocker.patch("src.geo.media.resolve_opentripmap", new=AsyncMock(return_value=ProviderResult.miss()))
    result = await resolve_place_media_detailed(_place())
    assert result.clean is False
