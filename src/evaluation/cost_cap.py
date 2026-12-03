"""Daily LLM spend cap: admission control for fresh generations.

Off unless the enable flag, a cap value and both token prices are all set. Spend today
is the sum of stored cost estimates since the UTC day start. Unknown cost is excluded
and counted, never added as zero.

A failed spend lookup fails open with a warning: the planner rate limit still bounds
spend during a database fault. The cap is a soft bound. Requests admitted before their
own spend row is written can overshoot it by the generations in flight.

Pure functions here (``decide``, the day math, ``cap_configuration``) take plain values,
so the boundary rules are unit-tested without a database.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.observability.logging import get_logger
from src.evaluation.repository import EvaluationRepository

log = get_logger(__name__)

# SSE error code for a refused fresh generation. Additive; no existing code changes.
CAP_REFUSAL_CODE = "generation_capacity_reached"

@dataclass(frozen=True)
class CapConfig:
    enabled: bool
    cap: Decimal | None
    missing: tuple[str, ...]

    @property
    def active(self) -> bool:
        return self.enabled and not self.missing

    @property
    def misconfigured(self) -> bool:
        """Enabled but not fully set. Enforcement is inactive and a startup fault is logged."""
        return self.enabled and bool(self.missing)


def cap_configuration(settings: Any) -> CapConfig:
    missing = tuple(
        name
        for name, value in (
            ("DAILY_SPEND_CAP", settings.DAILY_SPEND_CAP),
            ("LLM_PRICE_INPUT_PER_MILLION", settings.LLM_PRICE_INPUT_PER_MILLION),
            ("LLM_PRICE_OUTPUT_PER_MILLION", settings.LLM_PRICE_OUTPUT_PER_MILLION),
        )
        if value is None
    )
    return CapConfig(
        enabled=settings.DAILY_SPEND_CAP_ENABLED is True,
        cap=settings.DAILY_SPEND_CAP,
        missing=missing,
    )


@dataclass(frozen=True)
class CapCheck:
    allowed: bool
    enforced: bool
    spent: Decimal | None = None
    cap: Decimal | None = None
    retry_after_seconds: int | None = None
    lookup_failed: bool = False


def decide(spent: Decimal, cap: Decimal) -> bool:
    """True when a fresh generation may start. At the cap is already refused."""
    return spent < cap


def _utc(now: datetime) -> datetime:
    if now.tzinfo is None:
        raise ValueError("cap clock must return a timezone-aware datetime")
    return now.astimezone(timezone.utc)


def utc_day_start(now: datetime) -> datetime:
    """UTC midnight that starts the day of ``now``, as a naive UTC value.

    ``created_at`` is a naive timestamp written by the database ``now()``. The database
    runs in UTC (verified against the local stack), so this comparison is on the same
    clock as the stored rows.
    """
    aware = _utc(now)
    return aware.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None)


def seconds_until_next_utc_day(now: datetime) -> int:
    aware = _utc(now)
    next_day = aware.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    return max(1, math.ceil((next_day - aware).total_seconds()))


def log_configuration_fault(settings: Any, logger: Any) -> None:
    """Startup: enabled but incomplete means enforcement is inactive. Logged, never fatal."""
    config = cap_configuration(settings)
    if config.misconfigured:
        logger.error(
            "spend_cap_misconfigured",
            missing=list(config.missing),
            enforcement="inactive",
        )


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Process-local. The unpriced count is logged once per UTC day (design D7), so a busy
# day does not log on every fresh generation.
_unpriced_logged_on: date | None = None


def _reset_unpriced_log_for_tests() -> None:
    global _unpriced_logged_on
    _unpriced_logged_on = None


def _log_unpriced_once(now: datetime, unpriced: int) -> None:
    global _unpriced_logged_on
    if unpriced <= 0:
        return
    day = _utc(now).date()
    if _unpriced_logged_on == day:
        return
    _unpriced_logged_on = day
    log.info("spend_cap_unpriced_rows_excluded", count=unpriced, day=day.isoformat())


class CostCapService:
    """Admission check for one fresh generation. Reads spend, never writes it."""

    def __init__(
        self,
        db: AsyncSession,
        *,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.db = db
        self.repo = EvaluationRepository(db)
        self._clock = clock

    async def check(self, config: CapConfig) -> CapCheck:
        if not config.active:
            return CapCheck(allowed=True, enforced=False)

        now = self._clock()
        try:
            spent, unpriced = await self.repo.sum_cost_since(utc_day_start(now))
        except Exception as exc:
            # A failed statement aborts the transaction; roll back so the run row that
            # was already committed and the rest of the request can continue.
            await self.db.rollback()
            log.warning("spend_cap_lookup_failed", error_type=type(exc).__name__)
            return CapCheck(allowed=True, enforced=True, lookup_failed=True)

        _log_unpriced_once(now, unpriced)
        cap = config.cap
        if cap is None:  # unreachable while active; kept so the type is exact
            return CapCheck(allowed=True, enforced=False)
        if decide(spent, cap):
            return CapCheck(allowed=True, enforced=True, spent=spent, cap=cap)

        log.info("spend_cap_refused", spent=str(spent), cap=str(cap))
        return CapCheck(
            allowed=False,
            enforced=True,
            spent=spent,
            cap=cap,
            retry_after_seconds=seconds_until_next_utc_day(now),
        )
