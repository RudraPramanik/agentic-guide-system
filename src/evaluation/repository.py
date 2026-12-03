"""Evaluation repository — persist TripEvaluation rows (P5.10 / P7.5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select

from src.core.database.base_repository import BaseRepository
from src.evaluation.models import TripEvaluation


class EvaluationRepository(BaseRepository[TripEvaluation, uuid.UUID]):
    """Flush-only creates for generation records; flag helpers for edits."""

    async def create_generation(self, data: dict) -> TripEvaluation:
        return await self.create(data)

    async def get_latest_for_trip(self, trip_id: uuid.UUID) -> TripEvaluation | None:
        """Return newest TripEvaluation for trip_id, or None."""
        stmt = (
            select(TripEvaluation)
            .where(TripEvaluation.trip_id == trip_id)
            .order_by(TripEvaluation.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def sum_cost_since(self, since: datetime) -> tuple[Decimal, int]:
        """(sum of priced cost estimates, count of unpriced rows), created at or after ``since``.

        A NULL estimate means cost unknown. It is counted apart and never added as zero.
        """
        priced = select(func.coalesce(func.sum(TripEvaluation.llm_cost_estimate), 0)).where(
            TripEvaluation.created_at >= since,
            TripEvaluation.llm_cost_estimate.is_not(None),
        )
        unpriced = select(func.count()).select_from(TripEvaluation).where(
            TripEvaluation.created_at >= since,
            TripEvaluation.llm_cost_estimate.is_(None),
        )
        total = (await self.session.execute(priced)).scalar_one()
        missing = (await self.session.execute(unpriced)).scalar_one()
        return Decimal(total), int(missing)

    async def list_recent(self, limit: int) -> list[TripEvaluation]:
        """Newest rows first, read-only. Used by the dashboard panel check."""
        stmt = (
            select(TripEvaluation)
            .order_by(TripEvaluation.created_at.desc())
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def mark_user_edited(self, evaluation: TripEvaluation) -> TripEvaluation:
        """Set user_edited=True on the given row. Flush-only."""
        evaluation.user_edited = True
        await self.session.flush()
        return evaluation
