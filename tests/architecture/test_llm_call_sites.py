"""Every gateway call site is declared. travel_engine does not import the helper."""

from __future__ import annotations

from dataclasses import dataclass
from tests.architecture._helpers import REPO_ROOT, SRC_ROOT

_CALLS = ("chat_completion(", "chat_with_tools(")


@dataclass(frozen=True)
class Site:
    carries_untrusted: bool
    calls: int
    reason: str


# The preferences parser is the traveler's own request, so it is declared and not wrapped.
DECLARED: dict[str, Site] = {
    "src/planner/graph/nodes/parse_preferences.py": Site(
        False, 1, "user's own request"
    ),
    "src/planner/graph/nodes/agent.py": Site(
        True, 2, "retrieved place text via build_agent_messages"
    ),
    "src/planner/graph/nodes/write_narrative.py": Site(
        True, 1, "scheduled place text"
    ),
    "src/places/service.py": Site(True, 1, "place name, category, and OSM tags"),
    "src/planner/reasoning/experience_reasoner.py": Site(
        True, 1, "candidate place text"
    ),
    "src/planner/reasoning/critic.py": Site(True, 1, "itinerary and provider text"),
    "src/evaluation/judge/judge.py": Site(True, 1, "case and itinerary text"),
}


def _is_definition(line: str) -> bool:
    stripped = line.lstrip()
    return stripped.startswith("def ") or stripped.startswith("async def ")


def _scan() -> dict[str, int]:
    found: dict[str, int] = {}
    for path in SRC_ROOT.rglob("*.py"):
        rel = path.relative_to(REPO_ROOT).as_posix()
        count = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            if _is_definition(line):
                continue
            if any(token in line for token in _CALLS):
                count += 1
        if count:
            found[rel] = count
    return found


def test_every_gateway_call_site_is_declared() -> None:
    found = _scan()
    assert set(found) == set(DECLARED)
    for path, site in DECLARED.items():
        assert found[path] == site.calls, path
        assert site.reason


def test_parse_preferences_is_the_only_trusted_site() -> None:
    trusted = [path for path, site in DECLARED.items() if not site.carries_untrusted]
    assert trusted == ["src/planner/graph/nodes/parse_preferences.py"]


def test_travel_engine_does_not_import_the_helper() -> None:
    root = SRC_ROOT / "travel_engine"
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "wrap_untrusted" not in text
        assert "llm.hygiene" not in text
        assert "core.llm" not in text
