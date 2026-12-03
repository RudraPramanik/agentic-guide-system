"""Production posture: production without Redis logs and continues; strict fails."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.core.posture import (
    FAULT_PROCESS_LOCAL_STATE,
    PRODUCTION_ENVIRONMENT,
    enforce_posture,
    evaluate_posture,
)


def _settings(**overrides: object) -> SimpleNamespace:
    base = {
        "ENVIRONMENT": PRODUCTION_ENVIRONMENT,
        "REDIS_URL": "",
        "PRODUCTION_REQUIRE_SHARED_STATE": False,
    }
    return SimpleNamespace(**{**base, **overrides})


def test_production_without_redis_reports_a_non_fatal_fault() -> None:
    faults = evaluate_posture(_settings())

    assert [f.code for f in faults] == [FAULT_PROCESS_LOCAL_STATE]
    assert faults[0].fatal is False


def test_production_without_redis_logs_and_continues() -> None:
    log = MagicMock()

    enforce_posture(_settings(), log)  # must not raise

    log.error.assert_called_once()
    assert log.error.call_args.args[0] == "posture_fault"
    assert log.error.call_args.kwargs["code"] == FAULT_PROCESS_LOCAL_STATE
    assert log.error.call_args.kwargs["fatal"] is False


def test_strict_mode_fails_startup_in_the_same_posture() -> None:
    log = MagicMock()

    with pytest.raises(RuntimeError, match="production posture check failed"):
        enforce_posture(_settings(PRODUCTION_REQUIRE_SHARED_STATE=True), log)

    assert log.error.call_args.kwargs["fatal"] is True


def test_strict_error_names_the_way_out() -> None:
    with pytest.raises(RuntimeError) as exc:
        enforce_posture(_settings(PRODUCTION_REQUIRE_SHARED_STATE=True), MagicMock())

    assert "REDIS_URL" in str(exc.value)
    assert "PRODUCTION_REQUIRE_SHARED_STATE" in str(exc.value)


@pytest.mark.parametrize("environment", ["development", "staging", "test"])
def test_non_production_without_redis_is_silent(environment: str) -> None:
    log = MagicMock()

    assert evaluate_posture(_settings(ENVIRONMENT=environment)) == []
    enforce_posture(_settings(ENVIRONMENT=environment), log)

    log.error.assert_not_called()


def test_non_production_is_silent_even_in_strict_mode() -> None:
    settings = _settings(ENVIRONMENT="development", PRODUCTION_REQUIRE_SHARED_STATE=True)

    assert evaluate_posture(settings) == []


def test_production_with_redis_is_clean_even_in_strict_mode() -> None:
    settings = _settings(
        REDIS_URL="redis://cache:6379/0",
        PRODUCTION_REQUIRE_SHARED_STATE=True,
    )
    log = MagicMock()

    assert evaluate_posture(settings) == []
    enforce_posture(settings, log)

    log.error.assert_not_called()

