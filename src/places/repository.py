"""Place repository — atomic PostGIS upsert, geography radius, destination list/count."""

from __future__ import annotations

import uuid

from geoalchemy2 import Geography
from geoalchemy2.functions import ST_DWithin, ST_MakePoint, ST_SetSRID
from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import insert

from src.core.database.base_repository import BaseRepository
from src.core.pagination import PageParams
from src.geo.schemas import RawPOI
from src.places.models import Place

_LODGING_CATEGORY = "lodging"


class PlaceRepository(BaseRepository[Place, uuid.UUID]):

    async def upsert_from_poi(self, poi: RawPOI, destination_id: uuid.UUID) -> Place:
        """Atomic INSERT ... ON CONFLICT (osm_id) DO UPDATE ... RETURNING.

        Flush/execute only — no commit. Returns the RETURNING row directly
        (no separate SELECT by osm_id).
        """
        location = ST_SetSRID(ST_MakePoint(poi.lng, poi.lat), 4326)
        stmt = (
            insert(Place)
            .values(
                osm_id=poi.osm_id,
                name=poi.name,
                category=poi.category,
                tags=poi.raw_tags,
                location=location,
                destination_id=destination_id,
            )
            .on_conflict_do_update(
                index_elements=[Place.osm_id],
                set_=dict(
                    name=poi.name,
                    category=poi.category,
                    tags=poi.raw_tags,
                    location=location,
                    destination_id=destination_id,
                    updated_at=func.now(),
                ),
            )
            .returning(Place)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one()

    async def upsert_lodging(self, poi: RawPOI, destination_id: uuid.UUID) -> Place:
        """Insert lodging. On osm_id conflict with a non-lodging row, leave it unchanged."""
        location = ST_SetSRID(ST_MakePoint(poi.lng, poi.lat), 4326)
        stmt = (
            insert(Place)
            .values(
                osm_id=poi.osm_id,
                name=poi.name,
                category=_LODGING_CATEGORY,
                tags=poi.raw_tags,
                location=location,
                destination_id=destination_id,
            )
            .on_conflict_do_update(
                index_elements=[Place.osm_id],
                set_=dict(
                    name=poi.name,
                    category=_LODGING_CATEGORY,
                    tags=poi.raw_tags,
                    location=location,
                    destination_id=destination_id,
                    updated_at=func.now(),
                ),
                where=(Place.category == _LODGING_CATEGORY),
            )
            .returning(Place)
        )
        result = await self.session.execute(stmt)
        row = result.scalar_one_or_none()
        if row is not None:
            return row
        existing = await self.session.execute(
            select(Place).where(Place.osm_id == poi.osm_id)
        )
        return existing.scalar_one()

    async def find_within_radius(
        self, lat: float, lng: float, radius_km: float, *, limit: int = 100
    ) -> list[Place]:
        """Return non-deleted places within radius_km (geography / meters)."""
        stmt = (
            select(Place)
            .where(
                self._soft_delete_filter(),
                ST_DWithin(
                    cast(Place.location, Geography),
                    cast(ST_SetSRID(ST_MakePoint(lng, lat), 4326), Geography),
                    radius_km * 1000,
                ),
            )
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_destination(
        self, destination_id: uuid.UUID, params: PageParams
    ) -> tuple[list[Place], int]:
        """Paginated non-deleted non-lodging places for a destination."""
        base_stmt = select(Place).where(
            self._soft_delete_filter(),
            Place.destination_id == destination_id,
            Place.category != _LODGING_CATEGORY,
        )
        count_stmt = select(func.count()).select_from(base_stmt.subquery())
        total: int = (await self.session.execute(count_stmt)).scalar_one()
        ordered = base_stmt.order_by(Place.created_at.desc())
        paginated = ordered.offset(params.offset).limit(params.size)
        items = list((await self.session.execute(paginated)).scalars().all())
        return items, total

    async def list_all_for_destination(self, destination_id: uuid.UUID) -> list[Place]:
        """Every non-deleted non-lodging place for one destination. No page cap."""
        stmt = select(Place).where(
            Place.destination_id == destination_id,
            self._soft_delete_filter(),
            Place.category != _LODGING_CATEGORY,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_lodging_for_destination(
        self, destination_id: uuid.UUID
    ) -> list[Place]:
        """Every non-deleted lodging place for one destination."""
        stmt = select(Place).where(
            Place.destination_id == destination_id,
            self._soft_delete_filter(),
            Place.category == _LODGING_CATEGORY,
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def count_by_destination(self, destination_id: uuid.UUID) -> int:
        """COUNT non-deleted non-lodging places — used by seed script."""
        stmt = select(func.count()).select_from(Place).where(
            Place.destination_id == destination_id,
            self._soft_delete_filter(),
            Place.category != _LODGING_CATEGORY,
        )
        return (await self.session.execute(stmt)).scalar_one()

    async def count_lodging_for_destination(self, destination_id: uuid.UUID) -> int:
        """COUNT non-deleted lodging places for a destination."""
        stmt = select(func.count()).select_from(Place).where(
            Place.destination_id == destination_id,
            self._soft_delete_filter(),
            Place.category == _LODGING_CATEGORY,
        )
        return (await self.session.execute(stmt)).scalar_one()
