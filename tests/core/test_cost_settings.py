"""Settings contract for prices and the daily cap: empty is unset, 0 is a value."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from src.config import Settings

_REQUIRED = {
    "SECRET_KEY": "x",
    "DATABASE_URL": "postgresql+asyncpg://u:p@localhost/db",
    "NOMINATIM_USER_AGENT": "test-agent",
}


def _settings(**overrides) -> Settings:
    return Settings(_env_file=None, **{**_REQUIRED, **overrides})


def test_prices_default_to_unset() -> None:
    s = _settings()
    assert s.LLM_PRICE_INPUT_PER_MILLION is None
    assert s.LLM_PRICE_OUTPUT_PER_MILLION is None
    assert s.DAILY_SPEND_CAP is None
    assert s.DAILY_SPEND_CAP_ENABLED is False


def test_empty_env_value_is_unset_not_an_error(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PRICE_INPUT_PER_MILLION", "")
    monkeypatch.setenv("LLM_PRICE_OUTPUT_PER_MILLION", "  ")
    monkeypatch.setenv("DAILY_SPEND_CAP", "")
    s = _settings()
    assert s.LLM_PRICE_INPUT_PER_MILLION is None
    assert s.LLM_PRICE_OUTPUT_PER_MILLION is None
    assert s.DAILY_SPEND_CAP is None


def test_zero_price_is_a_deliberate_value() -> None:
    s = _settings(LLM_PRICE_INPUT_PER_MILLION="0", LLM_PRICE_OUTPUT_PER_MILLION="0")
    assert s.LLM_PRICE_INPUT_PER_MILLION == Decimal("0")
    assert s.LLM_PRICE_INPUT_PER_MILLION is not None


def test_prices_parse_as_decimal() -> None:
    s = _settings(LLM_PRICE_INPUT_PER_MILLION="0.15")
    assert s.LLM_PRICE_INPUT_PER_MILLION == Decimal("0.15")


def test_negative_price_is_rejected() -> None:
    with pytest.raises(ValidationError):
        _settings(LLM_PRICE_INPUT_PER_MILLION="-1")


@pytest.mark.parametrize("bad", ["0", "-5"])
def test_non_positive_cap_is_rejected(bad) -> None:
    with pytest.raises(ValidationError):
        _settings(DAILY_SPEND_CAP=bad)


def test_cancel_write_timeout_has_a_bounded_default() -> None:
    assert _settings().EVALUATION_CANCEL_WRITE_TIMEOUT_SECONDS > 0
