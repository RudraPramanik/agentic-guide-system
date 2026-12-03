"""Destination area photo: one credited photo of the destination's city or area.

The area is found by identity, not by a name search. Candidates are tried in order:
1. the destination's own Wikidata entity (Nominatim `lookup` of its OSM object);
2. the entity of the city that contains its point (Nominatim `reverse`, city scale), for a street,
   a bank, a cafe, or anything else with no entity or no usable image of its own.

Each entity gives its main image, then its English Wikipedia lead image, under the hero rule (size
and shape; see `still_image`). Only when every candidate has no photo does the optional stock
fallback (Pexels) run, and only if its key is set and `pexels` is in MEDIA_SOURCES.

`clean` is False when a call that could have given an answer failed and nothing was found, so the
caller leaves the destination unresolved and the next read tries again.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from src.config import get_settings
from src.core.observability.logging import get_logger
from src.geo.area import AreaCandidate, AreaLookupError, lookup_entity, reverse_city
from src.geo.media.outcome import ProviderResult, ProviderStatus
from src.geo.media.pexels import resolve_pexels
from src.geo.media.schemas import PlaceMedia
from src.geo.media.wikimedia import EntityPhoto, resolve_entity_photo

logger = get_logger(__name__)


@dataclass(frozen=True)
class AreaInput:
    """The destination fields the area ladder reads. A copy, so no background work touches the session."""

    name: str
    osm_place_id: str | None
    lat: float
    lng: float


@dataclass(frozen=True)
class AreaResolution:
    items: list[PlaceMedia]
    area_name: str | None  # what the photo shows (English Wikidata label); None without a photo
    area_wikidata: str | None  # the entity the photo came from; None for a stock photo
    clean: bool  # False when a called provider errored and nothing showable was found


def _enabled_sources() -> set[str]:
    raw = get_settings().MEDIA_SOURCES or ""
    return {p.strip().lower() for p in raw.split(",") if p.strip()}


async def _entity_photo(qid: str) -> EntityPhoto:
    try:
        return await resolve_entity_photo(qid)
    except Exception as exc:  # fail-soft: a provider bug must not become a 500
        logger.warning("area_entity_crashed", qid=qid, error=type(exc).__name__)
        return EntityPhoto(None, ProviderResult.error())


async def _stock_photo(area_name: str) -> ProviderResult:
    try:
        return await resolve_pexels(area_name)
    except Exception as exc:
        logger.warning("area_stock_crashed", error=type(exc).__name__)
        return ProviderResult.error()


async def resolve_area_media(area: AreaInput) -> AreaResolution:
    """At most one credited photo for the area, and whether the answer is clean."""
    enabled = _enabled_sources()
    errored = False
    stock_label: str | None = None

    if "wikimedia" in enabled:
        finders: tuple[Callable[[], Awaitable[AreaCandidate | None]], ...] = (
            lambda: lookup_entity(area.osm_place_id),
            lambda: reverse_city(area.lat, area.lng),
        )
        tried: set[str] = set()
        for find in finders:
            try:
                candidate = await find()
            except AreaLookupError as exc:
                errored = True
                logger.warning("area_lookup_failed", destination=area.name, error=str(exc))
                continue
            except Exception as exc:
                errored = True
                logger.warning("area_lookup_crashed", error=type(exc).__name__)
                continue
            if candidate is None or candidate.wikidata in tried:
                continue
            tried.add(candidate.wikidata)
            photo = await _entity_photo(candidate.wikidata)
            label = photo.label or candidate.name
            # The later candidate is the city, a better stock query than a venue's own name.
            stock_label = label or stock_label
            if photo.result.status is ProviderStatus.HIT and photo.result.item is not None:
                return AreaResolution(
                    items=[photo.result.item],
                    area_name=label or area.name,
                    area_wikidata=candidate.wikidata,
                    clean=True,
                )
            if photo.result.status is ProviderStatus.ERROR:
                errored = True

    if "pexels" in enabled:
        name = stock_label or area.name
        stock = await _stock_photo(name)
        if stock.status is ProviderStatus.HIT and stock.item is not None:
            return AreaResolution(items=[stock.item], area_name=name, area_wikidata=None, clean=True)
        if stock.status is ProviderStatus.ERROR:
            errored = True

    return AreaResolution(items=[], area_name=None, area_wikidata=None, clean=not errored)
