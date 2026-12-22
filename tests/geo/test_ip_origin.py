"""IP origin lookup stays fail-soft and skips unusable addresses."""

from __future__ import annotations

import pytest

from src.geo.ip_origin import is_unusable_ip, resolve_ip_origin


def test_loopback_and_private_are_unusable() -> None:
    assert is_unusable_ip("127.0.0.1")
    assert is_unusable_ip("10.0.0.8")
    assert is_unusable_ip("unknown")
    assert not is_unusable_ip("8.8.8.8")


@pytest.mark.asyncio
async def test_resolve_skips_loopback_without_http(monkeypatch) -> None:
    called = {"n": 0}

    async def _boom(url: str) -> dict:
        called["n"] += 1
        raise AssertionError(url)

    monkeypatch.setattr("src.geo.ip_origin._get_json", _boom)
    assert await resolve_ip_origin("127.0.0.1") is None
    assert called["n"] == 0
