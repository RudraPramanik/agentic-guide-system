"""OSRM and Nominatim retry policy comes from settings; defaults keep the old behavior."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from src.config import Settings, get_settings
from src.geo import geocoder, osrm


def _state(attempt: int) -> SimpleNamespace:
    return SimpleNamespace(attempt_number=attempt)


# ── Defaults are the values the clients used before they became settings ────


def test_defaults_match_the_previous_hardcoded_policy() -> None:
    fields = Settings.model_fields
    assert fields["OSRM_REQUEST_MAX_ATTEMPTS"].default == 2
    assert fields["OSRM_RETRY_WAIT_SECONDS"].default == 1.0
    assert fields["NOMINATIM_REQUEST_MAX_ATTEMPTS"].default == 3
    assert fields["NOMINATIM_RETRY_MIN_WAIT_SECONDS"].default == 1.0
    assert fields["NOMINATIM_RETRY_MAX_WAIT_SECONDS"].default == 8.0


# ── OSRM ────────────────────────────────────────────────────────────────────


def test_osrm_stops_at_the_configured_attempt(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "OSRM_REQUEST_MAX_ATTEMPTS", 3)
    assert osrm._osrm_stop(_state(2)) is False
    assert osrm._osrm_stop(_state(3)) is True


def test_osrm_always_makes_at_least_one_attempt(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "OSRM_REQUEST_MAX_ATTEMPTS", 0)
    assert osrm._osrm_stop(_state(1)) is True


def test_osrm_wait_follows_the_setting_and_is_never_negative(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "OSRM_RETRY_WAIT_SECONDS", 0.25)
    assert osrm._osrm_wait(_state(1)) == 0.25
    monkeypatch.setattr(get_settings(), "OSRM_RETRY_WAIT_SECONDS", -5)
    assert osrm._osrm_wait(_state(1)) == 0.0


@pytest.mark.asyncio
async def test_osrm_call_makes_exactly_the_configured_number_of_attempts(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "OSRM_REQUEST_MAX_ATTEMPTS", 3)
    monkeypatch.setattr(settings, "OSRM_RETRY_WAIT_SECONDS", 0.0)
    failing_get = AsyncMock(side_effect=httpx.ConnectError("refused"))

    with patch.object(httpx.AsyncClient, "get", failing_get):
        with pytest.raises(httpx.ConnectError):
            await osrm._call_osrm([(27.0, 88.0), (27.1, 88.1)])

    assert failing_get.await_count == 3


@pytest.mark.asyncio
async def test_osrm_get_route_still_falls_back_after_the_retries(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "OSRM_REQUEST_MAX_ATTEMPTS", 1)
    monkeypatch.setattr(settings, "OSRM_RETRY_WAIT_SECONDS", 0.0)

    with patch.object(
        httpx.AsyncClient, "get", AsyncMock(side_effect=httpx.ConnectError("refused"))
    ):
        result = await osrm.get_route([(27.0, 88.0), (27.1, 88.1)])

    assert result.fallback_used is True


# ── Nominatim ───────────────────────────────────────────────────────────────


def test_nominatim_stops_at_the_configured_attempt(monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "NOMINATIM_REQUEST_MAX_ATTEMPTS", 2)
    assert geocoder._nominatim_stop(_state(1)) is False
    assert geocoder._nominatim_stop(_state(2)) is True


def test_nominatim_wait_is_exponential_between_the_configured_bounds(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "NOMINATIM_RETRY_MIN_WAIT_SECONDS", 1.0)
    monkeypatch.setattr(settings, "NOMINATIM_RETRY_MAX_WAIT_SECONDS", 8.0)
    assert geocoder._nominatim_wait(_state(1)) == 1.0
    assert geocoder._nominatim_wait(_state(2)) == 2.0
    assert geocoder._nominatim_wait(_state(3)) == 4.0
    assert geocoder._nominatim_wait(_state(5)) == 8.0


def test_nominatim_wait_can_be_zero_for_ci(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "NOMINATIM_RETRY_MIN_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(settings, "NOMINATIM_RETRY_MAX_WAIT_SECONDS", 0.0)
    assert geocoder._nominatim_wait(_state(3)) == 0.0


@pytest.mark.asyncio
async def test_nominatim_fetch_makes_exactly_the_configured_number_of_attempts(
    monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "NOMINATIM_REQUEST_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(settings, "NOMINATIM_RETRY_MIN_WAIT_SECONDS", 0.0)
    monkeypatch.setattr(settings, "NOMINATIM_RETRY_MAX_WAIT_SECONDS", 0.0)
    failing_get = AsyncMock(side_effect=httpx.ConnectError("refused"))

    with patch.object(httpx.AsyncClient, "get", failing_get):
        with pytest.raises(httpx.ConnectError):
            await geocoder._fetch_nominatim("darjeeling")

    assert failing_get.await_count == 2
