"""P6.4 planner cache key / get / set / replay."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from src.core.cache.backends import InMemoryCacheBackend, _reset_cache_backend_for_tests
from src.planner.cache import (
    ITINERARY_AFFECTING_FLAGS,
    _replay_cached,
    build_flag_fingerprint,
    build_planner_cache_key,
    maybe_get_cached_state,
    maybe_set_cached_state,
    normalize_raw_input,
)
from src.planner.schemas import PlanRequest

# Task 1.2: pre-fingerprint all-off key for a fixed PlanRequest fixture.
_SNAPSHOT_DEST = UUID("458854b1-4d2a-4d02-8901-e26ed59c0c8b")
_SNAPSHOT_RAW = "3 days tea gardens"
_LEGACY_ALLOFF_KEY = (
    "wandr:planner:v1:1e043e8577f0806ccd8bc6e6b08259155dd256266bf4aa6ed5eaec42df243735"
)


@pytest.fixture(autouse=True)
def _mem_cache():
    backend = InMemoryCacheBackend()
    _reset_cache_backend_for_tests(backend)
    yield backend
    _reset_cache_backend_for_tests(None)


def test_normalize_and_key_whitespace_rounding() -> None:
    dest = uuid4()
    a = PlanRequest(destination_id=dest, raw_input="  hello   world  ")
    b = PlanRequest(destination_id=dest, raw_input="hello world")
    assert normalize_raw_input(a.raw_input) == "hello world"
    assert build_planner_cache_key(a, 27.0414, 88.2631) == build_planner_cache_key(
        b, 27.0412, 88.2634
    )


def test_key_differs_on_days() -> None:
    dest = uuid4()
    a = PlanRequest(destination_id=dest, raw_input="trip", days=None)
    b = PlanRequest(destination_id=dest, raw_input="trip", days=3)
    assert build_planner_cache_key(a, 1.0, 2.0) != build_planner_cache_key(b, 1.0, 2.0)


def test_flag_off_key_has_no_reasoning_suffix() -> None:
    dest = uuid4()
    body = PlanRequest(destination_id=dest, raw_input="trip")
    assert build_planner_cache_key(body, 1.0, 2.0) == build_planner_cache_key(
        body, 1.0, 2.0, reasoning_suffix=""
    )


def test_reasoning_suffix_differs_from_flag_off() -> None:
    dest = uuid4()
    body = PlanRequest(destination_id=dest, raw_input="trip")
    off = build_planner_cache_key(body, 1.0, 2.0)
    on = build_planner_cache_key(body, 1.0, 2.0, reasoning_suffix="reasoning-v1")
    assert off != on


def test_all_off_fingerprint_matches_legacy_snapshot() -> None:
    body = PlanRequest(destination_id=_SNAPSHOT_DEST, raw_input=_SNAPSHOT_RAW)
    assert build_planner_cache_key(body, 27.041, 88.263) == _LEGACY_ALLOFF_KEY
    assert (
        build_planner_cache_key(body, 27.041, 88.263, flag_fingerprint="")
        == _LEGACY_ALLOFF_KEY
    )


def test_fingerprint_empty_when_all_affecting_false() -> None:
    assert build_flag_fingerprint({name: False for name in ITINERARY_AFFECTING_FLAGS}) == ""


def test_each_affecting_flag_changes_key() -> None:
    body = PlanRequest(destination_id=_SNAPSHOT_DEST, raw_input=_SNAPSHOT_RAW)
    off = build_planner_cache_key(body, 27.041, 88.263)
    singles: list[str] = []
    for name in ITINERARY_AFFECTING_FLAGS:
        flags = {n: False for n in ITINERARY_AFFECTING_FLAGS}
        flags[name] = True
        fp = build_flag_fingerprint(flags)
        key = build_planner_cache_key(body, 27.041, 88.263, flag_fingerprint=fp)
        assert key != off
        assert key not in singles
        singles.append(key)
    combined = build_flag_fingerprint({n: True for n in ITINERARY_AFFECTING_FLAGS})
    combo_key = build_planner_cache_key(body, 27.041, 88.263, flag_fingerprint=combined)
    assert combo_key != off
    assert combo_key not in singles


def test_location_and_reasoning_unchanged_when_fingerprint_empty() -> None:
    body = PlanRequest(destination_id=_SNAPSHOT_DEST, raw_input=_SNAPSHOT_RAW)
    loc = build_planner_cache_key(body, 27.041, 88.263, location_suffix="loc-v1")
    reason = build_planner_cache_key(
        body, 27.041, 88.263, reasoning_suffix="reasoning-v1"
    )
    assert loc == build_planner_cache_key(
        body, 27.041, 88.263, location_suffix="loc-v1", flag_fingerprint=""
    )
    assert reason == build_planner_cache_key(
        body, 27.041, 88.263, reasoning_suffix="reasoning-v1", flag_fingerprint=""
    )


@pytest.mark.asyncio
async def test_travel_engine_on_entry_misses_flag_off_get() -> None:
    body = PlanRequest(destination_id=uuid4(), raw_input="3 day trek")
    state = {
        "destination_id": str(body.destination_id),
        "schedule": [{"day": 1, "stops": [{"place_id": str(uuid4()), "order": 0}]}],
        "itinerary": {"title": "On"},
        "plan_complete": True,
        "abort_triggered": False,
    }
    on_fp = build_flag_fingerprint({"TRAVEL_ENGINE_V2_ENABLED": True})
    await maybe_set_cached_state(
        body, 27.0, 88.0, state, flag_fingerprint=on_fp
    )
    assert await maybe_get_cached_state(body, 27.0, 88.0, flag_fingerprint=on_fp) is not None
    assert await maybe_get_cached_state(body, 27.0, 88.0) is None
    assert await maybe_get_cached_state(body, 27.0, 88.0, flag_fingerprint="") is None


@pytest.mark.asyncio
async def test_maybe_get_set_roundtrip() -> None:
    dest = uuid4()
    body = PlanRequest(destination_id=dest, raw_input="3 day trek")
    state = {
        "destination_id": str(dest),
        "schedule": [{"day": 1, "stops": [{"place_id": str(uuid4()), "order": 0}]}],
        "itinerary": {"title": "Trek"},
        "interests": ["nature"],
        "budget": "mid",
        "plan_complete": True,
        "abort_triggered": False,
        "days": 3,
    }
    assert await maybe_get_cached_state(body, 27.0, 88.0) is None
    await maybe_set_cached_state(body, 27.0, 88.0, state)
    hit = await maybe_get_cached_state(body, 27.0, 88.0)
    assert hit is not None
    assert hit["plan_complete"] is True
    assert hit["itinerary"]["title"] == "Trek"


@pytest.mark.asyncio
async def test_set_skips_incomplete_state() -> None:
    dest = uuid4()
    body = PlanRequest(destination_id=dest, raw_input="x")
    await maybe_set_cached_state(
        body,
        1.0,
        2.0,
        {"plan_complete": False, "abort_triggered": False, "schedule": []},
    )
    assert await maybe_get_cached_state(body, 1.0, 2.0) is None


@pytest.mark.asyncio
async def test_replay_cached_emits_no_tool_events() -> None:
    events: list[tuple[str, dict]] = []

    def on_event(event: str, data: dict) -> None:
        events.append((event, data))

    state = {
        "destination_id": str(uuid4()),
        "schedule": [{"day": 1, "stops": []}],
        "itinerary": {"title": "Cached"},
        "interests": ["food"],
        "budget": "low",
        "days": 1,
        "plan_complete": True,
        "abort_triggered": False,
    }
    final = await _replay_cached(state, on_event)
    names = [e for e, _ in events]
    assert "tool_started" not in names
    assert "tool_done" not in names
    assert "preferences_done" in names
    assert "itinerary_done" in names
    assert final["plan_complete"] is True
    assert final["itinerary"]["title"] == "Cached"


@pytest.mark.asyncio
async def test_get_tolerates_backend_raise(monkeypatch) -> None:
    class Boom:
        async def get(self, key: str):
            raise RuntimeError("boom")

        async def set(self, key: str, value: str, ttl_seconds: int) -> None:
            raise RuntimeError("boom")

    _reset_cache_backend_for_tests(Boom())  # type: ignore[arg-type]
    body = PlanRequest(destination_id=uuid4(), raw_input="x")
    assert await maybe_get_cached_state(body, 1.0, 2.0) is None
    await maybe_set_cached_state(
        body,
        1.0,
        2.0,
        {
            "destination_id": str(body.destination_id),
            "schedule": [{"day": 1, "stops": [{"x": 1}]}],
            "plan_complete": True,
            "abort_triggered": False,
        },
    )
