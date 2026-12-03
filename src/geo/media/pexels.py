"""Pexels stock photo for an area. Optional fallback for the destination area photo only.

Off unless PEXELS_API_KEY is set. The caller also requires `pexels` in MEDIA_SOURCES, and the image
host must be in MEDIA_ALLOWED_HOSTS (add `images.pexels.com` only after recording one real response).
A stock search by place name is the failure that gave wrong stop photos, so a photo is accepted only
when its description shares a distinctive word with the area name. Pexels gives no coordinates, so the
description is the only evidence.

The size and shape rule is applied to the original photo. The URL returned is Pexels' own `landscape`
rendition (1200 by 627), which needs no client-side crop.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from src.config import get_settings
from src.core.observability.logging import get_logger
from src.geo.media.credit import plain_credit
from src.geo.media.name_match import distinctive_words, text_shares_distinctive_word
from src.geo.media.outcome import ProviderResult
from src.geo.media.schemas import PlaceMedia
from src.geo.media.still_image import hero_dimensions_ok, url_is_still_image
from src.geo.media.url_policy import check_provider_url

logger = get_logger(__name__)

PEXELS_SEARCH_URL = "https://api.pexels.com/v1/search"
PER_PAGE = 5
_HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=10.0, write=5.0, pool=5.0)
_AUTH_REJECTED = frozenset({401, 403})


def _is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
        return True
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.is_server_error
    return False


@retry(
    stop=stop_after_attempt(2),
    wait=wait_exponential(min=1, max=4),
    retry=retry_if_exception(_is_retryable),
    reraise=True,
)
async def _search(query: str, api_key: str, user_agent: str | None) -> dict:
    headers = {"Authorization": api_key, "Accept": "application/json"}
    if user_agent:
        headers["User-Agent"] = user_agent
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        response = await client.get(
            PEXELS_SEARCH_URL,
            params={"query": query, "orientation": "landscape", "size": "large", "per_page": PER_PAGE},
            headers=headers,
        )
    # 429 and 5xx are "no answer". A rejected key is also "no answer": caching it as "no photo"
    # would hide the photo for good once the key is fixed.
    if response.status_code == 429 or response.status_code >= 500 or response.status_code in _AUTH_REJECTED:
        response.raise_for_status()
    if 400 <= response.status_code < 500:
        return {}
    data = response.json()
    return data if isinstance(data, dict) else {}


def _credit(photo: dict) -> str:
    photographer = plain_credit(photo.get("photographer"))
    return f"Photo by {photographer} on Pexels" if photographer else "Photo on Pexels"


def _item_from(photo: object, area_name: str) -> PlaceMedia | None:
    if not isinstance(photo, dict):
        return None
    if not hero_dimensions_ok(photo.get("width"), photo.get("height")):
        return None
    if not text_shares_distinctive_word(area_name, photo.get("alt")):
        return None
    src = photo.get("src")
    url = src.get("landscape") if isinstance(src, dict) else None
    if not isinstance(url, str) or not check_provider_url("pexels", url, logger):
        return None
    if not url_is_still_image(url):
        return None
    return PlaceMedia(
        url=url,
        source="pexels",
        attribution=_credit(photo),
        fetched_at=datetime.now(UTC),
    )


async def resolve_pexels(area_name: str | None) -> ProviderResult:
    """One stock photo for the area, or a miss. Skipped without a key or without a distinctive name."""
    settings = get_settings()
    api_key = (settings.PEXELS_API_KEY or "").strip()
    if not api_key or not distinctive_words(area_name):
        return ProviderResult.skipped()
    assert area_name is not None
    user_agent = (settings.WIKIMEDIA_USER_AGENT or settings.NOMINATIM_USER_AGENT or "").strip() or None
    try:
        data = await _search(area_name, api_key, user_agent)
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("pexels_failed", error=type(exc).__name__)
        return ProviderResult.error()
    for photo in data.get("photos") or []:
        item = _item_from(photo, area_name)
        if item is not None:
            return ProviderResult.hit(item)
    return ProviderResult.miss()
