"""Fallback gateway: failover, per-model endpoint and key, tools, replay, ledger.

litellm is mocked at ``litellm.acompletion``; no provider is contacted. Settings are real
``Settings`` objects so the field names and defaults are the production ones.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, patch

import litellm
import pytest

from src.config import Settings
from src.core.exceptions import WandrLLMError
from src.core.llm.client import (
    chat_completion,
    chat_with_tools,
    current_llm_calls,
    llm_call_ledger,
    use_llm_replay,
)

PRIMARY = "nvidia_nim/primary-model"
FALLBACK = "groq/fallback-model"
GEMINI = "gemini/gemini-fallback"

_REQUIRED = {
    "SECRET_KEY": "x",
    "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
    "NOMINATIM_USER_AGENT": "test-agent",
}


def _settings(*, fallbacks: list[dict[str, Any]] | None = None, **env: Any) -> Settings:
    overrides = {
        "LLM_MODEL": PRIMARY,
        "LLM_API_KEY": "primary-key",
        "LLM_API_BASE": "https://primary.example/v1",
        "LLM_MAX_RETRIES": 1,
        "LLM_TIMEOUT_SECONDS": 1,
        "LLM_FALLBACK_MODELS": json.dumps(fallbacks or []),
        "GROQ_API_KEY": "groq-key",
        "GEMINI_API_KEY": "gemini-key",
    }
    overrides.update(env)
    return Settings(_env_file=None, **{**_REQUIRED, **overrides})


def _groq(
    *, supports_tools: bool = True, api_base: str | None = None
) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "model": FALLBACK,
        "api_key_setting": "GROQ_API_KEY",
        "supports_tools": supports_tools,
    }
    if api_base is not None:
        entry["api_base"] = api_base
    return entry


def _gemini() -> dict[str, Any]:
    return {"model": GEMINI, "api_key_setting": "GEMINI_API_KEY"}


def _answer(
    content: str = "ok", *, prompt: int = 3, completion: int = 5
) -> SimpleNamespace:
    message = SimpleNamespace(content=content, tool_calls=None)
    usage = SimpleNamespace(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=prompt + completion,
    )
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)


def _tool_answer(name: str = "rank_places") -> SimpleNamespace:
    fn = SimpleNamespace(name=name, arguments="{}")
    message = SimpleNamespace(content=None, tool_calls=[SimpleNamespace(function=fn)])
    return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=None)


def _provider_error(kind: type[Exception]) -> Exception:
    if kind is litellm.Timeout:
        return litellm.Timeout("timed out", model="m", llm_provider="p")
    return kind("provider failed", llm_provider="p", model="m")


MESSAGES = [{"role": "user", "content": "hi"}]
TOOLS = [{"type": "function", "function": {"name": "rank_places"}}]


def _patch_settings(settings: Settings):
    return patch("src.core.llm.client.get_settings", return_value=settings)


def _patch_acompletion(side_effect: list[Any]) -> Any:
    return patch(
        "src.core.llm.client.litellm.acompletion",
        new_callable=AsyncMock,
        side_effect=side_effect,
    )


# 4.1 Failover reaches the fallback for every provider-side failure class.
_FAILOVER_CLASSES = [
    litellm.APIConnectionError,
    litellm.ServiceUnavailableError,
    litellm.InternalServerError,
    litellm.Timeout,
    litellm.RateLimitError,
    litellm.AuthenticationError,
]


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", _FAILOVER_CLASSES, ids=lambda k: k.__name__)
async def test_failover_reaches_the_fallback_for_each_provider_failure(kind) -> None:
    settings = _settings(fallbacks=[_groq()])
    with (
        _patch_settings(settings),
        _patch_acompletion([_provider_error(kind), _answer("from groq")]) as mock_ac,
        patch("src.core.llm.client.asyncio.sleep", new=AsyncMock()),
    ):
        result = await chat_completion(MESSAGES)

    assert result.content == "from groq"
    assert result.model == FALLBACK
    assert result.fallback_used is True
    assert [c.kwargs["model"] for c in mock_ac.await_args_list] == [PRIMARY, FALLBACK]


# 4.2 Bad request and content policy are not failover; the error comes back unchanged.
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "kind",
    [litellm.BadRequestError, litellm.ContentPolicyViolationError],
    ids=lambda k: k.__name__,
)
async def test_bad_request_is_not_failed_over(kind) -> None:
    settings = _settings(fallbacks=[_groq()])
    error = kind("rejected", llm_provider="p", model="m")
    with _patch_settings(settings), _patch_acompletion([error, _answer()]) as mock_ac:
        with pytest.raises(WandrLLMError) as exc_info:
            await chat_completion(MESSAGES)

    assert mock_ac.await_count == 1
    assert isinstance(exc_info.value.__cause__, kind)


# 4.3 Each attempt gets its own model's key and base; the primary base never leaves.
@pytest.mark.asyncio
async def test_each_attempt_sends_its_own_key_and_base() -> None:
    settings = _settings(fallbacks=[_groq(api_base="https://groq.example/openai/v1")])
    with (
        _patch_settings(settings),
        _patch_acompletion(
            [litellm.APIConnectionError("down", llm_provider="p", model="m"), _answer()]
        ) as mock_ac,
    ):
        await chat_completion(MESSAGES)

    primary_kwargs, fallback_kwargs = (c.kwargs for c in mock_ac.await_args_list)
    assert primary_kwargs["api_key"] == "primary-key"
    assert primary_kwargs["api_base"] == "https://primary.example/v1"
    assert fallback_kwargs["api_key"] == "groq-key"
    assert fallback_kwargs["api_base"] == "https://groq.example/openai/v1"
    assert "primary.example" not in json.dumps(fallback_kwargs, default=str)


@pytest.mark.asyncio
async def test_fallback_without_its_own_base_gets_none_not_the_primary_base() -> None:
    settings = _settings(fallbacks=[_groq()])
    with (
        _patch_settings(settings),
        _patch_acompletion(
            [litellm.APIConnectionError("down", llm_provider="p", model="m"), _answer()]
        ) as mock_ac,
    ):
        await chat_completion(MESSAGES)

    fallback_kwargs = mock_ac.await_args_list[1].kwargs
    assert fallback_kwargs["api_base"] is None


# 4.4 The model that answered is recorded; a primary answer sets no fallback flag.
@pytest.mark.asyncio
async def test_primary_answer_is_not_marked_as_fallback() -> None:
    settings = _settings(fallbacks=[_groq()])
    with _patch_settings(settings), _patch_acompletion([_answer("primary")]) as mock_ac:
        result = await chat_completion(MESSAGES)

    assert result.model == PRIMARY
    assert result.fallback_used is False
    assert mock_ac.await_count == 1


# 4.6 Tool calling skips fallbacks that are not marked as tool-capable.
@pytest.mark.asyncio
async def test_tool_calling_skips_an_unmarked_fallback() -> None:
    settings = _settings(fallbacks=[_groq(supports_tools=False)])
    error = litellm.APIConnectionError("down", llm_provider="p", model="m")
    with _patch_settings(settings), _patch_acompletion([error, _answer()]) as mock_ac:
        with pytest.raises(WandrLLMError):
            await chat_with_tools(messages=MESSAGES, tools=TOOLS)

    assert mock_ac.await_count == 1


@pytest.mark.asyncio
async def test_tool_calling_uses_a_marked_fallback_and_reports_it() -> None:
    settings = _settings(fallbacks=[_groq(supports_tools=True)])
    error = litellm.APIConnectionError("down", llm_provider="p", model="m")
    with (
        _patch_settings(settings),
        _patch_acompletion([error, _tool_answer("check_readiness")]) as mock_ac,
    ):
        result = await chat_with_tools(messages=MESSAGES, tools=TOOLS)

    assert mock_ac.await_args_list[1].kwargs["model"] == FALLBACK
    assert result.tool_calls[0]["name"] == "check_readiness"
    assert result.model == FALLBACK
    assert result.fallback_used is True


@pytest.mark.asyncio
async def test_tool_calling_never_sends_tools_to_an_unmarked_fallback_even_when_primary_is_fine() -> (
    None
):
    settings = _settings(fallbacks=[_groq(supports_tools=False)])
    with _patch_settings(settings), _patch_acompletion([_tool_answer()]) as mock_ac:
        result = await chat_with_tools(messages=MESSAGES, tools=TOOLS)

    assert mock_ac.await_count == 1
    assert result.model == PRIMARY


# 4.7 An empty key disables its entry: it is never called.
@pytest.mark.asyncio
async def test_entry_with_empty_key_is_never_called() -> None:
    settings = _settings(fallbacks=[_groq()], GROQ_API_KEY="")
    error = litellm.APIConnectionError("down", llm_provider="p", model="m")
    with _patch_settings(settings), _patch_acompletion([error]) as mock_ac:
        with pytest.raises(WandrLLMError):
            await chat_completion(MESSAGES)

    assert mock_ac.await_count == 1


@pytest.mark.asyncio
async def test_failover_walks_past_an_entry_to_the_next_configured_one() -> None:
    settings = _settings(fallbacks=[_groq(), _gemini()])
    error = litellm.APIConnectionError("down", llm_provider="p", model="m")
    with (
        _patch_settings(settings),
        _patch_acompletion([error, error, _answer("from gemini")]) as mock_ac,
    ):
        result = await chat_completion(MESSAGES)

    assert [c.kwargs["model"] for c in mock_ac.await_args_list] == [
        PRIMARY,
        FALLBACK,
        GEMINI,
    ]
    assert result.model == GEMINI


@pytest.mark.asyncio
async def test_fallback_that_is_the_primary_model_is_not_tried_twice() -> None:
    settings = _settings(
        fallbacks=[{"model": PRIMARY, "api_key_setting": "GROQ_API_KEY"}]
    )
    error = litellm.APIConnectionError("down", llm_provider="p", model="m")
    with _patch_settings(settings), _patch_acompletion([error]) as mock_ac:
        with pytest.raises(WandrLLMError):
            await chat_completion(MESSAGES)

    assert mock_ac.await_count == 1


# 2.5 Replay never calls a provider; a recording made under a fallback is found there.
@pytest.mark.asyncio
async def test_replay_answers_from_a_fallback_recording_without_calling_a_provider(
    tmp_path,
) -> None:
    settings = _settings(fallbacks=[_groq()])
    error = litellm.APIConnectionError("down", llm_provider="p", model="m")
    with _patch_settings(settings):
        with (
            use_llm_replay("record", root=tmp_path),
            _patch_acompletion([error, _answer("recorded by groq")]),
        ):
            recorded = await chat_completion(MESSAGES)
        with use_llm_replay("replay", root=tmp_path), _patch_acompletion([]) as mock_ac:
            replayed = await chat_completion(MESSAGES)

    assert recorded.model == FALLBACK
    assert replayed.content == "recorded by groq"
    assert replayed.model == FALLBACK
    assert replayed.fallback_used is True
    assert mock_ac.await_count == 0


# 3.1 / 4.4 The ledger holds the answering model per call, inside one generation scope.
@pytest.mark.asyncio
async def test_ledger_records_the_answering_model_and_its_usage() -> None:
    settings = _settings(fallbacks=[_groq()])
    error = litellm.APIConnectionError("down", llm_provider="p", model="m")
    with (
        _patch_settings(settings),
        _patch_acompletion([error, _answer("ok", prompt=7, completion=11)]),
        llm_call_ledger() as calls,
    ):
        await chat_completion(MESSAGES)
        seen = current_llm_calls()

    assert len(calls) == 1
    assert calls[0].model == FALLBACK
    assert calls[0].fallback is True
    assert calls[0].usage.prompt_tokens == 7
    assert calls[0].usage.completion_tokens == 11
    assert seen == calls


@pytest.mark.asyncio
async def test_generic_api_error_with_status_403_falls_back() -> None:
    # Token Harbor's disabled or spent free route: LiteLLM wraps it as a plain APIError
    # carrying only the HTTP status. Classified by status, it must fall through.
    settings = _settings(fallbacks=[_groq()])
    forbidden = litellm.APIError(
        status_code=403,
        message="Free models are turned off for your account.",
        llm_provider="openai",
        model=PRIMARY,
    )
    with _patch_settings(settings), _patch_acompletion([forbidden, _answer("from groq")]) as mock_ac:
        result = await chat_completion(MESSAGES)

    assert result.model == FALLBACK
    assert mock_ac.await_count == 2


@pytest.mark.asyncio
async def test_generic_api_error_with_status_400_does_not_fall_back() -> None:
    settings = _settings(fallbacks=[_groq()])
    bad = litellm.APIError(
        status_code=400,
        message="invalid request",
        llm_provider="openai",
        model=PRIMARY,
    )
    with _patch_settings(settings), _patch_acompletion([bad, _answer()]) as mock_ac:
        with pytest.raises(WandrLLMError):
            await chat_completion(MESSAGES)

    assert mock_ac.await_count == 1


@pytest.mark.asyncio
async def test_calls_outside_a_generation_scope_are_not_recorded() -> None:
    settings = _settings(fallbacks=[_groq()])
    with _patch_settings(settings), _patch_acompletion([_answer()]):
        await chat_completion(MESSAGES)

    assert current_llm_calls() == []
