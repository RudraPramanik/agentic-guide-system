"""Daily spend cap at the planner router: refusal only on a fresh generation.

Cache hits and idempotent replays are never refused. Selected by ``-k spend_cap``.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from src.config import get_settings
from src.core.middleware.rate_limit import (
    InMemoryRateLimiter,
    _reset_rate_limiter_for_tests,
)
from src.evaluation.cost_cap import CAP_REFUSAL_CODE
from src.evaluation.repository import EvaluationRepository
from src.planner.runs.models import PlannerRun, RunStatus
from tests.planner.test_generate_idempotent import (
    _enable,
    _frames,
    _payload,
    _ready,
    _saved_state,
)

CAP_ON = {
    "DAILY_SPEND_CAP_ENABLED": True,
    "DAILY_SPEND_CAP": Decimal("1.00"),
    "LLM_PRICE_INPUT_PER_MILLION": Decimal("1"),
    "LLM_PRICE_OUTPUT_PER_MILLION": Decimal("1"),
}


@pytest.fixture(autouse=True)
def _fresh_rate_limiter():
    _reset_rate_limiter_for_tests(InMemoryRateLimiter())
    yield
    _reset_rate_limiter_for_tests(None)


def _cap(monkeypatch, **overrides) -> None:
    settings = get_settings()
    for name, value in {**CAP_ON, **overrides}.items():
        monkeypatch.setattr(settings, name, value)


async def _spend(db_session, destination_id: uuid.UUID, cost: Decimal) -> None:
    """A priced evaluation row created now, so it counts toward today's spend."""
    await EvaluationRepository(db_session).create_generation(
        {
            "trip_id": None,
            "destination_id": destination_id,
            "raw_input": "spend",
            "parsed_preferences": {},
            "llm_cost_estimate": cost,
        }
    )


def _fake_generate(state: dict):
    async def _generate(**kwargs):
        kwargs["on_event"]("itinerary_done", {"days": []})
        return state

    return _generate


@pytest.mark.asyncio
async def test_spend_cap_refuses_a_fresh_generation_at_the_cap(client, db_session, monkeypatch) -> None:
    _cap(monkeypatch)
    dest, _place = await _ready(db_session)
    await _spend(db_session, dest.id, Decimal("1.00"))

    with patch(
        "src.planner.router.PlannerService.generate",
        new_callable=AsyncMock,
    ) as mock_generate:
        response = await client.post(
            "/api/v1/planner/generate",
            json=_payload(dest, "tea gardens"),
        )

    assert response.status_code == 200
    frames = _frames(response.text)
    assert len(frames) == 1
    event, data = frames[0]
    assert event == "error"
    assert data["code"] == CAP_REFUSAL_CODE
    assert 1 <= data["retry_after_seconds"] <= 86400
    assert "run_id" not in data
    mock_generate.assert_not_called()


@pytest.mark.asyncio
async def test_spend_cap_refusal_finishes_the_tracked_run_as_failed(
    client, db_session, monkeypatch
) -> None:
    _enable(monkeypatch)
    _cap(monkeypatch)
    dest, _place = await _ready(db_session)
    await _spend(db_session, dest.id, Decimal("1.00"))

    with patch(
        "src.planner.router.PlannerService.generate",
        new_callable=AsyncMock,
    ) as mock_generate:
        response = await client.post(
            "/api/v1/planner/generate",
            json=_payload(dest, "tea gardens"),
            headers={"Idempotency-Key": "capped-key"},
        )

    frames = _frames(response.text)
    assert len(frames) == 1
    event, data = frames[0]
    assert event == "error"
    assert data["code"] == CAP_REFUSAL_CODE
    assert "run_id" in data
    mock_generate.assert_not_called()

    runs = (await db_session.execute(select(PlannerRun))).scalars().all()
    assert len(runs) == 1
    assert runs[0].status == RunStatus.FAILED
    assert runs[0].failure_code == CAP_REFUSAL_CODE
    assert runs[0].trip_id is None


