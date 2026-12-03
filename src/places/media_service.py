"""Resolve and cache place media; trip batch read for routed stops.

A trip read resolves its unresolved stops concurrently, under a semaphore and a wall-clock budget.
Providers work on `PlaceSnapshot` copies, so no background task touches the session. Results are
written in the request task with one commit. A stop that is not finished inside the budget stays
unresolved (`places.media` stays NULL), and the next read tries it again.
"""

from __future__ import annotations

import asyncio
import time
import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from src.config import get_settings
from src.core.observability.logging import get_logger
from src.geo.media import MediaResolution, resolve_place_media_detailed
from src.geo.media.cache_read import items_from_cache
from src.geo.media.snapshot import PlaceSnapshot
from src.places.models import Place
from src.places.repository import PlaceRepository
from src.trips.models import StopStatus, TripPlace
from src.trips.schemas import PlaceMediaOut, TripPlaceMediaOut
from src.trips.service import TripService


def _routed_statuses() -> set[str]:
    return {StopStatus.CONFIRMED.value, StopStatus.USER_ADDED.value}


def _is_routed_row(trip_place: TripPlace) -> bool:
    status = trip_place.stop_status
    value = status.value if isinstance(status, StopStatus) else str(status)
    return value in _routed_statuses()


# A stop never shows a stock photo: `pexels` belongs to the destination area read only.
_SHOWABLE_SOURCES = frozenset({"osm", "wikimedia", "opentripmap"})
log = get_logger(__name__)


def _items_from_cache(raw: list | None) -> list[PlaceMediaOut]:
    """Stored items that pass the rules now. A row stored before a rule changed
    is filtered here, so it is not shown just because it was written earlier."""
    return [
        PlaceMediaOut(
            url=item.url,
            source=item.source,
            attribution=item.attribution,
            fetched_at=item.fetched_at,
        )
        for item in items_from_cache(raw, _SHOWABLE_SOURCES)
    ]


class PlaceMediaService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = PlaceRepository(session)

    def _apply_resolution(
        self, place: Place, resolution: MediaResolution
    ) -> list[PlaceMediaOut] | None:
        """Store a finished resolution on the place (no commit). Returns None when the place
        must stay unresolved: a provider errored and nothing showable was found. Caching [] there
        would turn a timeout into a permanent "no photo"."""
        if not resolution.items and not resolution.clean:
            return None
        payload = [item.model_dump(mode="json") for item in resolution.items]
        place.media = payload
        flag_modified(place, "media")
        return _items_from_cache(payload)

    async def _resolve_and_cache(self, place: Place) -> list[PlaceMediaOut]:
        if place.media is not None:
            return _items_from_cache(place.media)

        if not get_settings().MEDIA_ENRICH_ENABLED:
            return []

        resolution = await resolve_place_media_detailed(PlaceSnapshot.from_place(place))
        items = self._apply_resolution(place, resolution)
        if items is None:
            return []
        await self.session.flush()
        await self.session.commit()
        return items

    async def get_for_place(self, place_id: uuid.UUID) -> list[PlaceMediaOut]:
        place = await self.repo.get_by_id_or_raise(place_id)
        return await self._resolve_and_cache(place)

    async def _resolve_pending(self, places: list[Place]) -> dict[uuid.UUID, MediaResolution]:
        """Resolve each place at most once, with at most MEDIA_RESOLVE_CONCURRENCY in flight.
        Returns only the places that finished inside MEDIA_TRIP_BUDGET_SECONDS. Unfinished tasks
        are cancelled and absent from the result."""
        settings = get_settings()
        started = time.monotonic()
        limiter = asyncio.Semaphore(settings.MEDIA_RESOLVE_CONCURRENCY)

        async def resolve_one(snapshot: PlaceSnapshot) -> MediaResolution:
            async with limiter:
                return await resolve_place_media_detailed(snapshot)

        # Snapshots are built here, in the request task, before any background work starts.
        task_place: dict[asyncio.Task[MediaResolution], uuid.UUID] = {
            asyncio.create_task(resolve_one(PlaceSnapshot.from_place(place))): place.id
            for place in places
        }
        try:
            done, not_done = await asyncio.wait(
                list(task_place), timeout=settings.MEDIA_TRIP_BUDGET_SECONDS
            )
        finally:
            for task in task_place:
                if not task.done():
                    task.cancel()
        if not_done:
            await asyncio.gather(*not_done, return_exceptions=True)

        resolved: dict[uuid.UUID, MediaResolution] = {}
        crashed = 0
        for task in done:
            if task.cancelled() or task.exception() is not None:
                crashed += 1
                continue
            resolved[task_place[task]] = task.result()

        log.info(
            "trip_media_resolved",
            places=len(places),
            finished=len(resolved),
            unfinished=len(places) - len(resolved),
            crashed=crashed,
            budget_expired=bool(not_done),
            budget_seconds=settings.MEDIA_TRIP_BUDGET_SECONDS,
            elapsed_ms=round((time.monotonic() - started) * 1000),
        )
        return resolved

    async def list_for_trip(
        self,
        trip_id: uuid.UUID,
        *,
        user_id: uuid.UUID | None,
        session_id: str | None,
    ) -> list[TripPlaceMediaOut]:
        trip = await TripService(self.session).get_for_access(
            trip_id, user_id=user_id, session_id=session_id
        )
        flag_on = get_settings().CANONICAL_TRIP_V2_ENABLED
        rows = list(trip.places or [])
        if flag_on:
            rows = [tp for tp in rows if _is_routed_row(tp)]
        rows.sort(key=lambda tp: (int(tp.day_number), int(tp.order_in_day)))

        # Pass 1 (no provider calls): find each stop's place and what is already known.
        row_places: list[Place | None] = []
        items_by_place: dict[uuid.UUID, list[PlaceMediaOut]] = {}
        pending: dict[uuid.UUID, Place] = {}
        for tp in rows:
            place = getattr(tp, "place", None)
            if place is None:
                place = await self.repo.get_by_id(tp.place_id)
            row_places.append(place)
            if place is None or place.id in items_by_place or place.id in pending:
                continue
            if place.media is not None:
                items_by_place[place.id] = _items_from_cache(place.media)
            elif get_settings().MEDIA_ENRICH_ENABLED:
                pending[place.id] = place

        # Pass 2: resolve each unknown place once, in parallel, within the budget.
        if pending:
            resolved = await self._resolve_pending(list(pending.values()))
            wrote = False
            for place_id, resolution in resolved.items():
                items = self._apply_resolution(pending[place_id], resolution)
                if items is None:
                    continue
                items_by_place[place_id] = items
                wrote = True
            if wrote:
                await self.session.flush()
                await self.session.commit()

        # Pass 3: answer in the original order. A stop with no known place gets an empty list.
        out: list[TripPlaceMediaOut] = []
        for tp, place in zip(rows, row_places, strict=True):
            items = items_by_place.get(place.id, []) if place is not None else []
            out.append(TripPlaceMediaOut(place_id=tp.place_id, items=items))
        return out
