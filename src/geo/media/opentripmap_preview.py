"""OpenTripMap preview image — fail-soft; skipped when API key is empty."""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.core.observability.logging import get_logger
from src.geo.media.outcome import ProviderResult
from src.geo.media.schemas import PlaceMedia
from src.geo.media.snapshot import PlaceSnapshot
from src.geo.media.still_image import url_is_still_image
from src.geo.media.url_policy import check_provider_url

logger = get_logger(__name__)

_HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=8.0, write=5.0, pool=5.0)


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.is_server_error
    return False


def _otm_xid(place: PlaceSnapshot) -> str | None:
    osm_id = place.osm_id or ""
    if osm_id.startswith("otm:"):
        return osm_id[4:]
    tags = place.tags
    xid = tags.get("xid") or tags.get("otm_xid")
    if isinstance(xid, str) and xid.strip():
        return xid.strip()
    return None


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(min=1, max=4),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def _fetch_detail(xid: str, api_key: str, base_url: str) -> dict:
    url = f"{base_url.rstrip('/')}/places/xid/{xid}"
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        response = await client.get(url, params={"apikey": api_key})
    # 429 and 5xx are "no answer" (raised). Other 4xx are a clean miss (empty).
    if response.status_code == 429 or response.status_code >= 500:
        response.raise_for_status()
    if 400 <= response.status_code < 500:
        return {}
    data = response.json()
    return data if isinstance(data, dict) else {}


async def resolve_opentripmap(place: PlaceSnapshot) -> ProviderResult:
    settings = get_settings()
    api_key = (settings.OPENTRIPMAP_API_KEY or "").strip()
    if not api_key:
        return ProviderResult.skipped()
    xid = _otm_xid(place)
    if xid is None:
        return ProviderResult.skipped()
    try:
        data = await _fetch_detail(xid, api_key, settings.OPENTRIPMAP_BASE_URL)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning(
            "opentripmap_media_failed",
            place_id=str(place.id),
            error=type(exc).__name__,
        )
        return ProviderResult.error()

    preview = data.get("preview") or {}
    url = preview.get("source") if isinstance(preview, dict) else None
    if not isinstance(url, str):
        url = data.get("image")
    if not isinstance(url, str):
        return ProviderResult.miss()
    url = url.strip()
    if not check_provider_url("opentripmap", url, logger) or not url_is_still_image(url):
        return ProviderResult.miss()
    return ProviderResult.hit(
        PlaceMedia(
            url=url,
            source="opentripmap",
            attribution="OpenTripMap",
            fetched_at=datetime.now(timezone.utc),
        )
    )
