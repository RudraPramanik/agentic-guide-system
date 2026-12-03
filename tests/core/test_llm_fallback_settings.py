"""Fallback settings contract: parsing, validation, startup log, no secret in errors."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from src.config import FallbackModel, Settings, get_settings
from src.core.llm.client import log_fallback_configuration

_REQUIRED = {
    "SECRET_KEY": "x",
    "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
    "NOMINATIM_USER_AGENT": "test-agent",
}

SECRET = "gsk_SECRET_VALUE_DO_NOT_LEAK"


_FALLBACK_ENV_NAMES = (
    "LLM_FALLBACK_MODELS",
    "GROQ_API_KEY",
    "XAI_API_KEY",
    "TOKEN_HARBOR_KEY",
    "GEMINI_API_KEY",
)


@pytest.fixture(autouse=True)
def _isolate_fallback_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # Settings(_env_file=None) still reads the process environment, and the
    # deepeval pytest plugin copies the local .env into it at session start.
    # These tests assert defaults, so clear the fallback keys for each test.
    for name in _FALLBACK_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def _settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **{**_REQUIRED, **overrides})


def _entry(**fields: Any) -> dict[str, Any]:
    return {"model": "groq/llama-x", "api_key_setting": "GROQ_API_KEY", **fields}


# 1.1 / 1.3 Parsing: JSON list from the environment, Groq key setting.


def test_fallback_list_defaults_to_empty() -> None:
    assert _settings().LLM_FALLBACK_MODELS == []


def test_fallback_list_parses_from_a_json_string() -> None:
    raw = json.dumps(
        [
            _entry(supports_tools=True, api_base="https://groq.example/v1"),
            {"model": "gemini/gemini-x", "api_key_setting": "GEMINI_API_KEY"},
        ]
    )
    s = _settings(LLM_FALLBACK_MODELS=raw)
    assert [e.model for e in s.LLM_FALLBACK_MODELS] == [
        "groq/llama-x",
        "gemini/gemini-x",
    ]
    assert s.LLM_FALLBACK_MODELS[0].supports_tools is True
    assert s.LLM_FALLBACK_MODELS[0].api_base == "https://groq.example/v1"
    assert s.LLM_FALLBACK_MODELS[1].supports_tools is False


def test_empty_fallback_env_value_means_no_fallbacks() -> None:
    assert _settings(LLM_FALLBACK_MODELS="   ").LLM_FALLBACK_MODELS == []


def test_groq_key_setting_exists_and_defaults_empty() -> None:
    assert _settings().GROQ_API_KEY == ""


def test_prices_parse_and_must_be_set_together() -> None:
    s = _settings(
        LLM_FALLBACK_MODELS=json.dumps(
            [
                _entry(
                    input_price_per_million="0.05",
                    output_price_per_million="0.08",
                )
            ]
        )
    )
    entry = s.LLM_FALLBACK_MODELS[0]
    assert entry.input_price_per_million == Decimal("0.05")
    assert entry.output_price_per_million == Decimal("0.08")


# 1.2 / 4.8 Malformed entries stop startup.


@pytest.mark.parametrize(
    "bad_entry",
    [
        _entry(model="no-provider-prefix"),
        _entry(api_key_setting="GROQ_TOKEN"),
        _entry(api_key_setting="NOT_A_REAL_KEY"),
        _entry(api_key_setting="DATABASE_URL"),
        _entry(input_price_per_million="0.1"),
        _entry(input_price_per_million="-1", output_price_per_million="1"),
        _entry(model=""),
        _entry(unknown_field="x"),
    ],
    ids=[
        "no-provider-prefix",
        "key-setting-not-a-key-name",
        "key-setting-unknown",
        "key-setting-not-a-key-field",
        "one-price-only",
        "negative-price",
        "empty-model",
        "extra-field",
    ],
)
def test_malformed_entry_fails_validation(bad_entry: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _settings(LLM_FALLBACK_MODELS=json.dumps([bad_entry]))


def test_fallback_list_must_be_a_json_list() -> None:
    with pytest.raises(ValidationError):
        _settings(LLM_FALLBACK_MODELS="{not a list")


def test_fallback_model_rejects_a_key_field_so_a_key_cannot_live_in_the_list() -> None:
    with pytest.raises(ValidationError):
        FallbackModel(
            model="groq/llama-x",
            api_key_setting="GROQ_API_KEY",
            api_key=SECRET,  # type: ignore[call-arg]
        )


@pytest.fixture
def clean_settings_cache(monkeypatch):
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def _required_env(monkeypatch) -> None:
    monkeypatch.setenv("SECRET_KEY", "x")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/db")
    monkeypatch.setenv("NOMINATIM_USER_AGENT", "test-agent")


@pytest.mark.parametrize(
    "bad_fallbacks",
    [
        json.dumps([_entry(api_key=SECRET)]),
        json.dumps(
            [_entry(model="bad-route", api_key_setting="GROQ_API_KEY", note=SECRET)]
        ),
        "[" + SECRET,
    ],
    ids=["extra-key-field", "bad-route-with-secret-next-to-it", "not-json-with-secret"],
)
def test_startup_error_for_a_bad_entry_never_echoes_the_value(
    clean_settings_cache, bad_fallbacks: str
) -> None:
    monkeypatch = clean_settings_cache
    _required_env(monkeypatch)
    monkeypatch.setenv("LLM_FALLBACK_MODELS", bad_fallbacks)
    monkeypatch.setenv("GROQ_API_KEY", SECRET)

    with pytest.raises(RuntimeError) as exc_info:
        get_settings()

    message = str(exc_info.value)
    assert "cannot start" in message
    assert SECRET not in message
    assert "LLM_FALLBACK_MODELS" in message
    assert exc_info.value.__suppress_context__ is True


# 1.5 / 4.7 Startup log names each entry and whether it is enabled, never a key value.


class _RecordingLogger:
    def __init__(self) -> None:
        self.events: list[tuple[str, str, dict[str, Any]]] = []

    def info(self, event: str, **kwargs: Any) -> None:
        self.events.append(("info", event, kwargs))

    def warning(self, event: str, **kwargs: Any) -> None:
        self.events.append(("warning", event, kwargs))


def test_startup_log_names_disabled_and_enabled_entries_without_key_values() -> None:
    s = _settings(
        LLM_FALLBACK_MODELS=json.dumps(
            [
                _entry(supports_tools=True),
                {"model": "gemini/gemini-x", "api_key_setting": "GEMINI_API_KEY"},
            ]
        ),
        GROQ_API_KEY="",
        GEMINI_API_KEY=SECRET,
    )
    logger = _RecordingLogger()

    log_fallback_configuration(s, logger)

    assert len(logger.events) == 2
    level_disabled, name_disabled, data_disabled = (
        logger.events[0][0],
        logger.events[0][1],
        logger.events[0][2],
    )
    assert level_disabled == "warning"
    assert name_disabled == "llm_fallback_disabled"
    assert data_disabled == {
        "model": "groq/llama-x",
        "key_setting": "GROQ_API_KEY",
        "reason": "key_empty",
    }
    level_enabled, name_enabled, data_enabled = logger.events[1]
    assert level_enabled == "info"
    assert name_enabled == "llm_fallback_enabled"
    assert data_enabled["key_setting"] == "GEMINI_API_KEY"

    rendered = repr(logger.events)
    assert SECRET not in rendered


def test_startup_log_is_silent_without_fallbacks() -> None:
    logger = _RecordingLogger()
    log_fallback_configuration(_settings(), logger)
    assert logger.events == []
