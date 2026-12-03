"""Shared drill harness: seed, baseline settings, run one generation, read the evidence.

The drills run the real router, the real ``PlannerService`` and graph, the real tools,
and the real client for the dependency under test. Dependencies that are not under
test are either not on the path (haversine routing, Qdrant unavailable) or replaced by
the same scripted gateway double ``tests/planner/test_tool_loop.py`` uses.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from typing import Any
from unittest.mock import patch

from geoalchemy2.shape import from_shape
from shapely.geometry import Point
from sqlalchemy import func, select

from src.destinations.models import Destination
from src.evaluation.models import TripEvaluation
from src.evaluation.run_context import FLAG_NAMES
from src.places.models import Place
from src.planner.runs.models import PlannerRun
from src.trips.models import Trip
from tests.planner.test_generate_idempotent import _frames
from tests.planner.test_tool_loop import (
    _noop_narrative,
    _noop_prefs,
    _scripted_chat_with_tools,
)

# One generation must end inside this many seconds. Passed to the planner as its ceiling,
# so a drill that cannot finish ends as a terminal timeout instead of hanging.
GENERATION_CEILING_SECONDS = 30
# Extra wall-clock allowance on top of the ceiling for teardown inside the request.
CEILING_SLACK_SECONDS = 10

FULL_PLAN_SCRIPT = (
    "check_readiness",
    "search_places",
    "rank_places",
    "build_route",
    "build_schedule",
    "validate_itinerary",
    "finish_plan",
)

_CATEGORIES = ("attraction", "food", "viewpoint", "nature", "attraction", "food")


def baseline_settings(**overrides: Any) -> dict[str, Any]:
    """Settings every drill starts from, so a developer ``.env`` cannot change the result.

    Every V2 flag is off, run tracking is on, routing is in-process, and the ceiling is
    the drill ceiling. Overrides win.
    """
    values: dict[str, Any] = {name: False for name in FLAG_NAMES}
    values.update(
        {
            "RUN_TRACKING_ENABLED": True,
            "ROUTING_BACKEND": "haversine",
            "PLANNER_GENERATION_TIMEOUT_SECONDS": GENERATION_CEILING_SECONDS,
            "REDIS_URL": "",
            # A developer .env may list a live fallback with its own base. The outage
            # drill closes only LLM_API_BASE; leaving the chain on would let that
            # fallback answer and hide preferences_defaults / agent_default_tool.
            "LLM_FALLBACK_MODELS": [],
        }
    )
    values.update(overrides)
    return values


async def seed_destination(
    db_session,
    *,
    places: int = 12,
    enriched_tags: tuple[str, ...] = (),
) -> Destination:
    """A committed destination with places, visible to the planner's own sessions.

    ``enriched_tags`` is put on every place. With none, the validator finds no anchor stop
    and the plan ends flagged as aborted, which is never cached. A drill that needs a
    cacheable plan passes a catalog tag the validator treats as an anchor.
    """
    dest = Destination(
        name="Drill City",
        country="IN",
        display_name="Drill City",
        osm_place_id=f"relation/drill-{uuid.uuid4().hex[:8]}",
        lat=27.041,
        lng=88.263,
        place_count=50,
    )
    db_session.add(dest)
    await db_session.flush()
    for i in range(places):
        db_session.add(
            Place(
                osm_id=f"node/drill-{uuid.uuid4().hex[:8]}",
                name=f"Drill Stop {i}",
                category=_CATEGORIES[i % len(_CATEGORIES)],
                tags={},
                enriched_tags=list(enriched_tags),
                location=from_shape(Point(88.263 + i * 0.004, 27.041 + i * 0.002), srid=4326),
                destination_id=dest.id,
            )
        )
    await db_session.flush()
    await db_session.commit()
    return dest


@contextmanager
def healthy_llm(script: tuple[str, ...] = FULL_PLAN_SCRIPT) -> Iterator[None]:
    """Deterministic LLM for drills where the LLM is not the dependency under test."""
    from src.planner.graph import builder

    with ExitStack() as stack:
        stack.enter_context(patch.object(builder, "parse_preferences", _noop_prefs))
        stack.enter_context(patch.object(builder, "write_narrative", _noop_narrative))
        stack.enter_context(
            patch(
                "src.planner.graph.nodes.agent.chat_with_tools",
                _scripted_chat_with_tools(list(script)),
            )
        )
        builder._compiled = None
        try:
            yield
        finally:
            builder._compiled = None


@dataclass
class GenerateResult:
    status_code: int
    frames: list[tuple[str, dict]]
    elapsed_seconds: float

    @property
    def terminal(self) -> tuple[str, dict] | None:
        for event, data in reversed(self.frames):
            if event in ("itinerary_done", "error", "clarification_needed"):
                return event, data
        return None


async def run_generate(
    client,
    destination: Destination,
    *,
    key: str,
    raw_input: str = "2 days nature and food",
    extra: dict[str, Any] | None = None,
) -> GenerateResult:
    """POST one generation through the real router and time it."""
    body = {"destination_id": str(destination.id), "raw_input": raw_input, **(extra or {})}
    started = time.monotonic()
    response = await client.post(
        "/api/v1/planner/generate",
        json=body,
        headers={"Idempotency-Key": key},
    )
    elapsed = time.monotonic() - started
    return GenerateResult(
        status_code=response.status_code,
        frames=_frames(response.text) if response.status_code == 200 else [],
        elapsed_seconds=elapsed,
    )


async def evaluations(db_session) -> list[TripEvaluation]:
    return list((await db_session.execute(select(TripEvaluation))).scalars().all())


async def runs(db_session) -> list[PlannerRun]:
    return list((await db_session.execute(select(PlannerRun))).scalars().all())


async def trip_count(db_session) -> int:
    return int((await db_session.execute(select(func.count()).select_from(Trip))).scalar_one())


def soft_fallbacks(evaluation: TripEvaluation) -> list[str]:
    context = evaluation.run_context or {}
    return list(context.get("soft_fallbacks") or [])


async def settle(seconds: float = 0.2) -> None:
    """Let cancelled tasks finish their cleanup before reading state."""
    await asyncio.sleep(seconds)
