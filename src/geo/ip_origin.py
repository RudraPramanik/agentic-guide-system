"""Resolve a request IP to a city hint. Fail-soft; never raises to the caller."""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.core.observability.logging import get_logger

logger = get_logger(__name__)

_HTTP_TIMEOUT = httpx.Timeout(connect=3.0, read=5.0, write=5.0, pool=3.0)


@dataclass(frozen=True)
class IpOrigin:
    city: str
    country: str
    lat: float
    lng: float


def is_unusable_ip(value: str | None) -> bool:
    if not value or value in {"unknown", "localhost"}:
        return True
    try:
        addr = ipaddress.ip_address(value)
    except ValueError:
        return True
    return bool(
        addr.is_loopback
        or addr.is_private
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_unspecified
    )


@retry(
    retry=retry_if_exception_type((httpx.TimeoutException, httpx.ConnectError)),
    wait=wait_exponential(multiplier=0.2, min=0.2, max=1.0),
    stop=stop_after_attempt(2),
    reraise=True,
)
async def _get_json(url: str) -> dict:
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        response = await client.get(url)
        response.raise_for_status()
        payload = response.json()
        return payload if isinstance(payload, dict) else {}


async def resolve_ip_origin(ip: str | None) -> IpOrigin | None:
    """Return a city hint for ``ip``, or None when lookup cannot be trusted."""
    if is_unusable_ip(ip):
        return None
    settings = get_settings()
    base = str(settings.IP_GEOLOCATION_BASE_URL or "").rstrip("/")
    if not base:
        return None
    url = f"{base}/{ip}"
    try:
        payload = await _get_json(url)
    except Exception as exc:
        logger.warning("ip_origin_lookup_failed", error=type(exc).__name__)
        return None
    if str(payload.get("status") or "").lower() not in {"", "success"}:
        if payload.get("status") == "fail":
            return None
    city = str(payload.get("city") or "").strip()
    country = str(payload.get("country") or payload.get("countryCode") or "").strip()
    try:
        lat = float(payload.get("lat"))
        lng = float(payload.get("lon") if payload.get("lon") is not None else payload.get("lng"))
    except (TypeError, ValueError):
        return None
    if not city:
        return None
    return IpOrigin(city=city, country=country, lat=lat, lng=lng)
