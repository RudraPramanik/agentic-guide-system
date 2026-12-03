"""Place media facade — OSM image, then Wikimedia, then OpenTripMap.

`resolve_place_media_detailed` reports two things: the showable item (at most one), and whether
every provider that was called answered cleanly. The caller stores an empty list only when the
answer is clean. A provider error leaves the place unresolved, so the next read tries again.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.config import get_settings
from src.core.observability.logging import get_logger
from src.geo.media.osm_image import resolve_osm_image
from src.geo.media.opentripmap_preview import resolve_opentripmap
from src.geo.media.outcome import ProviderResult, ProviderStatus
from src.geo.media.schemas import PlaceMedia
from src.geo.media.snapshot import PlaceSnapshot
from src.geo.media.wikimedia import resolve_wikimedia

logger = get_logger(__name__)

# Fixed order. MEDIA_SOURCES only enables/disables; it cannot reorder.
_ORDER = ("osm", "wikimedia", "opentripmap")


@dataclass(frozen=True)
class MediaResolution:
    items: list[PlaceMedia]
    clean: bool  # False when any called provider errored and nothing showable was found


def _enabled_sources() -> set[str]:
    raw = get_settings().MEDIA_SOURCES or ""
    return {p.strip().lower() for p in raw.split(",") if p.strip()}


async def _run(source: str, place: PlaceSnapshot) -> ProviderResult:
    if source == "osm":
        return resolve_osm_image(place)
    if source == "wikimedia":
        return await resolve_wikimedia(place)
    return await resolve_opentripmap(place)


async def resolve_place_media_detailed(place: PlaceSnapshot) -> MediaResolution:
    enabled = _enabled_sources()
    clean = True
    for source in _ORDER:
        if source not in enabled:
            continue
        try:
            result = await _run(source, place)
        except Exception as exc:  # fail-soft: a provider bug must not become a 500
            logger.warning("media_provider_crashed", provider=source, error=type(exc).__name__)
            result = ProviderResult.error()
        if result.status is ProviderStatus.ERROR:
            clean = False
        if result.item is not None:
            return MediaResolution(items=[result.item], clean=clean)
    return MediaResolution(items=[], clean=clean)


async def resolve_place_media(place: PlaceSnapshot) -> list[PlaceMedia]:
    """Return at most one credited PlaceMedia. Empty list on total miss."""
    return (await resolve_place_media_detailed(place)).items


__all__ = [
    "MediaResolution",
    "PlaceMedia",
    "PlaceSnapshot",
    "resolve_place_media",
    "resolve_place_media_detailed",
]
