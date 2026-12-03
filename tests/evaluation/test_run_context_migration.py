"""Alembic up/down/up for the run_context revision against a scratch database.

Proves the migration is additive and reversible, and that rows written before it
keep their values and read back with no run context (NULL).
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.engine.url import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from src.config import get_settings

_ROOT = Path(__file__).resolve().parents[2]
_SCRATCH_SUFFIX = "_eval_context_mig"
_SCRATCH_DB = "wandr" + _SCRATCH_SUFFIX
_PREVIOUS_HEAD = "e1b4f5a67c83"
_THIS_REVISION = "f2c5a6b78d94"
_NEW_COLUMNS = {"run_context", "llm_cost_estimate"}
_NEW_INDEX = "ix_trip_eval_created"


def _scratch_url() -> str:
    if not _SCRATCH_DB.endswith(_SCRATCH_SUFFIX):
        raise RuntimeError(f"scratch database name must end with {_SCRATCH_SUFFIX}")
    url = make_url(get_settings().DATABASE_URL).set(database=_SCRATCH_DB)
    rendered = url.render_as_string(hide_password=False)
    if rendered.endswith("/wandr") or rendered.endswith("/wandr_test"):
        raise RuntimeError("refusing to point Alembic at wandr or wandr_test")
    return rendered


def _alembic(*args: str) -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = _scratch_url()
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"alembic {' '.join(args)} failed\n{completed.stdout}\n{completed.stderr}"
        )


async def _admin_execute(statement: str) -> None:
    engine = create_async_engine(
        get_settings().DATABASE_URL,
        isolation_level="AUTOCOMMIT",
    )
    try:
        async with engine.connect() as conn:
            await conn.execute(text(statement))
    finally:
        await engine.dispose()


async def _recreate_scratch() -> None:
    await _admin_execute(
        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
        f"WHERE datname = '{_SCRATCH_DB}' AND pid <> pg_backend_pid()"
    )
    try:
        await _admin_execute(f'DROP DATABASE IF EXISTS "{_SCRATCH_DB}"')
        await _admin_execute(f'CREATE DATABASE "{_SCRATCH_DB}"')
    except Exception as exc:
        pytest.fail(
            "CREATE DATABASE failed for the scratch migration database. "
            "Not pointing Alembic at wandr or wandr_test. "
            f"{type(exc).__name__}: {exc}"
        )


async def _scratch_fetch(statement: str, **params):
    engine = create_async_engine(_scratch_url())
    try:
        async with engine.connect() as conn:
            return (await conn.execute(text(statement), params)).all()
    finally:
        await engine.dispose()


async def _scratch_write(statement: str, **params) -> None:
    engine = create_async_engine(_scratch_url())
    try:
        async with engine.begin() as conn:
            await conn.execute(text(statement), params)
    finally:
        await engine.dispose()


async def _columns() -> set[str]:
    rows = await _scratch_fetch(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'trip_evaluations'"
    )
    return {row[0] for row in rows}


async def _index_exists() -> bool:
    rows = await _scratch_fetch(
        "SELECT 1 FROM pg_indexes WHERE tablename = 'trip_evaluations' "
        "AND indexname = :name",
        name=_NEW_INDEX,
    )
    return bool(rows)


async def _insert_legacy_row(evaluation_id: uuid.UUID) -> None:
    """A row exactly as the previous schema would have written it."""
    destination_id = uuid.uuid4()
    await _scratch_write(
        "INSERT INTO destinations (id, name, country, display_name, lat, lng, "
        "place_count, enriched_count, indexed_count) "
        "VALUES (:id, 'Legacy', 'IN', 'Legacy, IN', 1.0, 2.0, 0, 0, 0)",
        id=destination_id,
    )
    await _scratch_write(
        "INSERT INTO trip_evaluations (id, destination_id, raw_input, "
        "parsed_preferences, candidates_retrieved, candidates_after_ranking, "
        "final_route, places_per_day, total_distance_km, base_lat, base_lng, "
        "generation_time_ms, token_usage, llm_model, llm_retry_count, "
        "tool_loop_count, tool_trace, agent_phase_reached, used_geo_fallback, "
        "used_osrm_fallback, abort_triggered, validation_passed, "
        "validation_warnings, user_saved, user_edited) VALUES "
        "(:id, :dest, 'legacy input', '{}', 3, 2, '{}', '[]', 1.5, 0, 0, "
        "1234, '{\"total_tokens\": 7}', 'legacy-model', 1, 2, '[]', 'discover', "
        "false, false, false, true, '[]', false, false)",
        id=evaluation_id,
        dest=destination_id,
    )


async def _legacy_snapshot(evaluation_id: uuid.UUID):
    rows = await _scratch_fetch(
        "SELECT raw_input, generation_time_ms, llm_model, token_usage, "
        "candidates_retrieved FROM trip_evaluations WHERE id = :id",
        id=evaluation_id,
    )
    assert len(rows) == 1
    return tuple(rows[0])


@pytest.fixture
async def scratch_database() -> AsyncIterator[None]:
    await _recreate_scratch()
    try:
        yield
    finally:
        await _admin_execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            f"WHERE datname = '{_SCRATCH_DB}' AND pid <> pg_backend_pid()"
        )
        await _admin_execute(f'DROP DATABASE IF EXISTS "{_SCRATCH_DB}"')


@pytest.mark.asyncio
async def test_up_down_up_keeps_existing_rows_and_is_additive(
    scratch_database,
) -> None:
    _alembic("upgrade", _PREVIOUS_HEAD)
    assert not (_NEW_COLUMNS & await _columns())
    assert not await _index_exists()

    evaluation_id = uuid.uuid4()
    await _insert_legacy_row(evaluation_id)
    before = await _legacy_snapshot(evaluation_id)

    _alembic("upgrade", _THIS_REVISION)
    assert _NEW_COLUMNS <= await _columns()
    assert await _index_exists()
    assert await _legacy_snapshot(evaluation_id) == before
    # No default on purpose: the legacy row is recognizable by NULL.
    rows = await _scratch_fetch(
        "SELECT run_context, llm_cost_estimate FROM trip_evaluations WHERE id = :id",
        id=evaluation_id,
    )
    assert tuple(rows[0]) == (None, None)

    _alembic("downgrade", _PREVIOUS_HEAD)
    assert not (_NEW_COLUMNS & await _columns())
    assert not await _index_exists()
    assert await _legacy_snapshot(evaluation_id) == before

    _alembic("upgrade", _THIS_REVISION)
    assert _NEW_COLUMNS <= await _columns()
    assert await _index_exists()
    assert await _legacy_snapshot(evaluation_id) == before
