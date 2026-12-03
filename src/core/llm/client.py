"""Wandr — LiteLLM gateway. The only module that imports litellm."""

from __future__ import annotations

import asyncio
import contextvars
import hashlib
import json
import re
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

import httpx
import litellm
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    wait_exponential,
)

from src.config import FallbackModel, Settings, get_settings
from src.core.exceptions import WandrLLMError
from src.core.observability.logging import get_logger

log = get_logger()

_T = TypeVar("_T")

# Retries observed for the in-flight gateway call (before_sleep bumps).
_retry_bumps: contextvars.ContextVar[int] = contextvars.ContextVar(
    "llm_retry_bumps", default=0
)

_REPLAY_MODES = frozenset({"off", "replay", "record"})
# None means "use Settings.LLM_REPLAY_MODE". A context value wins for this task.
_replay_mode: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "llm_replay_mode", default=None
)
_replay_root: contextvars.ContextVar[Path | None] = contextvars.ContextVar(
    "llm_replay_root", default=None
)
# Planner nodes catch WandrLLMError. The runner still has to see a miss.
_replay_misses: contextvars.ContextVar[list[str] | None] = contextvars.ContextVar(
    "llm_replay_misses", default=None
)


def _effective_replay_mode() -> str:
    override = _replay_mode.get()
    if override is not None:
        return override
    # Stubs of get_settings() that predate this setting stay on the live path.
    mode = getattr(get_settings(), "LLM_REPLAY_MODE", "off")
    if mode not in _REPLAY_MODES:
        return "off"
    return mode


def _replay_dir() -> Path:
    override = _replay_root.get()
    if override is not None:
        return override
    return Path(__file__).resolve().parents[3] / "evals" / "replay"


@contextmanager
def use_llm_replay(mode: str, *, root: Path | None = None):
    """Process-local replay mode. Does not read or write environment variables."""
    if mode not in _REPLAY_MODES:
        raise ValueError("LLM replay mode must be off, replay, or record")
    mode_token = _replay_mode.set(mode)
    root_token = _replay_root.set(root) if root is not None else None
    miss_token = _replay_misses.set([])
    try:
        yield
    finally:
        _replay_mode.reset(mode_token)
        _replay_misses.reset(miss_token)
        if root_token is not None:
            _replay_root.reset(root_token)


def replay_misses() -> list[str]:
    """Fixture ids that raised replay_miss in the active use_llm_replay block."""
    found = _replay_misses.get()
    return list(found or [])


@dataclass(frozen=True)
class LLMCall:
    """One gateway call that returned an answer, with the model that answered it."""

    model: str
    usage: LLMUsage
    fallback: bool


# Answered calls of the generation in progress. None outside a generation scope, so
# calls made by scripts and tests are not recorded anywhere.
_call_ledger: contextvars.ContextVar[list[LLMCall] | None] = contextvars.ContextVar(
    "llm_call_ledger", default=None
)


@contextmanager
def llm_call_ledger() -> Iterator[list[LLMCall]]:
    """Collect the answered calls made while this block runs (one generation)."""
    calls: list[LLMCall] = []
    token = _call_ledger.set(calls)
    try:
        yield calls
    finally:
        _call_ledger.reset(token)


def current_llm_calls() -> list[LLMCall]:
    """Answered calls of the active generation scope, or an empty list."""
    return list(_call_ledger.get() or [])


def _record_answer(model: str, usage: LLMUsage, *, fallback: bool) -> None:
    calls = _call_ledger.get()
    if calls is not None:
        calls.append(LLMCall(model=model, usage=usage, fallback=fallback))


# Tool traces put elapsed ms into the next prompt. That is a timestamp, not identity.
_TRACE_MS = re.compile(r"ms=-?[0-9]+(?:\.[0-9]+)?")


def _without_timestamps(value: Any) -> Any:
    """Drop duration stamps so the same logical call keeps one fixture."""
    if isinstance(value, str):
        return _TRACE_MS.sub("ms=0", value)
    if isinstance(value, list):
        return [_without_timestamps(item) for item in value]
    if isinstance(value, dict):
        return {key: _without_timestamps(item) for key, item in value.items()}
    return value


