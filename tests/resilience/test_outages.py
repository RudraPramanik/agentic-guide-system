"""Outage drills: Qdrant, OSRM, Nominatim, LLM, through the real client code.

Each drill points one dependency at a closed local port for this process only, runs the
real router and planner, and asserts: no 500, the named fallback is observed, the run
reaches a terminal status, an evaluation row exists, and the total time stays inside the
generation ceiling. Retry values are lowered through settings so the suite stays fast.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from structlog.testing import capture_logs

from src.planner.runs.models import TERMINAL_RUN_STATUSES, RunStatus
from tests.resilience.harness import (
    CEILING_SLACK_SECONDS,
    GENERATION_CEILING_SECONDS,
    evaluations,
    healthy_llm,
    run_generate,
    runs,
    seed_destination,
    soft_fallbacks,
    trip_count,
)

pytestmark = pytest.mark.resilience

TOTAL_SECONDS_LIMIT = GENERATION_CEILING_SECONDS + CEILING_SLACK_SECONDS


def _events(logs: list[dict]) -> set[str]:
    return {entry["event"] for entry in logs}


async def _terminal_with_evidence(result, db_session):
    """The assertions every outage drill shares. Returns (run, evaluation)."""
    assert result.status_code == 200, "an outage must not turn the response into an error"
    assert result.terminal is not None, "the stream must end in a terminal frame"
    assert result.elapsed_seconds < TOTAL_SECONDS_LIMIT

    run_rows = await runs(db_session)
    assert len(run_rows) == 1
    assert run_rows[0].status in TERMINAL_RUN_STATUSES

    eval_rows = await evaluations(db_session)
    assert len(eval_rows) == 1, "exactly one evaluation row per generation"
    return run_rows[0], eval_rows[0]


@pytest.mark.asyncio
async def test_qdrant_outage_falls_back_to_the_geo_search(
    client, db_session, drill, qdrant_state, closed_url
) -> None:
    dest = await seed_destination(db_session)
    drill(QDRANT_URL=closed_url)
    qdrant_state(True)  # the app believes Qdrant is up, so search calls the real client

    with (
        capture_logs() as logs,
        healthy_llm(),
        # Embedding is not the dependency under test; the Qdrant call that follows is.
        patch("src.search.places_index.embed_text", new=AsyncMock(return_value=[0.1] * 8)),
    ):
        result = await run_generate(client, dest, key="drill-qdrant")

    run, evaluation = await _terminal_with_evidence(result, db_session)

    assert "qdrant.search_failed" in _events(logs)
    assert result.terminal[0] == "itinerary_done", result.terminal
    assert evaluation.used_geo_fallback is True
    assert "geo_fallback" in soft_fallbacks(evaluation)
    assert run.status == RunStatus.DEGRADED
    assert await trip_count(db_session) == 1


@pytest.mark.asyncio
async def test_osrm_outage_uses_the_routing_fallback(client, db_session, drill, closed_url) -> None:
    # Few places: one leg per ordered pair is attempted, and a refused localhost connection
    # is slow on some OSes (about 0.6 s per leg on Windows). The drill proves the fallback,
    # not the scale.
    dest = await seed_destination(db_session, places=4)
    drill(
        ROUTING_BACKEND="osrm",
        OSRM_MATRIX_MAX_CONCURRENCY=64,
        OSRM_BASE_URL=closed_url,
        OSRM_REQUEST_MAX_ATTEMPTS=1,
        OSRM_RETRY_WAIT_SECONDS=0.0,
    )

    with capture_logs() as logs, healthy_llm():
        result = await run_generate(client, dest, key="drill-osrm")

    run, evaluation = await _terminal_with_evidence(result, db_session)

    events = _events(logs)
    assert "osrm.call_failed" in events
    assert "osrm.fallback" in events
    assert result.terminal[0] == "itinerary_done", result.terminal
    assert evaluation.used_osrm_fallback is True
    assert "osrm_fallback" in soft_fallbacks(evaluation)
    assert (evaluation.run_context or {}).get("routing_mode") == "osrm"
    assert run.status == RunStatus.DEGRADED


@pytest.mark.asyncio
async def test_llm_outage_ends_terminal_with_named_soft_fallbacks(
    client, db_session, drill, closed_url
) -> None:
    dest = await seed_destination(db_session)
    drill(
        LLM_API_KEY="drill-key",  # present, so the call is really attempted and refused
        LLM_API_BASE=closed_url,
        LLM_MAX_RETRIES=1,
    )

    result = await run_generate(client, dest, key="drill-llm")

    _run, evaluation = await _terminal_with_evidence(result, db_session)

    assert result.terminal[0] in ("itinerary_done", "error")
    fallbacks = set(soft_fallbacks(evaluation))
    assert "preferences_defaults" in fallbacks
    assert "agent_default_tool" in fallbacks
    # No call reached a provider, so no cost is claimed (unknown is NULL, never 0).
    assert evaluation.llm_cost_estimate is None


@pytest.mark.asyncio
async def test_nominatim_outage_serves_known_destinations_and_fails_unknown_ones_cleanly(
    client, db_session, drill, closed_url
) -> None:
    dest = await seed_destination(db_session)
    drill(
        NOMINATIM_BASE_URL=closed_url,
        NOMINATIM_REQUEST_MAX_ATTEMPTS=1,
        NOMINATIM_RETRY_MIN_WAIT_SECONDS=0.0,
        NOMINATIM_RETRY_MAX_WAIT_SECONDS=0.0,
        LOCATION_V2_ENABLED=True,
    )

    with capture_logs() as logs:
        known = await client.get("/api/v1/destinations/search", params={"q": "Drill City"})
        unknown = await client.get("/api/v1/destinations/search", params={"q": "Nowhere Atlantis"})

    # A destination already in the catalog is served from the database. No Nominatim call.
    assert known.status_code == 200
    assert [d["id"] for d in known.json()["data"]] == [str(dest.id)]

    # An unknown one needs Nominatim. The outage ends as a typed 404, never a 500.
    assert unknown.status_code == 404
    assert "nominatim_geocode_failed" in _events(logs)

NOMINATIM_FAST = {
    "NOMINATIM_REQUEST_MAX_ATTEMPTS": 1,
    "NOMINATIM_RETRY_MIN_WAIT_SECONDS": 0.0,
    "NOMINATIM_RETRY_MAX_WAIT_SECONDS": 0.0,
    "LOCATION_V2_ENABLED": True,
}


@pytest.mark.asyncio
async def test_nominatim_outage_does_not_block_a_generation_for_a_known_destination(
    client, db_session, drill, closed_url
) -> None:
    dest = await seed_destination(db_session)
    drill(NOMINATIM_BASE_URL=closed_url, **NOMINATIM_FAST)

    # No posted anchor: the destination's own city anchor is used, so Nominatim is not called.
    with capture_logs() as logs, healthy_llm():
        result = await run_generate(client, dest, key="drill-nominatim-known")

    run, _evaluation = await _terminal_with_evidence(result, db_session)

    assert result.terminal[0] == "itinerary_done", result.terminal
    assert run.status in (RunStatus.COMPLETED, RunStatus.DEGRADED)
    assert not {e for e in _events(logs) if e.startswith("nominatim")}
    assert await trip_count(db_session) == 1


@pytest.mark.asyncio
async def test_nominatim_outage_rejects_an_unconfirmable_anchor_with_a_typed_422(
    client, db_session, drill, closed_url
) -> None:
    dest = await seed_destination(db_session)
    drill(NOMINATIM_BASE_URL=closed_url, **NOMINATIM_FAST)
    anchor = {
        "canonical_name": "Mall Road",
        "location_type": "neighbourhood",
        "lat": 27.05,
        "lng": 88.26,
        "provider": "nominatim",
        "query": "Mall Road Drill City",
        "provider_id": "way/123",
    }

    with capture_logs() as logs, healthy_llm():
        result = await run_generate(
            client,
            dest,
            key="drill-nominatim-anchor",
            extra={"discovery_anchor": anchor},
        )

    # Nominatim cannot confirm the anchor, so the request is refused before any run starts.
    # The refusal is a typed client error, never a 500, and nothing is saved.
    assert result.status_code == 422
    assert "nominatim_geocode_search_failed" in _events(logs)
    assert await runs(db_session) == []
    assert await evaluations(db_session) == []
    assert await trip_count(db_session) == 0
