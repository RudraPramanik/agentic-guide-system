"""Nuitée stay lookup — fail-soft hotel list and dated rates."""

from __future__ import annotations

from datetime import date
from unittest.mock import AsyncMock

import httpx
import pytest

from src.geo import nuitee


def _enable(monkeypatch) -> None:
    from src.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "NUITEE_STAY_V1_ENABLED", True)
    monkeypatch.setattr(settings, "NUITEE_API_KEY", "sand_test")


@pytest.mark.asyncio
async def test_fetch_nuitee_flag_off_skips_http(monkeypatch, mocker) -> None:
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "NUITEE_STAY_V1_ENABLED", False)
    get_json = mocker.patch.object(nuitee, "_get_json", new=AsyncMock())
    assert await nuitee.fetch_nuitee_stays(27.041, 88.263, 5) == []
    get_json.assert_not_called()


@pytest.mark.asyncio
async def test_fetch_nuitee_maps_hotel_and_sandbox_rate(monkeypatch, mocker) -> None:
    _enable(monkeypatch)
    mocker.patch.object(
        nuitee,
        "_get_json",
        new=AsyncMock(
            return_value={
                "data": [
                    {
                        "id": "lp5ac56",
                        "name": "Sterling Darjeeling",
                        "latitude": 27.007823,
                        "longitude": 88.247074,
                        "main_photo": "https://static.cupid.travel/hotels/54491262.jpg",
                        "stars": 4,
                    }
                ]
            }
        ),
    )
    mocker.patch.object(
        nuitee,
        "_post_json",
        new=AsyncMock(
            return_value={
                "sandbox": True,
                "data": [
                    {
                        "hotelId": "lp5ac56",
                        "roomTypes": [
                            {"offerRetailRate": {"amount": 168.09, "currency": "USD"}}
                        ],
                    }
                ],
            }
        ),
    )

    stays = await nuitee.fetch_nuitee_stays(
        27.041,
        88.263,
        5,
        checkin=date(2027, 1, 12),
        checkout=date(2027, 1, 15),
    )
    assert len(stays) == 1
    stay = stays[0]
    assert stay.name == "Sterling Darjeeling"
    assert stay.photo_url == "https://static.cupid.travel/hotels/54491262.jpg"
    assert stay.star_rating == 4
    assert stay.price_total == 168.09
    assert stay.price_currency == "USD"
    assert stay.sandbox is True
    assert stay.osm_id == "nuitee/lp5ac56"


@pytest.mark.asyncio
async def test_fetch_nuitee_timeout_returns_empty(monkeypatch, mocker) -> None:
    _enable(monkeypatch)
    mocker.patch.object(
        nuitee,
        "_get_json",
        new=AsyncMock(side_effect=httpx.TimeoutException("timeout")),
    )
    assert await nuitee.fetch_nuitee_stays(27.041, 88.263, 5) == []


@pytest.mark.asyncio
async def test_fetch_nuitee_undated_skips_rates(monkeypatch, mocker) -> None:
    _enable(monkeypatch)
    mocker.patch.object(
        nuitee,
        "_get_json",
        new=AsyncMock(
            return_value={
                "data": [
                    {
                        "id": "lp1",
                        "name": "Hill Hotel",
                        "latitude": 27.04,
                        "longitude": 88.26,
                    }
                ]
            }
        ),
    )
    post_json = mocker.patch.object(nuitee, "_post_json", new=AsyncMock())
    stays = await nuitee.fetch_nuitee_stays(27.041, 88.263, 5)
    assert len(stays) == 1
    assert stays[0].price_total is None
    post_json.assert_not_called()
