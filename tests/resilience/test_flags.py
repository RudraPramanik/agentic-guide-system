"""Per-flag on-then-off drills and the planner cache known-gap test.

What these prove, and what they do not
--------------------------------------
Each V2 flag is switched on and then off again in one process, with the planner cache
replaced by a fresh backend for every leg. That isolates the flag logic: after a flag-on
generation, a flag-off generation gives the same plan as the flag-off baseline, the
settings object reports the flag the leg asked for, and the compiled graph singleton is
neither rebuilt nor holding flag state.

This is flag logic only. It does NOT prove the production cache is safe across a flag
change. The cache key does not include these flags, so without isolation a flag-on entry
is served to a flag-off request. ``test_known_gap_*`` records that, and is the test the
later cache change replaces. The cache key is deliberately not changed here.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from src.config import get_settings
from src.core.cache import (
    InMemoryCacheBackend,
    _reset_cache_backend_for_tests,
    get_cache_backend,
)
from src.planner.cache import build_planner_cache_key
from src.planner.graph import builder
from src.planner.runs.models import RunStatus
from src.planner.schemas import PlanRequest
from tests.resilience.harness import (
    GenerateResult,
    evaluations,
    healthy_llm,
    run_generate,
    runs,
    seed_destination,
)

pytestmark = pytest.mark.resilience

V2_FLAGS: tuple[str, ...] = (
    "TRAVEL_ENGINE_V2_ENABLED",
    "VALIDATOR_V2_ENFORCE",
    "READINESS_V2_ENABLED",
    "CANONICAL_TRIP_V2_ENABLED",
)

IsolatedCache = Callable[[], InMemoryCacheBackend]

# The tag the validator treats as an anchor for the scripted interest. Without it the
# plan ends flagged as aborted, which the planner never caches.
ANCHOR_TAGS = ("photography",)


async def _seed(db_session):
    return await seed_destination(db_session, enriched_tags=ANCHOR_TAGS)


@pytest.fixture
def isolated_cache() -> Iterator[IsolatedCache]:
    """Install a brand-new in-memory planner cache each time it is called.

    Teardown clears the process backend so the next test rebuilds its own.
    """

    def fresh() -> InMemoryCacheBackend:
        backend = InMemoryCacheBackend()
        _reset_cache_backend_for_tests(backend)
        return backend

    yield fresh
    _reset_cache_backend_for_tests(None)


def _fingerprint(result: GenerateResult) -> list[tuple[Any, list[Any]]]:
    """Stable plan content: day number and the ordered stops of each day.

    Excludes trip ids, run ids, timestamps and timings, which differ between runs by design.
    """
    assert result.terminal is not None and result.terminal[0] == "itinerary_done", result.terminal
    itinerary = result.terminal[1].get("itinerary") or {}
    days = itinerary.get("days") or []
    assert days, "the plan must have days, or the comparison proves nothing"
    plan: list[tuple[Any, list[Any]]] = []
    for day in days:
        stops = day.get("stops") or []
        assert stops, f"day {day.get('day')} has no stops"
        plan.append((day.get("day"), [stop.get("place_id") or stop.get("name") for stop in stops]))
    return plan


def _served_from_cache(result: GenerateResult) -> bool:
    assert result.terminal is not None
    return bool(result.terminal[1].get("from_cache"))


# -- isolation mechanism --------------------------------------------------------------


@pytest.mark.asyncio
async def test_a_fresh_backend_starts_empty_and_is_the_one_the_planner_writes_to(
    client, db_session, drill, isolated_cache
) -> None:
    """Verify the isolation mechanism itself before any flag test relies on it."""
    dest = await _seed(db_session)
    drill()

    first = isolated_cache()
    assert get_cache_backend() is first

    with healthy_llm():
        result = await run_generate(client, dest, key="iso-1")
    assert result.terminal is not None and result.terminal[0] == "itinerary_done"
    assert not _served_from_cache(result)
    assert len(first._store) == 1, "the generation must write its entry to the installed backend"

    second = isolated_cache()
    assert get_cache_backend() is second
    assert second is not first
    assert len(second._store) == 0, "a fresh backend must not see the earlier entry"


# -- per-flag on-then-off ---------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize("flag", V2_FLAGS)
async def test_flag_on_then_off_returns_the_flag_off_baseline_plan(
    client, db_session, drill, isolated_cache, flag
) -> None:
    dest = await _seed(db_session)
    legs = (("baseline", False), ("on", True), ("off-again", False))
    plans: dict[str, list[tuple[Any, list[Any]]]] = {}
    compiled_after_first_leg = None

    with healthy_llm():
        for name, value in legs:
            isolated_cache()
            settings = drill(**{flag: value})
            assert getattr(settings, flag) is value
            assert getattr(get_settings(), flag) is value, "cached settings must report this leg"

            result = await run_generate(client, dest, key=f"{flag}-{name}")

            assert result.status_code == 200
            assert not _served_from_cache(result), f"{name}: cache must be isolated"
            plans[name] = _fingerprint(result)

            if compiled_after_first_leg is None:
                compiled_after_first_leg = builder._compiled
                assert compiled_after_first_leg is not None
            else:
                assert builder._compiled is compiled_after_first_leg, (
                    "the compiled graph must be reused, not rebuilt or flag-specific"
                )

    assert plans["off-again"] == plans["baseline"], (
        f"{flag}: flag-off after a flag-on run must equal the flag-off baseline"
    )

    # The recorded run context is the evidence each leg ran under the flag it asked for.
    rows = sorted(await evaluations(db_session), key=lambda row: row.created_at)
    assert len(rows) == len(legs)
    for row, (name, value) in zip(rows, legs, strict=True):
        in_effect = (row.run_context or {}).get("flags_in_effect") or {}
        assert in_effect.get(flag) is value, f"{name}: recorded flag state"
        others = {k: v for k, v in in_effect.items() if k in V2_FLAGS and k != flag}
        assert not any(others.values()), f"{name}: only {flag} may differ from the baseline"

    statuses = {run.status for run in await runs(db_session)}
    assert statuses <= {RunStatus.COMPLETED, RunStatus.DEGRADED}


# -- planner cache known gap ----------------------------------------------------------


def test_the_cache_key_does_not_include_the_v2_flags(monkeypatch) -> None:
    """The key is built from the request and coordinates only, so flags cannot change it."""
    body = PlanRequest(destination_id=uuid.uuid4(), raw_input="2 days nature and food")
    settings = get_settings()

    keys = set()
    for value in (False, True):
        for flag in V2_FLAGS:
            monkeypatch.setattr(settings, flag, value)
        keys.add(build_planner_cache_key(body, 27.041, 88.263))
    assert len(keys) == 1, "the key must be identical with every V2 flag on and off"


@pytest.mark.asyncio
async def test_known_gap_a_flag_on_cache_entry_is_served_to_a_flag_off_request(
    client, db_session, drill, isolated_cache
) -> None:
    """KNOWN GAP (owner decision: record now, fix in the later cache spec).

    A generation run with a flag on writes a cache entry. The same request with the flag
    off hits that entry, because the key ignores the flag. The flag-off caller receives a
    flag-on result. The cache change that adds flag state to the key must replace this
    test with one asserting the opposite (a flag-off request misses).
    """
    dest = await _seed(db_session)
    isolated_cache()  # one backend shared by both requests: this is the production shape

    with healthy_llm():
        drill(TRAVEL_ENGINE_V2_ENABLED=True)
        flag_on = await run_generate(client, dest, key="gap-on")
        assert flag_on.terminal is not None and flag_on.terminal[0] == "itinerary_done"
        assert not _served_from_cache(flag_on)

        drill(TRAVEL_ENGINE_V2_ENABLED=False)
        flag_off = await run_generate(client, dest, key="gap-off")

    assert flag_off.terminal is not None and flag_off.terminal[0] == "itinerary_done"
    assert _served_from_cache(flag_off), (
        "gap closed: the flag-off request no longer reuses the flag-on entry. "
        "Replace this known-gap test with the post-fix expectation."
    )
