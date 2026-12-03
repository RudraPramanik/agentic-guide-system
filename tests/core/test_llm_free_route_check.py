"""Startup id check for ``:free`` fallback entries (tasks 2.7, 4.11).

The provider model list is mocked. No test calls a live provider.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from src.config import Settings
from src.core.llm import client as client_module
from src.core.llm.client import (
    _fetch_model_ids,
    _provider_model_id,
    check_free_route_ids,
)

SECRET = "thk_live_SECRET_VALUE_DO_NOT_LEAK"
FREE_ROUTE = "openai/deepseek-v4.1-flash:free"
FREE_ID = "deepseek-v4.1-flash:free"
BASE = "https://tokenharbor.ai/v1"

_REQUIRED = {
    "SECRET_KEY": "x",
    "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
    "NOMINATIM_USER_AGENT": "test-agent",
}


def _entry(**fields: Any) -> dict[str, Any]:
    return {
        "model": FREE_ROUTE,
        "api_key_setting": "TOKEN_HARBOR_KEY",
        "api_base": BASE,
        "supports_tools": True,
        **fields,
    }


def _settings(entries: list[dict[str, Any]], **keys: str) -> Settings:
    return Settings(
        _env_file=None,
        LLM_FALLBACK_MODELS=json.dumps(entries),
        **{"TOKEN_HARBOR_KEY": SECRET, "GROQ_API_KEY": "", **keys},
        **_REQUIRED,
    )


class _RecordingLogger:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def info(self, event: str, **kwargs: Any) -> None:
        self.events.append(("info", event, kwargs))

    def warning(self, event: str, **kwargs: Any) -> None:
        self.events.append(("warning", event, kwargs))


class _FakeLister:
    """Stands in for the provider model list. Records each call."""

    def __init__(self, ids: set[str] | None = None, error: Exception | None = None) -> None:
        self.ids = ids or set()
        self.error = error
        self.calls: list[tuple[str, str]] = []

    async def __call__(self, api_base: str, api_key: str) -> set[str]:
        self.calls.append((api_base, api_key))
        if self.error is not None:
            raise self.error
        return self.ids


def _reasons(logger: _RecordingLogger, event: str) -> list[str | None]:
    return [data.get("reason") for name, ev, data in logger.events if ev == event]


def test_provider_model_id_drops_the_route_prefix() -> None:
    assert _provider_model_id(FREE_ROUTE) == FREE_ID
    assert _provider_model_id("groq/llama-x") == "llama-x"


# 4.11: a listed id stays enabled; an absent id is disabled.


@pytest.mark.asyncio
async def test_listed_free_id_stays_in_the_chain() -> None:
    s = _settings([_entry()])
    logger = _RecordingLogger()
    lister = _FakeLister(ids={FREE_ID, "mimo-v2.5:free"})

    await check_free_route_ids(s, logger, fetch_model_ids=lister)

    assert [e.model for e in s.LLM_FALLBACK_MODELS] == [FREE_ROUTE]
    assert lister.calls == [(BASE, SECRET)]
    assert _reasons(logger, "llm_free_route_disabled") == []
    assert ("info", "llm_free_route_listed") in [(lvl, ev) for lvl, ev, _ in logger.events]


@pytest.mark.asyncio
async def test_absent_free_id_disables_the_entry_and_warns() -> None:
    s = _settings([_entry()])
    logger = _RecordingLogger()
    lister = _FakeLister(ids={"deepseek-v4-flash:free"})

    await check_free_route_ids(s, logger, fetch_model_ids=lister)

    assert s.LLM_FALLBACK_MODELS == []
    assert _reasons(logger, "llm_free_route_disabled") == ["id_absent"]
    level, _, data = logger.events[0]
    assert level == "warning"
    assert data["model"] == FREE_ROUTE
    assert data["key_setting"] == "TOKEN_HARBOR_KEY"


@pytest.mark.asyncio
async def test_absent_id_keeps_other_entries_in_order() -> None:
    other = {"model": "gemini/gemini-x", "api_key_setting": "GEMINI_API_KEY"}
    s = _settings([_entry(), other], GEMINI_API_KEY="g-key")
    lister = _FakeLister(ids=set())

    await check_free_route_ids(s, _RecordingLogger(), fetch_model_ids=lister)

    assert [e.model for e in s.LLM_FALLBACK_MODELS] == ["gemini/gemini-x"]


# Lookup failures disable the entry for this process.


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("connection refused"),
        httpx.HTTPStatusError(
            "401 Unauthorized",
            request=httpx.Request("GET", BASE + "/models"),
            response=httpx.Response(401),
        ),
        ValueError("model list body has no data array"),
    ],
    ids=["network", "http-401", "bad-body"],
)
async def test_failed_lookup_disables_the_entry(error: Exception) -> None:
    s = _settings([_entry()])
    logger = _RecordingLogger()

    await check_free_route_ids(s, logger, fetch_model_ids=_FakeLister(error=error))

    assert s.LLM_FALLBACK_MODELS == []
    assert _reasons(logger, "llm_free_route_disabled") == ["lookup_failed"]
    assert logger.events[0][2]["error_type"] == type(error).__name__


@pytest.mark.asyncio
async def test_free_entry_without_api_base_is_disabled_without_a_call() -> None:
    s = _settings([_entry(api_base=None)])
    logger = _RecordingLogger()
    lister = _FakeLister(ids={FREE_ID})

    await check_free_route_ids(s, logger, fetch_model_ids=lister)

    assert s.LLM_FALLBACK_MODELS == []
    assert lister.calls == []
    assert _reasons(logger, "llm_free_route_disabled") == ["no_api_base"]


# Entries the check does not apply to are never looked up.


@pytest.mark.asyncio
async def test_non_free_entries_are_not_looked_up() -> None:
    s = _settings(
        [{"model": "groq/llama-x", "api_key_setting": "GROQ_API_KEY", "api_base": BASE}],
        GROQ_API_KEY="gsk_other",
    )
    lister = _FakeLister(ids=set())

    await check_free_route_ids(s, _RecordingLogger(), fetch_model_ids=lister)

    assert lister.calls == []
    assert [e.model for e in s.LLM_FALLBACK_MODELS] == ["groq/llama-x"]


@pytest.mark.asyncio
async def test_free_entry_with_empty_key_is_not_looked_up() -> None:
    s = _settings([_entry()], TOKEN_HARBOR_KEY="")
    lister = _FakeLister(ids={FREE_ID})

    await check_free_route_ids(s, _RecordingLogger(), fetch_model_ids=lister)

    assert lister.calls == []
    assert [e.model for e in s.LLM_FALLBACK_MODELS] == [FREE_ROUTE]


# Logs never carry a key value.


@pytest.mark.asyncio
async def test_logs_never_contain_the_key_value() -> None:
    s = _settings([_entry(), _entry(model="openai/mimo-v2.5:free")])
    logger = _RecordingLogger()
    lister = _FakeLister(error=httpx.ConnectError(f"failed for {SECRET}"))

    await check_free_route_ids(s, logger, fetch_model_ids=lister)

    assert SECRET not in repr(logger.events)


# The model-list fetch: request shape and body parsing (httpx mocked by transport).


def _patch_transport(monkeypatch: pytest.MonkeyPatch, handler) -> None:
    real_client = httpx.AsyncClient

    def factory(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        return real_client(*args, transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(client_module.httpx, "AsyncClient", factory)


@pytest.mark.asyncio
async def test_fetch_sends_bearer_key_to_models_url_and_parses_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"id": FREE_ID, "object": "model"},
                    {"object": "model"},
                    {"id": 7},
                ],
            },
        )

    _patch_transport(monkeypatch, handler)

    ids = await _fetch_model_ids(BASE + "/", SECRET)

    assert seen["url"] == BASE + "/models"
    assert seen["auth"] == f"Bearer {SECRET}"
    assert ids == {FREE_ID}


@pytest.mark.asyncio
async def test_fetch_raises_on_error_status(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_transport(monkeypatch, lambda request: httpx.Response(401, json={}))

    with pytest.raises(httpx.HTTPStatusError):
        await _fetch_model_ids(BASE, SECRET)


@pytest.mark.asyncio
async def test_fetch_raises_value_error_on_unexpected_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_transport(monkeypatch, lambda request: httpx.Response(200, json=["not", "a", "dict"]))

    with pytest.raises(ValueError):
        await _fetch_model_ids(BASE, SECRET)
