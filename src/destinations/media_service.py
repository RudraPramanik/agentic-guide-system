"""Destination area photo read: cache-aside, bounded, fail-soft.

`GET /destinations/{id}/media` returns at most one credited photo of the destination's city or area.
`destinations.media` is NULL until resolved, [] after a clean "no photo", else one stored item.

Bounds, all in this process:
- a wall-clock budget (MEDIA_AREA_BUDGET_SECONDS) for one resolution;
- one resolution at a time per destination (a second read waits, then reads the stored result);
- a short cooldown after a failed or timed-out resolution, so a refresh storm cannot hammer
  Nominatim, Wikidata, or Commons.
With several workers a destination can resolve twice. The result is the same, so that is accepted.

The ladder works on a copy of the destination fields, so a cancelled resolution never touches the
session. A resolution that errored and found nothing stores nothing, so the next read tries again.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from src.config import get_settings
from src.core.observability.logging import get_logger
from src.destinations.exceptions import DestinationNotFoundError
from src.destinations.models import Destination
from src.destinations.repository import DestinationRepository
from src.geo.media.area import AreaInput, resolve_area_media
from src.geo.media.cache_read import items_from_cache
from src.trips.schemas import DestinationMediaOut, PlaceMediaOut

log = get_logger(__name__)

# The area read produces Wikimedia photos, or a stock photo. Nothing else may be shown from it.
_AREA_SOURCES = frozenset({"wikimedia", "pexels"})
COOLDOWN_SECONDS = 60.0

_cooldown_until: dict[uuid.UUID, float] = {}
# destination id -> [lock, number of reads holding or waiting for it]
_locks: dict[uuid.UUID, list] = {}


@asynccontextmanager
async def _one_at_a_time(key: uuid.UUID) -> AsyncIterator[None]:
    entry = _locks.setdefault(key, [asyncio.Lock(), 0])
    entry[1] += 1
    try:
        async with entry[0]:
            yield
    finally:
        entry[1] -= 1
        if entry[1] == 0:
            _locks.pop(key, None)


def _cooling_down(key: uuid.UUID) -> bool:
    until = _cooldown_until.get(key)
    if until is None:
        return False
    if time.monotonic() >= until:
        _cooldown_until.pop(key, None)
        return False
    return True


def _start_cooldown(key: uuid.UUID) -> None:
    now = time.monotonic()
    for stale in [k for k, until in _cooldown_until.items() if until <= now]:
        _cooldown_until.pop(stale, None)
    _cooldown_until[key] = now + COOLDOWN_SECONDS


def _reset_state_for_tests() -> None:
    """Test-only reset of the in-process lock and cooldown tables."""
    _cooldown_until.clear()
    _locks.clear()


def _out_from(raw_media: list | None, area_name: str | None) -> DestinationMediaOut:
    """The response for stored media, checked against today's rules. No photo means no area name."""
    items = [
        PlaceMediaOut(
            url=item.url,
            source=item.source,
            attribution=item.attribution,
            fetched_at=item.fetched_at,
        )
        for item in items_from_cache(raw_media, _AREA_SOURCES)
    ]
    return DestinationMediaOut(area_name=area_name if items else None, items=items)


class DestinationMediaService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = DestinationRepository(session)

    async def get(self, destination_id: uuid.UUID) -> DestinationMediaOut:
        dest = await self.repo.get_by_id(destination_id)
        if dest is None:
            raise DestinationNotFoundError(destination_id=str(destination_id))
        if dest.media is not None:
            return _out_from(dest.media, dest.area_name)
        if not get_settings().MEDIA_ENRICH_ENABLED:
            return DestinationMediaOut()
        if _cooling_down(dest.id):
            return DestinationMediaOut()

        async with _one_at_a_time(dest.id):
            # A read that was waiting sees what the first one stored (or that it failed).
            await self.repo.reload_area_media(dest)
            if dest.media is not None:
                return _out_from(dest.media, dest.area_name)
            if _cooling_down(dest.id):
                return DestinationMediaOut()
            return await self._resolve_and_store(dest)

    async def _resolve_and_store(self, dest: Destination) -> DestinationMediaOut:
        destination_id = dest.id
        area = AreaInput(
            name=dest.name,
            osm_place_id=dest.osm_place_id,
            lat=dest.lat,
            lng=dest.lng,
        )
        budget = get_settings().MEDIA_AREA_BUDGET_SECONDS
        started = time.monotonic()
        try:
            resolution = await asyncio.wait_for(resolve_area_media(area), timeout=budget)
        except (asyncio.TimeoutError, TimeoutError):
            log.info("destination_media_budget_expired", destination_id=str(destination_id), budget_seconds=budget)
            _start_cooldown(destination_id)
            return DestinationMediaOut()
        except Exception as exc:  # fail-soft: a provider bug must not become a 500
            log.warning(
                "destination_media_crashed", destination_id=str(destination_id), error=type(exc).__name__
            )
            _start_cooldown(destination_id)
            return DestinationMediaOut()

        log.info(
            "destination_media_resolved",
            destination_id=str(destination_id),
            found=bool(resolution.items),
            clean=resolution.clean,
            elapsed_ms=round((time.monotonic() - started) * 1000),
        )
        if not resolution.items and not resolution.clean:
            # A provider errored and nothing was found. Caching [] would turn a timeout into a
            # permanent "no photo", so the destination stays unresolved.
            _start_cooldown(destination_id)
            return DestinationMediaOut()

        payload = [item.model_dump(mode="json") for item in resolution.items]
        area_name = resolution.area_name if payload else None
        # Build the answer before commit: commit expires the row, and a lazy load here would fail.
        out = _out_from(payload, area_name)
        await self.repo.set_area_media(
            dest,
            media=payload,
            area_name=area_name,
            area_wikidata=resolution.area_wikidata if payload else None,
        )
        await self.session.commit()
        return out
