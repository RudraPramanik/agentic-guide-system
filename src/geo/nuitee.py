"""Nuitée hotel list and rates gateway. Fail-soft; never logs the API key."""

from __future__ import annotations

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

    body = {
        "hotelIds": list(hotels),
        "occupancies": [{"adults": int(settings.NUITEE_DEFAULT_ADULTS)}],
        "currency": settings.NUITEE_CURRENCY,
        "checkin": checkin.isoformat(),
        "checkout": checkout.isoformat(),
        "includeHotelData": True,
        "maxRatesPerHotel": 1,
        "timeout": int(settings.NUITEE_RATES_TIMEOUT_SECONDS),
    }
    try:
        rates_payload = await _post_json(
            f"{base}/hotels/rates",
            body,
            _timeout(float(settings.NUITEE_RATES_TIMEOUT_SECONDS)),
        )
    except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPError) as exc:
        logger.warning("nuitee_rates_failed", error=type(exc).__name__)
        return list(hotels.values())

    if rates_payload.get("error"):
        logger.warning("nuitee_rates_error_object")
        return list(hotels.values())

    sandbox = bool(rates_payload.get("sandbox"))
    rate_rows = rates_payload.get("data")
    priced: dict[str, NuiteeStay] = dict(hotels)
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