@pytest.mark.asyncio
async def test_spend_cap_allows_a_fresh_generation_below_the_cap(
    client, db_session, monkeypatch
) -> None:
    _cap(monkeypatch)
    dest, place = await _ready(db_session)
    await _spend(db_session, dest.id, Decimal("0.99"))
    state = _saved_state(dest, place)

    with patch(
        "src.planner.router.PlannerService.generate",
        new=AsyncMock(side_effect=_fake_generate(state)),
    ) as mock_generate:
        response = await client.post(
            "/api/v1/planner/generate",
            json=_payload(dest, "tea gardens"),
        )

    assert mock_generate.await_count == 1
    events = [event for event, _ in _frames(response.text)]
    assert "itinerary_done" in events
    assert CAP_REFUSAL_CODE not in response.text


@pytest.mark.asyncio
async def test_spend_cap_does_not_refuse_a_cache_hit_at_the_cap(
    client, db_session, monkeypatch
) -> None:
    _cap(monkeypatch)
    dest, place = await _ready(db_session)
    await _spend(db_session, dest.id, Decimal("1.00"))
    state = _saved_state(dest, place)

    with (
        patch(
            "src.planner.router.maybe_get_cached_state",
            new=AsyncMock(return_value=state),
        ),
        patch(
            "src.planner.router.PlannerService.generate",
            new_callable=AsyncMock,
        ) as mock_generate,
    ):
        response = await client.post(
            "/api/v1/planner/generate",
            json=_payload(dest, "cached trip"),
        )

    assert response.status_code == 200
    assert CAP_REFUSAL_CODE not in response.text
    assert "itinerary_done" in [event for event, _ in _frames(response.text)]
    mock_generate.assert_not_called()


@pytest.mark.asyncio
async def test_spend_cap_does_not_refuse_an_idempotent_replay_at_the_cap(
    client, db_session, monkeypatch
) -> None:
    _enable(monkeypatch)
    _cap(monkeypatch)
    dest, place = await _ready(db_session)
    state = _saved_state(dest, place)

    with patch(
        "src.planner.router.PlannerService.generate",
        new=AsyncMock(side_effect=_fake_generate(state)),
    ) as mock_generate:
        first = await client.post(
            "/api/v1/planner/generate",
            json=_payload(dest, "tea gardens"),
            headers={"Idempotency-Key": "replay-key"},
        )
        assert mock_generate.await_count == 1

        # Spend the whole cap after the first run finished, then replay the same key.
        await _spend(db_session, dest.id, Decimal("5.00"))
        second = await client.post(
            "/api/v1/planner/generate",
            json=_payload(dest, "tea gardens"),
            headers={"Idempotency-Key": "replay-key"},
        )

    assert mock_generate.await_count == 1
    assert CAP_REFUSAL_CODE not in second.text
    first_trip = [d for e, d in _frames(first.text) if e == "itinerary_done"][0]["trip_id"]
    second_trip = [d for e, d in _frames(second.text) if e == "itinerary_done"][0]["trip_id"]
    assert first_trip == second_trip


@pytest.mark.parametrize(
    "overrides",
    [
        {"DAILY_SPEND_CAP_ENABLED": False},
        {"LLM_PRICE_INPUT_PER_MILLION": None},
        {"DAILY_SPEND_CAP": None},
    ],
    ids=["flag_off", "missing_input_price", "missing_cap"],
)
@pytest.mark.asyncio
async def test_spend_cap_inactive_configuration_never_refuses(
    client, db_session, monkeypatch, overrides
) -> None:
    _cap(monkeypatch, **overrides)
    dest, place = await _ready(db_session)
    await _spend(db_session, dest.id, Decimal("50.00"))
    state = _saved_state(dest, place)

    with patch(
        "src.planner.router.PlannerService.generate",
        new=AsyncMock(side_effect=_fake_generate(state)),
    ) as mock_generate:
        response = await client.post(
            "/api/v1/planner/generate",
            json=_payload(dest, "tea gardens"),
        )

    assert mock_generate.await_count == 1
    assert CAP_REFUSAL_CODE not in response.text