def _fixture_id(operation: str, model: str, payload: dict) -> str:
    """Identity is operation + model + canonical payload. Not time or retries."""
    body = {
        "model": model,
        "operation": operation,
        "payload": _without_timestamps(payload),
    }
    raw = json.dumps(
        body,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _write_fixture(fixture_id: str, document: dict) -> None:
    directory = _replay_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{fixture_id}.json"
    path.write_text(
        json.dumps(document, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _load_fixture(fixture_id: str) -> dict:
    path = _replay_dir() / f"{fixture_id}.json"
    if not path.is_file():
        found = _replay_misses.get()
        if found is not None:
            found.append(fixture_id)
        raise WandrLLMError(
            code="replay_miss",
            message=f"replay_miss: {fixture_id}",
        )
    return json.loads(path.read_text(encoding="utf-8"))


def _usage_from_fixture(document: dict) -> LLMUsage:
    raw = document.get("usage") or {}
    prompt = int(raw.get("prompt_tokens") or 0)
    completion = int(raw.get("completion_tokens") or 0)
    total = int(raw.get("total_tokens") or (prompt + completion))
    return LLMUsage(
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=total,
    )


def _usage_document(usage: LLMUsage) -> dict[str, int]:
    return {
        "prompt_tokens": usage.prompt_tokens,
        "completion_tokens": usage.completion_tokens,
        "total_tokens": usage.total_tokens,
    }


@dataclass(frozen=True)
class LLMUsage:
    """Token counts from a provider response; empty when usage is absent."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class ChatCompletionResult:
    """chat_completion return — content plus captured usage/retries.

    ``model`` is the model that answered; ``fallback_used`` is True when that is a
    fallback entry, not the primary ``LLM_MODEL``.
    """

    content: str
    usage: LLMUsage = field(default_factory=LLMUsage)
    retry_count: int = 0
    model: str | None = None
    fallback_used: bool = False


def _embedding_api_key(settings) -> str:
    """Prefer GEMINI_API_KEY for gemini/* embed models; else LLM_API_KEY."""
    model = settings.PLACES_EMBEDDING_MODEL
    if model.startswith("gemini/") and settings.GEMINI_API_KEY:
        return settings.GEMINI_API_KEY
    if settings.GEMINI_API_KEY:
        return settings.GEMINI_API_KEY
    return settings.LLM_API_KEY


def _require_llm_api_key(settings) -> str:
    """Refuse empty LLM_API_KEY before LiteLLM (catalog boot stays key-optional)."""
    key = (settings.LLM_API_KEY or "").strip()
    if not key:
        raise WandrLLMError(
            code="llm_unavailable",
            message=(
                "LLM_API_KEY is empty. Set it in the Compose env_file `.env` "
                "(see `.env.example`) before generate/enrich."
            ),
        )
    return key


def _require_embedding_api_key(settings) -> str:
    """Refuse empty resolved embedding key before LiteLLM."""
    key = (_embedding_api_key(settings) or "").strip()
    if not key:
        raise WandrLLMError(
            code="llm_unavailable",
            message=(
                "Embedding API key is empty. Set LLM_API_KEY (or GEMINI_API_KEY "
                "for gemini/* embeddings) in the Compose env_file `.env` "
                "(see `.env.example`)."
            ),
        )
    return key


# Provider-side failures. A different model or endpoint can answer these. Timeout is a
# subclass of APIConnectionError; it is listed for intent. Bad requests and content
# policy rejections are not here: another model would reject the same request.
_FAILOVER_ERRORS: tuple[type[BaseException], ...] = (
    litellm.Timeout,
    litellm.RateLimitError,
    litellm.APIConnectionError,
    litellm.ServiceUnavailableError,
    litellm.InternalServerError,
    litellm.AuthenticationError,
    litellm.PermissionDeniedError,
)
# Some providers report a provider-side failure as a generic APIError with only the HTTP
# status set (Token Harbor's 403 for a disabled or spent free route is one). Classify those
# by status. 400, 404 and 422 are request problems: another model would repeat them.
_FAILOVER_STATUS: frozenset[int] = frozenset({401, 403, 408, 429, 500, 502, 503, 504})


@dataclass(frozen=True)
class _Attempt:
    """One model to try, with the endpoint and key that model needs."""

    model: str
    api_key: str
    api_base: str | None
    primary: bool


def _enabled_fallbacks(settings: Settings) -> list[tuple[FallbackModel, str]]:
    """Fallback entries whose key setting is non-empty, in configured order."""
    found: list[tuple[FallbackModel, str]] = []
    for entry in settings.LLM_FALLBACK_MODELS:
        key = (getattr(settings, entry.api_key_setting, "") or "").strip()
        if key:
            found.append((entry, key))
    return found


def _attempts(settings: Settings, *, model: str | None, tools: bool) -> list[_Attempt]:
    """Primary first, then enabled fallbacks. Each carries its own key and base.

    The primary endpoint (``LLM_API_BASE``) is sent to the primary model only.
    """
    primary_model = model or settings.LLM_MODEL
    attempts: list[_Attempt] = []
    primary_key = (settings.LLM_API_KEY or "").strip()
    if primary_key:
        attempts.append(
            _Attempt(
                model=primary_model,
                api_key=primary_key,
                api_base=settings.LLM_API_BASE or None,
                primary=True,
            )
        )
    for entry, key in _enabled_fallbacks(settings):
        if entry.model == primary_model:
            continue
        if tools and not entry.supports_tools:
            continue
        attempts.append(
            _Attempt(
                model=entry.model,
                api_key=key,
                api_base=entry.api_base,
                primary=False,
            )
        )
    if not attempts:
        # No primary key and no usable fallback: raise the documented key error.
        _require_llm_api_key(settings)
    return attempts


def _is_failover(exc: WandrLLMError) -> bool:
    """WandrLLMError wraps the provider exception it came from. Check that cause."""
    cause = exc.__cause__
    if isinstance(cause, _FAILOVER_ERRORS):
        return True
    status = getattr(cause, "status_code", None)
    return isinstance(status, int) and status in _FAILOVER_STATUS


async def _answer_with_failover(
    attempts: list[_Attempt],
    call: Callable[[_Attempt], Awaitable[_T]],
) -> tuple[_Attempt, _T]:
    """Try each attempt in order. Move on only after a provider-side failure."""
    last: WandrLLMError | None = None
    for index, attempt in enumerate(attempts):
        try:
            return attempt, await call(attempt)
        except WandrLLMError as exc:
            if not _is_failover(exc):
                raise
            last = exc
            is_last = index == len(attempts) - 1
            log.warning(
                "llm_failover",
                failed_model=attempt.model,
                error_type=type(exc.__cause__).__name__,
                next_model=None if is_last else attempts[index + 1].model,
            )
    if last is None:
        raise WandrLLMError(code="llm_unavailable", message="no LLM attempt was made")
    raise last


def _replay_chain(settings: Settings, *, model: str | None, tools: bool) -> list[str]:
    """Model ids a replay may answer from: primary first, then the configured entries."""
    chain = [model or settings.LLM_MODEL]
    for entry in settings.LLM_FALLBACK_MODELS:
        if tools and not entry.supports_tools:
            continue
        if entry.model not in chain:
            chain.append(entry.model)
    return chain


def _load_replay_answer(
    operation: str, models: list[str], payload: dict
) -> tuple[dict, str]:
    """First recorded answer along the chain. Never calls a provider.

    A recording made while a fallback answered is stored under that fallback's id, so
    replay looks along the same chain. Nothing found raises ``replay_miss`` for the
    primary id, as a single-model replay always did.
    """
    for model_id in models:
        path = _replay_dir() / f"{_fixture_id(operation, model_id, payload)}.json"
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8")), model_id
    return _load_fixture(_fixture_id(operation, models[0], payload)), models[0]


def log_fallback_configuration(settings: Settings, logger: Any) -> None:
    """Startup: name each fallback entry and whether it can be called. No key values."""
    for entry in settings.LLM_FALLBACK_MODELS:
        enabled = bool((getattr(settings, entry.api_key_setting, "") or "").strip())
        if enabled:
            logger.info(
                "llm_fallback_enabled",
                model=entry.model,
                key_setting=entry.api_key_setting,
                supports_tools=entry.supports_tools,
            )
        else:
            logger.warning(
                "llm_fallback_disabled",
                model=entry.model,
                key_setting=entry.api_key_setting,
                reason="key_empty",
            )


_FREE_ROUTE_SUFFIX = ":free"
_MODEL_LIST_TIMEOUT_SECONDS = 10.0

ModelIdFetcher = Callable[[str, str], Awaitable[set[str]]]


def _provider_model_id(route: str) -> str:
    """``openai/deepseek-v4.1-flash:free`` -> ``deepseek-v4.1-flash:free``."""
    return route.partition("/")[2]


async def _fetch_model_ids(api_base: str, api_key: str) -> set[str]:
    """``GET {api_base}/models`` with a Bearer key. Returns the listed model ids.

    Raises ``httpx.HTTPError`` on transport or status failure and ``ValueError`` on an
    unexpected body. The key is only sent in the Authorization header, never logged.
    """
    url = api_base.rstrip("/") + "/models"
    async with httpx.AsyncClient(timeout=_MODEL_LIST_TIMEOUT_SECONDS) as client:
        response = await client.get(url, headers={"Authorization": f"Bearer {api_key}"})
    response.raise_for_status()
    body = response.json()
    items = body.get("data") if isinstance(body, dict) else None
    if not isinstance(items, list):
        raise ValueError("model list body has no data array")
    return {
        item["id"]
        for item in items
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }


async def check_free_route_ids(
    settings: Settings,
    logger: Any,
    *,
    fetch_model_ids: ModelIdFetcher = _fetch_model_ids,
) -> None:
    """Startup: disable each enabled ``:free`` entry whose id the provider does not list.

    Free-route ids rotate, so an id can disappear between deploys. A listed id stays in the
    chain. An absent id, a missing ``api_base``, or a failed lookup disables the entry for
    this process and logs its name, never a key value. Entries without the ``:free``
    suffix and entries with an empty key are not called here. The kept list replaces
    ``settings.LLM_FALLBACK_MODELS``, so no later call can reach a disabled entry.
    """
    kept: list[FallbackModel] = []
    for entry in settings.LLM_FALLBACK_MODELS:
        key = (getattr(settings, entry.api_key_setting, "") or "").strip()
        if not entry.model.endswith(_FREE_ROUTE_SUFFIX) or not key:
            kept.append(entry)
            continue
        if not entry.api_base:
            logger.warning(
                "llm_free_route_disabled",
                model=entry.model,
                key_setting=entry.api_key_setting,
                reason="no_api_base",
            )
            continue
        try:
            listed = await fetch_model_ids(entry.api_base, key)
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning(
                "llm_free_route_disabled",
                model=entry.model,
                key_setting=entry.api_key_setting,
                reason="lookup_failed",
                error_type=type(exc).__name__,
            )
            continue
        if _provider_model_id(entry.model) in listed:
            logger.info(
                "llm_free_route_listed",
                model=entry.model,
                key_setting=entry.api_key_setting,
            )
            kept.append(entry)
        else:
            logger.warning(
                "llm_free_route_disabled",
                model=entry.model,
                key_setting=entry.api_key_setting,
                reason="id_absent",
            )
    settings.LLM_FALLBACK_MODELS = kept


def _llm_stop(retry_state: RetryCallState) -> bool:
    return retry_state.attempt_number >= get_settings().LLM_MAX_RETRIES


def _log_llm_retry(retry_state: RetryCallState) -> None:
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    model = retry_state.kwargs.get("model")
    if model is None:
        model = get_settings().LLM_MODEL
    wait_seconds = (
        retry_state.next_action.sleep
        if retry_state.next_action is not None
        else 0
    )
    log.warning(
        "llm_retry",
        model=model,
        attempt_number=retry_state.attempt_number,
        error_type=type(exc).__name__ if exc else "unknown",
        wait_seconds=wait_seconds,
    )


def _before_sleep_llm(retry_state: RetryCallState) -> None:
    _retry_bumps.set(_retry_bumps.get() + 1)
    _log_llm_retry(retry_state)


def _llm_retry_error(retry_state: RetryCallState) -> None:
    exc = retry_state.outcome.exception()
    raise WandrLLMError(
        code="llm_unavailable",
        message=f"LLM call failed after retries: {type(exc).__name__}",
    ) from exc


_llm_retry = retry(
    stop=_llm_stop,
    wait=wait_exponential(multiplier=1, min=2, max=30),
    retry=retry_if_exception_type((litellm.Timeout, litellm.RateLimitError)),
    reraise=False,
    before_sleep=_before_sleep_llm,
    retry_error_callback=_llm_retry_error,
)


def _usage_from_response(response: object) -> LLMUsage:
    """Extract usage; missing/partial → empty/zeros, never raise."""
    try:
        raw = getattr(response, "usage", None)
        if raw is None and isinstance(response, dict):
            raw = response.get("usage")
        if raw is None:
            return LLMUsage()
        if isinstance(raw, dict):
            prompt = int(raw.get("prompt_tokens") or 0)
            completion = int(raw.get("completion_tokens") or 0)
            total = int(raw.get("total_tokens") or (prompt + completion))
        else:
            prompt = int(getattr(raw, "prompt_tokens", 0) or 0)
            completion = int(getattr(raw, "completion_tokens", 0) or 0)
            total = int(getattr(raw, "total_tokens", 0) or (prompt + completion))
        return LLMUsage(
            prompt_tokens=prompt,
            completion_tokens=completion,
            total_tokens=total,
        )
    except Exception:
        return LLMUsage()


def merge_token_usage(existing: dict | None, usage: LLMUsage) -> dict[str, int]:
    """Sum usage into a TravelState-style token_usage dict.

    ``call_count`` counts merged gateway calls. It lets cost accounting tell a
    generation that made no calls from one whose provider reported no usage.
    """
    base = existing if isinstance(existing, dict) else {}
    return {
        "prompt_tokens": int(base.get("prompt_tokens") or 0) + usage.prompt_tokens,
        "completion_tokens": int(base.get("completion_tokens") or 0)
        + usage.completion_tokens,
        "total_tokens": int(base.get("total_tokens") or 0) + usage.total_tokens,
        "call_count": int(base.get("call_count") or 0) + 1,
    }


def _emit_generation_span(
    *,
    name: str,
    model: str,
    usage: LLMUsage,
    latency_ms: float,
    retry_count: int,
) -> None:
    """Best-effort Langfuse generation span; never raises."""
    try:
        from src.core.observability.tracing import safe_generation_span

        safe_generation_span(
            name=name,
            model=model,
            usage=usage,
            latency_ms=latency_ms,
            retry_count=retry_count,
        )
    except Exception:
        pass


@dataclass
class LLMToolResponse:
    tool_calls: list[dict]
    content: str | None
    usage: LLMUsage = field(default_factory=LLMUsage)
    retry_count: int = 0
    model: str | None = None
    fallback_used: bool = False


@_llm_retry
async def _chat_completion_inner(
    messages: list[dict],
    *,
    model: str,
    api_key: str,
    api_base: str | None,
    response_format: dict | None = None,
) -> tuple[str, LLMUsage, str]:
    settings = get_settings()
    try:
        response = await litellm.acompletion(
            model=model,
            messages=messages,
            response_format=response_format,
            api_key=api_key,
            api_base=api_base,
            timeout=settings.LLM_TIMEOUT_SECONDS,
        )
        content = response.choices[0].message.content
        return (
            (content if content is not None else ""),
            _usage_from_response(response),
            model,
        )
    except litellm.RateLimitError as e:
        retry_after = getattr(e, "retry_after", None) or 5
        await asyncio.sleep(float(retry_after))
        raise
    except litellm.Timeout:
        raise
    except WandrLLMError:
        raise
    except Exception as e:
        raise WandrLLMError(
            code="llm_unavailable",
            message=f"LLM call failed after retries: {type(e).__name__}",
        ) from e


async def chat_completion(
    messages: list[dict],
    model: str | None = None,
    response_format: dict | None = None,
) -> ChatCompletionResult:
    _retry_bumps.set(0)
    started = time.perf_counter()
    settings = get_settings()
    primary = model or settings.LLM_MODEL
    payload = {"messages": messages, "response_format": response_format}
    mode = _effective_replay_mode()
    if mode == "replay":
        chain = _replay_chain(settings, model=model, tools=False)
        document, answered = _load_replay_answer("chat_completion", chain, payload)
        usage = _usage_from_fixture(document)
        fallback = answered != primary
        _record_answer(answered, usage, fallback=fallback)
        return ChatCompletionResult(
            content=str(document.get("content") or ""),
            usage=usage,
            retry_count=int(document.get("retry_count") or 0),
            model=answered,
            fallback_used=fallback,
        )
    attempts = _attempts(settings, model=model, tools=False)
    answered_model = attempts[0].model
    try:
        attempt, (content, usage, _) = await _answer_with_failover(
            attempts,
            lambda a: _chat_completion_inner(
                messages,
                model=a.model,
                api_key=a.api_key,
                api_base=a.api_base,
                response_format=response_format,
            ),
        )
        answered_model = attempt.model
        fallback = not attempt.primary
        retries = _retry_bumps.get()
        if mode == "record":
            _write_fixture(
                _fixture_id("chat_completion", answered_model, payload),
                {
                    "operation": "chat_completion",
                    "model": answered_model,
                    "content": content,
                    "usage": _usage_document(usage),
                    "retry_count": retries,
                },
            )
        _record_answer(answered_model, usage, fallback=fallback)
        _emit_generation_span(
            name="chat_completion",
            model=answered_model,
            usage=usage,
            latency_ms=(time.perf_counter() - started) * 1000,
            retry_count=retries,
        )
        return ChatCompletionResult(
            content=content,
            usage=usage,
            retry_count=retries,
            model=answered_model,
            fallback_used=fallback,
        )
    except Exception:
        _emit_generation_span(
            name="chat_completion",
            model=answered_model,
            usage=LLMUsage(),
            latency_ms=(time.perf_counter() - started) * 1000,
            retry_count=_retry_bumps.get(),
        )
        raise


@_llm_retry
async def _chat_with_tools_inner(
    messages: list[dict],
    tools: list[dict],
    *,
    model: str,
    api_key: str,
    api_base: str | None,
    tool_choice: str = "auto",
) -> tuple[LLMToolResponse, str]:
    settings = get_settings()
    resolved_model = model
    try:
        response = await litellm.acompletion(
            model=resolved_model,
            messages=messages,
            api_key=api_key,
            api_base=api_base,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            tools=tools,
            tool_choice=tool_choice,
        )
        usage = _usage_from_response(response)
        message = response.choices[0].message
        raw_tool_calls = getattr(message, "tool_calls", None) or []
        if raw_tool_calls:
            tool_calls = [
                {
                    "name": tc.function.name,
                    "arguments_json": tc.function.arguments,
                }
                for tc in raw_tool_calls
            ]
            return (
                LLMToolResponse(tool_calls=tool_calls, content=None, usage=usage),
                resolved_model,
            )
        return (
            LLMToolResponse(
                tool_calls=[], content=message.content, usage=usage
            ),
            resolved_model,
        )
    except litellm.RateLimitError as e:
        retry_after = getattr(e, "retry_after", None) or 5
        await asyncio.sleep(float(retry_after))
        raise
    except litellm.Timeout:
        raise
    except WandrLLMError:
        raise
    except Exception as e:
        raise WandrLLMError(
            code="llm_unavailable",
            message=f"LLM call failed after retries: {type(e).__name__}",
        ) from e


async def chat_with_tools(
    messages: list[dict],
    tools: list[dict],
    tool_choice: str = "auto",
    model: str | None = None,
) -> LLMToolResponse:
    _retry_bumps.set(0)
    started = time.perf_counter()
    settings = get_settings()
    primary = model or settings.LLM_MODEL
    payload = {
        "messages": messages,
        "tool_choice": tool_choice,
        "tools": tools,
    }
    mode = _effective_replay_mode()
    if mode == "replay":
        chain = _replay_chain(settings, model=model, tools=True)
        document, answered = _load_replay_answer("chat_with_tools", chain, payload)
        raw_calls = document.get("tool_calls") or []
        tool_calls = [
            {
                "name": str(call["name"]),
                "arguments_json": str(call["arguments_json"]),
            }
            for call in raw_calls
        ]
        content = document.get("content")
        usage = _usage_from_fixture(document)
        fallback = answered != primary
        _record_answer(answered, usage, fallback=fallback)
        return LLMToolResponse(
            tool_calls=tool_calls,
            content=None if content is None else str(content),
            usage=usage,
            retry_count=int(document.get("retry_count") or 0),
            model=answered,
            fallback_used=fallback,
        )
    # Only tool-capable fallbacks: an entry that cannot take tools would drop the call.
    attempts = _attempts(settings, model=model, tools=True)
    answered_model = attempts[0].model
    try:
        attempt, (result, _) = await _answer_with_failover(
            attempts,
            lambda a: _chat_with_tools_inner(
                messages,
                tools,
                model=a.model,
                api_key=a.api_key,
                api_base=a.api_base,
                tool_choice=tool_choice,
            ),
        )
        answered_model = attempt.model
        fallback = not attempt.primary
        retries = _retry_bumps.get()
        result.retry_count = retries
        result.model = answered_model
        result.fallback_used = fallback
        if mode == "record":
            _write_fixture(
                _fixture_id("chat_with_tools", answered_model, payload),
                {
                    "operation": "chat_with_tools",
                    "model": answered_model,
                    "content": result.content,
                    "tool_calls": list(result.tool_calls),
                    "usage": _usage_document(result.usage),
                    "retry_count": retries,
                },
            )
        _record_answer(answered_model, result.usage, fallback=fallback)
        _emit_generation_span(
            name="chat_with_tools",
            model=answered_model,
            usage=result.usage,
            latency_ms=(time.perf_counter() - started) * 1000,
            retry_count=retries,
        )
        return result
    except Exception:
        _emit_generation_span(
            name="chat_with_tools",
            model=answered_model,
            usage=LLMUsage(),
            latency_ms=(time.perf_counter() - started) * 1000,
            retry_count=_retry_bumps.get(),
        )
        raise


@_llm_retry
async def _embed_texts_inner(
    texts: list[str],
    model: str | None = None,
) -> tuple[list[list[float]], LLMUsage, str]:
    if not texts:
        return [], LLMUsage(), (model or get_settings().PLACES_EMBEDDING_MODEL)
    settings = get_settings()
    api_key = _require_embedding_api_key(settings)
    try:
        embed_model = model or settings.PLACES_EMBEDDING_MODEL
        response = await litellm.aembedding(
            model=embed_model,
            input=texts,
            api_key=api_key,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            dimensions=settings.PLACES_EMBEDDING_DIM,
        )

        def _index(row: object) -> int:
            if isinstance(row, dict):
                return int(row["index"])
            return int(getattr(row, "index"))

        def _embedding(row: object) -> list[float]:
            raw = (
                row["embedding"] if isinstance(row, dict) else getattr(row, "embedding")
            )
            return list(raw)

        data = sorted(response.data, key=_index)
        return (
            [_embedding(row) for row in data],
            _usage_from_response(response),
            embed_model,
        )
    except litellm.RateLimitError as e:
        retry_after = getattr(e, "retry_after", None) or 5
        await asyncio.sleep(float(retry_after))
        raise
    except litellm.Timeout:
        raise
    except WandrLLMError:
        raise
    except Exception as e:
        raise WandrLLMError(
            code="llm_unavailable",
            message=f"Embedding call failed after retries: {type(e).__name__}",
        ) from e


async def embed_texts(
    texts: list[str],
    model: str | None = None,
) -> list[list[float]]:
    """Hosted embeddings via LiteLLM. Return type unchanged (list of vectors)."""
    if not texts:
        return []
    _retry_bumps.set(0)
    started = time.perf_counter()
    settings = get_settings()
    resolved_model = model or settings.PLACES_EMBEDDING_MODEL
    payload = {"texts": texts}
    mode = _effective_replay_mode()
    if mode == "replay":
        document = _load_fixture(_fixture_id("embed_texts", resolved_model, payload))
        return [list(map(float, row)) for row in document["vectors"]]
    vectors, usage, embed_model = await _embed_texts_inner(texts, model=model)
    retries = _retry_bumps.get()
    if mode == "record":
        _write_fixture(
            _fixture_id("embed_texts", embed_model, payload),
            {
                "operation": "embed_texts",
                "model": embed_model,
                "vectors": vectors,
                "usage": _usage_document(usage),
                "retry_count": retries,
            },
        )
    _emit_generation_span(
        name="embed_texts",
        model=embed_model,
        usage=usage,
        latency_ms=(time.perf_counter() - started) * 1000,
        retry_count=retries,
    )
    return vectors
