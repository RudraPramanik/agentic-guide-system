"""Lodging Overpass fetch — Slice 9.1."""

from __future__ import annotations

from unittest.mock import AsyncMock

import httpx
import pytest

from src.geo import overpass


@pytest.mark.asyncio
async def test_fetch_lodging_maps_hotel_guest_house_hostel(mocker) -> None:
    payload = {
        "elements": [
            {
                "type": "node",
                "id": 1,
                "lat": 27.04,
                "lon": 88.26,
                "tags": {"name": "Hill Hotel", "tourism": "hotel"},
            },
            {
                "type": "node",
                "id": 2,
                "lat": 27.05,
                "lon": 88.27,
                "tags": {"name": "Guest Stay", "tourism": "guest_house"},
            },
            {
                "type": "way",
                "id": 3,
                "center": {"lat": 27.06, "lon": 88.28},
                "tags": {"name": "Backpack Hostel", "tourism": "hostel"},
            },
        ]
    }
    mocker.patch.object(
        overpass, "_post_lodging_overpass", new=AsyncMock(return_value=payload)
    )

    pois = await overpass.fetch_lodging(27.041, 88.263, 5)

    assert {(p.name, p.category) for p in pois} == {
        ("Hill Hotel", "lodging"),
        ("Guest Stay", "lodging"),
        ("Backpack Hostel", "lodging"),
    }


@pytest.mark.asyncio
async def test_fetch_lodging_empty_provider(mocker) -> None:
    mocker.patch.object(
        overpass, "_post_lodging_overpass", new=AsyncMock(return_value={"elements": []})
    )
    assert await overpass.fetch_lodging(27.041, 88.263, 5) == []


@pytest.mark.asyncio
async def test_fetch_lodging_timeout_returns_empty(mocker) -> None:
    mocker.patch.object(
        overpass,
        "_post_lodging_overpass",
        new=AsyncMock(side_effect=httpx.TimeoutException("timeout")),
    )
    assert await overpass.fetch_lodging(27.041, 88.263, 5) == []


@pytest.mark.asyncio
async def test_attraction_fetch_unchanged_by_lodging(mocker) -> None:
    payload = {
        "elements": [
            {
                "type": "node",
                "id": 10,
                "lat": 27.04,
                "lon": 88.26,
                "tags": {"name": "Tea Museum", "tourism": "museum"},
            }
        ]
    }
    mocker.patch.object(overpass, "_post_overpass", new=AsyncMock(return_value=payload))
    pois = await overpass.fetch_pois(27.041, 88.263, 5)
    assert len(pois) == 1
    assert pois[0].category == "museum"


def test_lodging_category_only_hotel_types() -> None:
    assert overpass._lodging_category({"tourism": "hotel"}) == "lodging"
    assert overpass._lodging_category({"tourism": "guest_house"}) == "lodging"
    assert overpass._lodging_category({"tourism": "hostel"}) == "lodging"
    assert overpass._lodging_category({"tourism": "attraction"}) is None
