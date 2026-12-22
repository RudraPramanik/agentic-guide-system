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
async def test_fetch_nuitee_maps_live_rate_when_sandbox_absent(monkeypatch, mocker) -> None:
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
                "data": [
                    {
                        "hotelId": "lp5ac56",
                        "roomTypes": [
                            {"offerRetailRate": {"amount": 182.08, "currency": "USD"}}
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
    assert stay.price_total == 182.08
    assert stay.sandbox is False
    assert stay.available is True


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


@pytest.mark.asyncio
async def test_fetch_nuitee_rates_batches_hotel_ids(monkeypatch, mocker) -> None:
    _enable(monkeypatch)
    hotels = [
        {
            "id": f"lp{index}",
            "name": f"Hotel {index}",
            "latitude": 27.04,
            "longitude": 88.26,
        }
        for index in range(9)
    ]
    mocker.patch.object(
        nuitee,
        "_get_json",
        new=AsyncMock(return_value={"data": hotels}),
    )

    async def _rates(_url, body, _timeout):
        hotel_id = body["hotelIds"][0]
        return {
            "data": [
                {
                    "hotelId": hotel_id,
                    "roomTypes": [
                        {"offerRetailRate": {"amount": 150.0, "currency": "USD"}}
                    ],
                }
            ]
        }

    post_json = mocker.patch.object(nuitee, "_post_json", new=AsyncMock(side_effect=_rates))
    stays = await nuitee.fetch_nuitee_stays(
        27.041,
        88.263,
        5,
        checkin=date(2027, 1, 12),
        checkout=date(2027, 1, 15),
    )
    assert post_json.await_count == 2
    priced = [stay for stay in stays if stay.price_total == 150.0]
    assert len(priced) == 2
    assert all(stay.sandbox is False for stay in priced)


def _enable_flights(monkeypatch) -> None:
    from src.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "NUITEE_FLIGHT_V1_ENABLED", True)
    monkeypatch.setattr(settings, "NUITEE_API_KEY", "prod_test")


@pytest.mark.asyncio
async def test_fetch_nuitee_flights_flag_off_skips_http(monkeypatch, mocker) -> None:
    from src.config import get_settings

    monkeypatch.setattr(get_settings(), "NUITEE_FLIGHT_V1_ENABLED", False)
    post_json = mocker.patch.object(nuitee, "_post_json", new=AsyncMock())
    assert (
        await nuitee.fetch_nuitee_flights("DAC", "IXB", date(2027, 1, 12), date(2027, 1, 15))
        is None
    )
    post_json.assert_not_called()


@pytest.mark.asyncio
async def test_fetch_nuitee_flights_maps_cheapest_connecting_journey(
    monkeypatch, mocker
) -> None:
    _enable_flights(monkeypatch)
    mocker.patch.object(
        nuitee,
        "_post_json",
        new=AsyncMock(
            return_value={
                "data": [
                    {
                        "journeys": [
                            {
                                "isCheapest": False,
                                "cheapestOffer": {
                                    "offerId": "secret-offer",
                                    "pricing": {
                                        "display": {"total": 510.0, "currency": "USD"}
                                    },
                                },
                                "segments": [],
                            },
                            {
                                "isCheapest": True,
                                "cheapestOffer": {
                                    "offerId": "keep-on-backend",
                                    "pricing": {
                                        "display": {"total": 390.45, "currency": "USD"}
                                    },
                                },
                                "connections": [
                                    {
                                        "direction": "OUTBOUND",
                                        "arrivalAirportCode": "DEL",
                                    },
                                    {
                                        "direction": "INBOUND",
                                        "arrivalAirportCode": "DEL",
                                    },
                                ],
                                "segments": [
                                    {
                                        "direction": "OUTBOUND",
                                        "originCode": "DAC",
                                        "destinationCode": "DEL",
                                        "departureTime": "2027-01-12T15:45:00",
                                        "arrivalTime": "2027-01-12T17:45:00",
                                        "carrier": {
                                            "marketingCode": "AI",
                                            "marketingName": "Air India",
                                        },
                                        "flight": {"marketingNumber": "2228"},
                                    },
                                    {
                                        "direction": "OUTBOUND",
                                        "originCode": "DEL",
                                        "destinationCode": "IXB",
                                        "departureTime": "2027-01-13T08:00:00",
                                        "arrivalTime": "2027-01-13T10:00:00",
                                        "carrier": {
                                            "marketingCode": "AI",
                                            "marketingName": "Air India",
                                        },
                                        "flight": {"marketingNumber": "123"},
                                    },
                                    {
                                        "direction": "INBOUND",
                                        "originCode": "IXB",
                                        "destinationCode": "DEL",
                                        "departureTime": "2027-01-15T19:55:00",
                                        "arrivalTime": "2027-01-15T22:25:00",
                                        "carrier": {
                                            "marketingCode": "AI",
                                            "marketingName": "Air India",
                                        },
                                        "flight": {"marketingNumber": "456"},
                                    },
                                    {
                                        "direction": "INBOUND",
                                        "originCode": "DEL",
                                        "destinationCode": "DAC",
                                        "departureTime": "2027-01-16T11:50:00",
                                        "arrivalTime": "2027-01-16T14:00:00",
                                        "carrier": {
                                            "marketingCode": "AI",
                                            "marketingName": "Air India",
                                        },
                                        "flight": {"marketingNumber": "2229"},
                                    },
                                ],
                            },
                        ]
                    }
                ]
            }
        ),
    )
    quote = await nuitee.fetch_nuitee_flights(
        "DAC", "IXB", date(2027, 1, 12), date(2027, 1, 15)
    )
    assert quote is not None
    assert quote.fare_total == 390.45
    assert quote.fare_currency == "USD"
    assert quote.outbound is not None
    assert quote.outbound.flight_number == "AI 2228 / AI 123"
    assert quote.outbound.airline == "Air India"
    assert quote.outbound.connection_airports == ("DEL",)
    assert quote.inbound is not None
    assert quote.inbound.flight_number == "AI 456 / AI 2229"


@pytest.mark.asyncio
async def test_fetch_nuitee_flights_timeout_returns_none(monkeypatch, mocker) -> None:
    _enable_flights(monkeypatch)
    mocker.patch.object(
        nuitee,
        "_post_json",
        new=AsyncMock(side_effect=httpx.TimeoutException("timeout")),
    )
    assert (
        await nuitee.fetch_nuitee_flights("DAC", "IXB", date(2027, 1, 12), date(2027, 1, 15))
        is None
    )
