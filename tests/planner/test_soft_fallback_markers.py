"""Silent fallbacks now leave a named marker so they can be recorded."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from src.core.exceptions import WandrLLMError
from src.core.llm.client import ChatCompletionResult, LLMUsage
from src.core.soft_fallbacks import (
    WARNING_NARRATIVE_TEMPLATE,
    WARNING_PREFERENCES_DEFAULTS,
)
from src.planner.graph.nodes.parse_preferences import parse_preferences
from src.planner.graph.nodes.write_narrative import write_narrative

_PARSE = "src.planner.graph.nodes.parse_preferences.chat_completion"
_NARRATE = "src.planner.graph.nodes.write_narrative.chat_completion"

_SCHEDULE = [
    {"day": 1, "stops": [{"place_id": "11111111-1111-1111-1111-111111111111"}]}
]


def _ok(content: str) -> ChatCompletionResult:
    return ChatCompletionResult(content=content, usage=LLMUsage(1, 1, 2), retry_count=0)


@pytest.mark.asyncio
async def test_preferences_llm_failure_marks_defaults_used() -> None:
    with patch(_PARSE, AsyncMock(side_effect=WandrLLMError("llm_unavailable", "down"))):
        update = await parse_preferences(
            {"raw_input": "3 days", "warnings": ["old"]}, {}
        )
    assert update["warnings"] == ["old", WARNING_PREFERENCES_DEFAULTS]


@pytest.mark.asyncio
async def test_preferences_unparseable_reply_marks_defaults_used() -> None:
    with patch(_PARSE, AsyncMock(return_value=_ok("not json at all"))):
        update = await parse_preferences({"raw_input": "3 days"}, {})
    assert update["warnings"] == [WARNING_PREFERENCES_DEFAULTS]


@pytest.mark.asyncio
async def test_preferences_success_adds_no_marker() -> None:
    reply = json.dumps({"days": 2, "budget": "mid", "interests": ["food"]})
    with patch(_PARSE, AsyncMock(return_value=_ok(reply))):
        update = await parse_preferences({"raw_input": "2 days food"}, {})
    assert "warnings" not in update


@pytest.mark.asyncio
async def test_narrative_llm_failure_marks_template_used() -> None:
    state = {"schedule": _SCHEDULE, "destination_name": "Darjeeling", "warnings": ["w"]}
    with patch(_NARRATE, AsyncMock(side_effect=WandrLLMError("llm_unavailable", "x"))):
        update = await write_narrative(state)
    assert update["warnings"] == ["w", WARNING_NARRATIVE_TEMPLATE]
    assert update["itinerary"]["days"]


@pytest.mark.asyncio
async def test_narrative_unparseable_reply_marks_template_used() -> None:
    state = {"schedule": _SCHEDULE, "destination_name": "Darjeeling"}
    with patch(_NARRATE, AsyncMock(return_value=_ok("nope"))):
        update = await write_narrative(state)
    assert update["warnings"] == [WARNING_NARRATIVE_TEMPLATE]


@pytest.mark.asyncio
async def test_narrative_success_adds_no_marker() -> None:
    reply = json.dumps({"days": [{"day": 1, "title": "T", "narrative": "N"}]})
    state = {"schedule": _SCHEDULE, "destination_name": "Darjeeling"}
    with patch(_NARRATE, AsyncMock(return_value=_ok(reply))):
        update = await write_narrative(state)
    assert "warnings" not in update


@pytest.mark.asyncio
async def test_marker_is_not_duplicated() -> None:
    state = {
        "schedule": _SCHEDULE,
        "destination_name": "D",
        "warnings": [WARNING_NARRATIVE_TEMPLATE],
    }
    with patch(_NARRATE, AsyncMock(side_effect=WandrLLMError("llm_unavailable", "x"))):
        update = await write_narrative(state)
    assert update["warnings"] == [WARNING_NARRATIVE_TEMPLATE]
