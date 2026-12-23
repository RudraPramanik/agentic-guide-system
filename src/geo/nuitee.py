"""Nuitée hotel and flight gateway. Fail-soft; never logs the API key."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import urlencode

import httpx
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
)

from src.config import get_settings
from src.core.observability.logging import get_logger

logger = get_logger(__name__)

_NUITEE_OSM_PREFIX = "nuitee/"
_MIN_RADIUS_M = 1000
_RATES_BATCH_SIZE = 8


@dataclass(frozen=True)
class NuiteeStay:
    hotel_id: str
    name: str
    lat: float
    lng: float
    photo_url: str | None = None
    star_rating: float | None = None
    price_total: float | None = None
    price_currency: str | None = None
    sandbox: bool = False
    available: bool = False

    @property
    def osm_id(self) -> str:
        return f"{_NUITEE_OSM_PREFIX}{self.hotel_id}"[:64]


def nuitee_enabled() -> bool:
    settings = get_settings()
    return bool(settings.NUITEE_STAY_V1_ENABLED and settings.NUITEE_API_KEY.strip())


def nuitee_flight_enabled() -> bool:
    settings = get_settings()
    return bool(settings.NUITEE_FLIGHT_V1_ENABLED and settings.NUITEE_API_KEY.strip())


@dataclass(frozen=True)
class NuiteeFlightLeg:
    flight_number: str | None = None
    airline: str | None = None
    departure_at: str | None = None
    arrival_at: str | None = None
    connection_airports: tuple[str, ...] = ()
    connection_status: str = "unknown"


@dataclass(frozen=True)
class NuiteeFlightQuote:
    fare_total: float | None = None
    fare_currency: str | None = None
    outbound: NuiteeFlightLeg | None = None
    inbound: NuiteeFlightLeg | None = None


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.is_server_error
    return False


def _https_photo(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    url = value.strip()
    if url.startswith("https://"):
        return url
    return None


def _as_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _timeout(read_seconds: float) -> httpx.Timeout:
    return httpx.Timeout(connect=5.0, read=read_seconds, write=10.0, pool=5.0)


def _headers() -> dict[str, str]:
    return {
        "X-API-Key": get_settings().NUITEE_API_KEY.strip(),
        "Accept": "application/json",
    }


def _radius_m(radius_km: float) -> int:
    return max(_MIN_RADIUS_M, int(radius_km * 1000))


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(min=1, max=8),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def _get_json(url: str, timeout: httpx.Timeout) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.get(url, headers=_headers())
        if 400 <= response.status_code < 500:
            logger.warning("nuitee_client_error", status_code=response.status_code)
            return {}
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(min=1, max=8),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def _post_json(url: str, body: dict[str, Any], timeout: httpx.Timeout) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            url,
            json=body,
            headers={**_headers(), "Content-Type": "application/json"},
        )
        if 400 <= response.status_code < 500:
            logger.warning("nuitee_client_error", status_code=response.status_code)
            return {}
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else {}


def _hotel_from_row(row: dict[str, Any]) -> NuiteeStay | None:
    hotel_id = str(row.get("id") or "").strip()
    name = str(row.get("name") or "").strip()
    lat = _as_float(row.get("latitude"))
    lng = _as_float(row.get("longitude"))
    if not hotel_id or not name or lat is None or lng is None:
        return None
    stars = _as_float(row.get("stars"))
    if stars is not None and stars <= 0:
        stars = None
    return NuiteeStay(
        hotel_id=hotel_id,
        name=name,
        lat=lat,
        lng=lng,
        photo_url=_https_photo(row.get("main_photo") or row.get("thumbnail")),
        star_rating=stars,
    )


def _best_rate(item: dict[str, Any]) -> tuple[float | None, str | None]:
    room_types = item.get("roomTypes")
    if not isinstance(room_types, list):
        return None, None
    best_amount: float | None = None
    best_currency: str | None = None
    for room in room_types:
        if not isinstance(room, dict):
            continue
        retail = room.get("offerRetailRate")
        if not isinstance(retail, dict):
            continue
        amount = _as_float(retail.get("amount"))
        currency = retail.get("currency")
        if amount is None:
            continue
        if best_amount is None or amount < best_amount:
            best_amount = amount
            best_currency = str(currency).strip() if currency else None
    return best_amount, best_currency


async def fetch_nuitee_stays(
    lat: float,
    lng: float,
    radius_km: float,
    *,
    checkin: date | None = None,
    checkout: date | None = None,
) -> list[NuiteeStay]:
    """Return nearby hotels. Empty list on disable, miss, or provider failure."""
    if not nuitee_enabled():
        return []
    settings = get_settings()
    base = settings.NUITEE_API_BASE_URL.rstrip("/")
    query = urlencode(
        {
            "latitude": lat,
            "longitude": lng,
            "radius": _radius_m(radius_km),
            "limit": int(settings.NUITEE_HOTEL_LIMIT),
        }
    )
    try:
        payload = await _get_json(
            f"{base}/data/hotels?{query}",
            _timeout(float(settings.NUITEE_LIST_TIMEOUT_SECONDS)),
        )
    except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPError) as exc:
        logger.warning("nuitee_hotel_list_failed", error=type(exc).__name__)
        return []

    rows = payload.get("data") if isinstance(payload, dict) else None
    hotels: dict[str, NuiteeStay] = {}
    if isinstance(rows, list):
        for row in rows:
            if not isinstance(row, dict):
                continue
            stay = _hotel_from_row(row)
            if stay is not None:
                hotels[stay.hotel_id] = stay
    if not hotels:
        return []
    if checkin is None or checkout is None or checkout <= checkin:
        return list(hotels.values())

    hotel_ids = list(hotels)
    batches = [
        hotel_ids[index : index + _RATES_BATCH_SIZE]
        for index in range(0, len(hotel_ids), _RATES_BATCH_SIZE)
    ]
    timeout = _timeout(float(settings.NUITEE_RATES_TIMEOUT_SECONDS))
    rates_url = f"{base}/hotels/rates"
    payloads = await asyncio.gather(
        *[
            _rates_payload(
                rates_url,
                {
                    "hotelIds": batch,
                    "occupancies": [{"adults": int(settings.NUITEE_DEFAULT_ADULTS)}],
                    "currency": settings.NUITEE_CURRENCY,
                    "checkin": checkin.isoformat(),
                    "checkout": checkout.isoformat(),
                    "includeHotelData": True,
                    "maxRatesPerHotel": 1,
                    "timeout": int(settings.NUITEE_RATES_TIMEOUT_SECONDS),
                },
                timeout,
            )
            for batch in batches
        ]
    )
    priced: dict[str, NuiteeStay] = dict(hotels)
    for rates_payload in payloads:
        if not rates_payload:
            continue
        sandbox = bool(rates_payload.get("sandbox"))
        rate_rows = rates_payload.get("data")
        if isinstance(rate_rows, list):
            for item in rate_rows:
                if not isinstance(item, dict):
                    continue
                hotel_id = str(item.get("hotelId") or "").strip()
                current = priced.get(hotel_id)
                if current is None:
                    continue
                amount, currency = _best_rate(item)
                priced[hotel_id] = NuiteeStay(
                    hotel_id=current.hotel_id,
                    name=current.name,
                    lat=current.lat,
                    lng=current.lng,
                    photo_url=current.photo_url,
                    star_rating=current.star_rating,
                    price_total=amount,
                    price_currency=currency,
                    sandbox=sandbox and amount is not None,
                    available=amount is not None,
                )
        hotel_meta = rates_payload.get("hotels")
        if isinstance(hotel_meta, list):
            for row in hotel_meta:
                if not isinstance(row, dict):
                    continue
                hotel_id = str(row.get("id") or "").strip()
                current = priced.get(hotel_id)
                if current is None:
                    continue
                priced[hotel_id] = NuiteeStay(
                    hotel_id=current.hotel_id,
                    name=current.name or str(row.get("name") or "").strip(),
                    lat=current.lat,
                    lng=current.lng,
                    photo_url=current.photo_url
                    or _https_photo(row.get("main_photo") or row.get("thumbnail")),
                    star_rating=current.star_rating or _as_float(row.get("stars")),
                    price_total=current.price_total,
                    price_currency=current.price_currency,
                    sandbox=current.sandbox,
                    available=current.available,
                )
    return list(priced.values())


async def _rates_payload(
    url: str, body: dict[str, Any], timeout: httpx.Timeout
) -> dict[str, Any]:
    try:
        payload = await _post_json(url, body, timeout)
    except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPError) as exc:
        logger.warning("nuitee_rates_failed", error=type(exc).__name__)
        return {}
    error = payload.get("error")
    if error:
        code = error.get("code") if isinstance(error, dict) else None
        if code in {2001, "2001"}:
            return {}
        logger.warning("nuitee_rates_error_object")
        return {}
    return payload


def _text(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _display_total(journey: dict[str, Any]) -> tuple[float | None, str | None]:
    offer = journey.get("cheapestOffer")
    if not isinstance(offer, dict):
        return None, None
    pricing = offer.get("pricing")
    if not isinstance(pricing, dict):
        return None, None
    display = pricing.get("display")
    if not isinstance(display, dict):
        return None, None
    return _as_float(display.get("total")), _text(display.get("currency"))


def _segment_flight_number(segment: dict[str, Any]) -> str | None:
    carrier = segment.get("carrier") if isinstance(segment.get("carrier"), dict) else {}
    flight = segment.get("flight") if isinstance(segment.get("flight"), dict) else {}
    code = _text(carrier.get("marketingCode"))
    number = _text(flight.get("marketingNumber"))
    if code and number:
        return f"{code} {number}"
    return number


def _leg_from_segments(
    segments: list[dict[str, Any]],
    connections: list[dict[str, Any]],
    direction: str,
) -> NuiteeFlightLeg | None:
    directed = [
        segment
        for segment in segments
        if str(segment.get("direction") or "OUTBOUND").upper() == direction
    ]
    if not directed:
        return None
    numbers: list[str] = []
    airlines: list[str] = []
    for segment in directed:
        number = _segment_flight_number(segment)
        if number and number not in numbers:
            numbers.append(number)
        carrier = segment.get("carrier") if isinstance(segment.get("carrier"), dict) else {}
        airline = _text(carrier.get("marketingName"))
        if airline and airline not in airlines:
            airlines.append(airline)
    airports: list[str] = []
    for connection in connections:
        if str(connection.get("direction") or "OUTBOUND").upper() != direction:
            continue
        code = _text(connection.get("arrivalAirportCode")) or _text(
            connection.get("departureAirportCode")
        )
        if code and code not in airports:
            airports.append(code)
    if not airports and len(directed) > 1:
        for segment in directed[:-1]:
            code = _text(segment.get("destinationCode"))
            if code and code not in airports:
                airports.append(code)
    first = directed[0]
    last = directed[-1]
    connection_status = "unknown"
    if airports:
        connection_status = "connecting"
    elif len(directed) == 1:
        connection_status = "direct"
    return NuiteeFlightLeg(
        flight_number=" / ".join(numbers) if numbers else None,
        airline=" / ".join(airlines) if airlines else None,
        departure_at=_text(first.get("departureTime")),
        arrival_at=_text(last.get("arrivalTime")),
        connection_airports=tuple(airports),
        connection_status=connection_status,
    )


def _quote_from_journey(journey: dict[str, Any]) -> NuiteeFlightQuote | None:
    segments_raw = journey.get("segments")
    segments = [row for row in segments_raw if isinstance(row, dict)] if isinstance(segments_raw, list) else []
    connections_raw = journey.get("connections")
    connections = (
        [row for row in connections_raw if isinstance(row, dict)]
        if isinstance(connections_raw, list)
        else []
    )
    fare_total, fare_currency = _display_total(journey)
    outbound = _leg_from_segments(segments, connections, "OUTBOUND")
    inbound = _leg_from_segments(segments, connections, "INBOUND")
    if fare_total is None and outbound is None and inbound is None:
        return None
    return NuiteeFlightQuote(
        fare_total=fare_total,
        fare_currency=fare_currency,
        outbound=outbound,
        inbound=inbound,
    )


def _cheapest_journey(journeys: list[Any]) -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    best_total: float | None = None
    first: dict[str, Any] | None = None
    for item in journeys:
        if not isinstance(item, dict):
            continue
        if first is None:
            first = item
        total, _currency = _display_total(item)
        if total is None:
            continue
        if best_total is None or total < best_total:
            best = item
            best_total = total
    return best or first


async def fetch_nuitee_flights(
    origin_iata: str,
    destination_iata: str,
    outbound_date: date,
    inbound_date: date | None = None,
) -> NuiteeFlightQuote | None:
    """Return the cheapest sourced journey. None on disable, miss, or provider failure."""
    if not nuitee_flight_enabled():
        return None
    origin = origin_iata.strip().upper()
    destination = destination_iata.strip().upper()
    if not origin or not destination:
        return None
    settings = get_settings()
    legs: list[dict[str, str]] = [
        {
            "origin": origin,
            "destination": destination,
            "date": outbound_date.isoformat(),
            "direction": "OUTBOUND",
        }
    ]
    if inbound_date is not None:
        legs.append(
            {
                "origin": destination,
                "destination": origin,
                "date": inbound_date.isoformat(),
                "direction": "INBOUND",
            }
        )
    body = {
        "legs": legs,
        "adults": int(settings.NUITEE_FLIGHT_ADULTS),
        "currency": settings.NUITEE_CURRENCY,
        "sort": {"sortBy": "price", "sortOrder": "asc"},
    }
    try:
        payload = await _post_json(
            f"{settings.NUITEE_API_BASE_URL.rstrip('/')}/flights/rates",
            body,
            _timeout(float(settings.NUITEE_FLIGHT_TIMEOUT_SECONDS)),
        )
    except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPError) as exc:
        logger.warning("nuitee_flights_failed", error=type(exc).__name__)
        return None
    if payload.get("error"):
        logger.warning("nuitee_flights_error_object")
        return None
    rows = payload.get("data")
    first = rows[0] if isinstance(rows, list) and rows and isinstance(rows[0], dict) else None
    journeys = first.get("journeys") if isinstance(first, dict) else None
    if not isinstance(journeys, list) or not journeys:
        return None
    chosen = _cheapest_journey(journeys)
    if chosen is None:
        return None
    return _quote_from_journey(chosen)
