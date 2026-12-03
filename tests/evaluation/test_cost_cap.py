"""Daily spend cap: pure rules, configuration faults, service behavior, and DB sums."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from src.evaluation import cost_cap
from src.evaluation.cost_cap import (
    CAP_REFUSAL_CODE,
    CapConfig,
    CostCapService,
    cap_configuration,
    decide,
    log_configuration_fault,
    seconds_until_next_utc_day,
    utc_day_start,
)
from src.evaluation.models import TripEvaluation
from src.evaluation.repository import EvaluationRepository

UTC = timezone.utc
NOON = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)


def _settings(**overrides) -> SimpleNamespace:
    base = {
        "DAILY_SPEND_CAP_ENABLED": True,
        "DAILY_SPEND_CAP": Decimal("10"),
        "LLM_PRICE_INPUT_PER_MILLION": Decimal("2"),
        "LLM_PRICE_OUTPUT_PER_MILLION": Decimal("4"),
    }
    return SimpleNamespace(**{**base, **overrides})


# ── Pure rules ──────────────────────────────────────────────────────────────


def test_decide_allows_below_the_cap() -> None:
    assert decide(Decimal("9.99"), Decimal("10")) is True


def test_decide_refuses_exactly_at_the_cap() -> None:
    assert decide(Decimal("10"), Decimal("10")) is False


def test_decide_refuses_above_the_cap() -> None:
    assert decide(Decimal("10.01"), Decimal("10")) is False


def test_utc_day_start_is_midnight_utc() -> None:
    assert utc_day_start(NOON) == datetime(2026, 11, 26, 0, 0)


def test_utc_day_start_converts_a_local_time_to_utc_first() -> None:
    # 03:00 on the 27th at UTC+6 is 21:00 on the 26th UTC: still the 26th.
    local = datetime(2026, 11, 27, 3, 0, tzinfo=timezone(timedelta(hours=6)))
    assert utc_day_start(local) == datetime(2026, 11, 26, 0, 0)


def test_utc_day_start_at_the_exact_boundary_starts_the_new_day() -> None:
    assert utc_day_start(datetime(2026, 11, 27, 0, 0, tzinfo=UTC)) == datetime(
        2026, 11, 27, 0, 0
    )


def test_seconds_until_next_utc_day() -> None:
    assert seconds_until_next_utc_day(datetime(2026, 11, 26, 23, 59, 30, tzinfo=UTC)) == 30
    assert seconds_until_next_utc_day(datetime(2026, 11, 27, 0, 0, tzinfo=UTC)) == 86400


def test_clock_must_be_timezone_aware() -> None:
    with pytest.raises(ValueError):
        utc_day_start(datetime(2026, 11, 26, 12, 0))


# ── Configuration: off, active, misconfigured ───────────────────────────────


def test_fully_configured_cap_is_active() -> None:
    config = cap_configuration(_settings())
    assert config.active is True
    assert config.misconfigured is False


def test_disabled_cap_is_off_and_not_a_fault() -> None:
    config = cap_configuration(_settings(DAILY_SPEND_CAP_ENABLED=False, DAILY_SPEND_CAP=None))
    assert config.active is False
    assert config.misconfigured is False


def test_enabled_without_prices_is_misconfigured_and_inactive() -> None:
    config = cap_configuration(
        _settings(LLM_PRICE_INPUT_PER_MILLION=None, LLM_PRICE_OUTPUT_PER_MILLION=None)
    )
    assert config.active is False
    assert config.misconfigured is True
    assert config.missing == (
        "LLM_PRICE_INPUT_PER_MILLION",
        "LLM_PRICE_OUTPUT_PER_MILLION",
    )


def test_enabled_without_a_cap_value_is_misconfigured() -> None:
    config = cap_configuration(_settings(DAILY_SPEND_CAP=None))
    assert config.active is False
    assert config.missing == ("DAILY_SPEND_CAP",)


def test_startup_logs_the_fault_when_enabled_but_incomplete() -> None:
    logger = MagicMock()
    log_configuration_fault(_settings(DAILY_SPEND_CAP=None), logger)

    logger.error.assert_called_once()
    assert logger.error.call_args.args[0] == "spend_cap_misconfigured"
    assert logger.error.call_args.kwargs["enforcement"] == "inactive"


def test_startup_is_silent_when_off_or_fully_configured() -> None:
    logger = MagicMock()
    log_configuration_fault(_settings(DAILY_SPEND_CAP_ENABLED=False), logger)
    log_configuration_fault(_settings(), logger)
    logger.error.assert_not_called()


# ── Service with a fake repository ──────────────────────────────────────────


def _service(*, spend=(Decimal("0"), 0), clock_now=NOON, lookup_error=None):
    db = MagicMock()
    db.rollback = AsyncMock()
    service = CostCapService(db, clock=lambda: clock_now)
    if lookup_error is not None:
        service.repo = MagicMock(sum_cost_since=AsyncMock(side_effect=lookup_error))
    else:
        service.repo = MagicMock(sum_cost_since=AsyncMock(return_value=spend))
    return service, db


@pytest.mark.asyncio
async def test_inactive_cap_never_touches_the_database() -> None:
    service, _db = _service()
    result = await service.check(cap_configuration(_settings(DAILY_SPEND_CAP_ENABLED=False)))

    assert result.allowed is True
    assert result.enforced is False
    service.repo.sum_cost_since.assert_not_awaited()


@pytest.mark.asyncio
async def test_under_the_cap_is_allowed_and_enforced() -> None:
    service, _db = _service(spend=(Decimal("4"), 0))
    result = await service.check(cap_configuration(_settings()))

    assert result.allowed is True
    assert result.enforced is True
    assert result.spent == Decimal("4")


@pytest.mark.asyncio
async def test_at_the_cap_is_refused_with_seconds_to_next_utc_day() -> None:
    service, _db = _service(spend=(Decimal("10"), 0), clock_now=datetime(2026, 11, 26, 23, 0, tzinfo=UTC))
    result = await service.check(cap_configuration(_settings()))

    assert result.allowed is False
    assert result.retry_after_seconds == 3600
    assert result.spent == Decimal("10")


@pytest.mark.asyncio
async def test_lookup_error_fails_open_and_rolls_back() -> None:
    service, db = _service(lookup_error=RuntimeError("db down"))
    result = await service.check(cap_configuration(_settings()))

    assert result.allowed is True
    assert result.lookup_failed is True
    db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_unpriced_count_is_logged_once_per_utc_day() -> None:
    cost_cap._reset_unpriced_log_for_tests()
    service, _db = _service(spend=(Decimal("1"), 3))
    with patch.object(cost_cap, "log") as log:
        await service.check(cap_configuration(_settings()))
        await service.check(cap_configuration(_settings()))

    unpriced_events = [
        c for c in log.info.call_args_list if c.args[0] == "spend_cap_unpriced_rows_excluded"
    ]
    assert len(unpriced_events) == 1
    assert unpriced_events[0].kwargs["count"] == 3
    cost_cap._reset_unpriced_log_for_tests()


# ── Database: the day window and mixed rows ─────────────────────────────────


@pytest.fixture
async def dest_id(db_session) -> uuid.UUID:
    from tests.trips.test_edit_replan import _seed_owned_trip

    _user, dest, _places, _trip = await _seed_owned_trip(db_session, n_places=1)
    return dest.id


async def _row(db_session, dest_id: uuid.UUID, *, created_at: datetime, cost: Decimal | None) -> None:
    repo = EvaluationRepository(db_session)
    row = await repo.create_generation(
        {
            "trip_id": None,
            "destination_id": dest_id,
            "raw_input": "cap test",
            "parsed_preferences": {},
            "llm_cost_estimate": cost,
        }
    )
    await db_session.execute(
        update(TripEvaluation).where(TripEvaluation.id == row.id).values(created_at=created_at)
    )
    await db_session.commit()


@pytest.mark.asyncio
async def test_sum_excludes_yesterday_and_includes_the_day_start(db_session, dest_id) -> None:
    today_start = datetime(2026, 11, 26, 0, 0)
    await _row(db_session, dest_id, created_at=datetime(2026, 11, 25, 23, 59), cost=Decimal("100"))
    await _row(db_session, dest_id, created_at=today_start, cost=Decimal("3"))

    total, unpriced = await EvaluationRepository(db_session).sum_cost_since(today_start)

    assert total == Decimal("3")
    assert unpriced == 0


@pytest.mark.asyncio
async def test_mixed_priced_and_unpriced_rows_are_counted_apart(db_session, dest_id) -> None:
    today_start = datetime(2026, 11, 26, 0, 0)
    await _row(db_session, dest_id, created_at=datetime(2026, 11, 26, 9, 0), cost=Decimal("2"))
    await _row(db_session, dest_id, created_at=datetime(2026, 11, 26, 10, 0), cost=Decimal("3"))
    await _row(db_session, dest_id, created_at=datetime(2026, 11, 26, 11, 0), cost=None)
    await _row(db_session, dest_id, created_at=datetime(2026, 11, 25, 11, 0), cost=None)

    total, unpriced = await EvaluationRepository(db_session).sum_cost_since(today_start)

    assert total == Decimal("5")
    assert unpriced == 1  # yesterday's unpriced row is outside the window


@pytest.mark.asyncio
async def test_no_rows_today_sums_to_zero_not_unknown(db_session) -> None:
    total, unpriced = await EvaluationRepository(db_session).sum_cost_since(
        datetime(2026, 11, 26, 0, 0)
    )
    assert total == Decimal("0")
    assert unpriced == 0


@pytest.mark.asyncio
async def test_service_refuses_exactly_at_the_cap_against_real_rows(db_session, dest_id) -> None:
    await _row(db_session, dest_id, created_at=datetime(2026, 11, 26, 8, 0), cost=Decimal("6"))
    await _row(db_session, dest_id, created_at=datetime(2026, 11, 26, 9, 0), cost=Decimal("4"))

    service = CostCapService(db_session, clock=lambda: NOON)
    result = await service.check(cap_configuration(_settings(DAILY_SPEND_CAP=Decimal("10"))))

    assert result.allowed is False
    assert result.spent == Decimal("10")
    assert CAP_REFUSAL_CODE == "generation_capacity_reached"


def test_cap_config_is_a_plain_value() -> None:
    config = CapConfig(enabled=True, cap=None, missing=("DAILY_SPEND_CAP",))
    assert config.active is False
    assert config.misconfigured is True
