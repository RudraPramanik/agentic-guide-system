"""Fault-injection fixtures for the resilience drills.

A fault points one dependency endpoint at a closed local port. It applies to this
test process only: settings are overridden on the cached ``Settings`` object and the
cache is cleared again on teardown, so nothing leaks to the next test. No fixture
here reads or writes ``.env``.
"""

from __future__ import annotations

import socket
from collections.abc import Callable, Iterator

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

import src.core.database.session as session_module
import src.search.client as search_client
from src.config import get_settings
from src.planner.graph import builder
from tests.resilience.harness import baseline_settings


def closed_local_port() -> int:
    """A local TCP port with nothing listening.

    Binds an ephemeral socket, reads the port the OS chose, then closes it. Nothing
    rebinds it during the test, so connecting to it is refused.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def closed_local_url() -> str:
    return f"http://127.0.0.1:{closed_local_port()}"


@pytest.fixture
def closed_url() -> str:
    """An HTTP base URL that refuses connections."""
    return closed_local_url()


@pytest.fixture
def override_settings(monkeypatch) -> Iterator[Callable[..., object]]:
    """Apply settings overrides for one test.

    Usage: ``override_settings(LLM_API_BASE=closed_url, LLM_MAX_RETRIES=0)``.
    The cache is cleared before applying and again on teardown.
    """
    get_settings.cache_clear()

    def apply(**values: object) -> object:
        settings = get_settings()
        for name, value in values.items():
            if not hasattr(settings, name):
                raise AttributeError(f"unknown setting: {name}")
            monkeypatch.setattr(settings, name, value)
        return settings

    yield apply
    get_settings.cache_clear()


@pytest.fixture
def real_sessions(test_engine, monkeypatch):
    """Bind the process session factory to the test engine.

    The planner opens its own sessions (readiness, search, evaluation write). Binding the
    factory makes them see the committed drill data and write to the same test database.
    """
    factory = async_sessionmaker(
        test_engine,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )
    monkeypatch.setattr(session_module, "_session_factory", factory)
    return factory


@pytest.fixture
def qdrant_state(monkeypatch) -> Callable[[bool], None]:
    """Set whether the app believes Qdrant is up. Always starts with no cached client.

    ``qdrant_state(True)`` makes search call the real client, which a drill can point at
    a closed port. ``qdrant_state(False)`` is the default: search falls back to the geo
    query without any network call.
    """

    def apply(available: bool) -> None:
        monkeypatch.setattr(search_client, "_client", None)
        monkeypatch.setattr(search_client, "_qdrant_available", available)

    apply(False)
    return apply


@pytest.fixture
def fresh_graph() -> Iterator[None]:
    """Start and end each drill without a cached compiled graph.

    LangGraph binds node callables when the graph is compiled. A graph compiled by an
    earlier test that patched a node (a scripted LLM, say) would otherwise keep that
    stand-in and make this drill exercise it instead of the real node.
    """
    builder._compiled = None
    yield
    builder._compiled = None


@pytest.fixture
def drill(
    real_sessions, override_settings, qdrant_state, fresh_graph
) -> Callable[..., object]:
    """Apply the drill baseline settings plus overrides. Qdrant defaults to unavailable."""

    def apply(**overrides: object) -> object:
        return override_settings(**baseline_settings(**overrides))

    return apply