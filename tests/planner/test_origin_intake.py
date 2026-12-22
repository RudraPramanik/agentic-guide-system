"""Typed origin is matched locally during preference parse."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from src.core.llm.client import ChatCompletionResult, LLMUsage
from src.planner.graph.nodes.parse_preferences import parse_preferences

_PARSE = "src.planner.graph.nodes.parse_preferences.chat_completion"


def _ok(content: str) -> ChatCompletionResult:
    return ChatCompletionResult(content=content, usage=LLMUsage(1, 1, 2), retry_count=0)


@pytest.mark.asyncio
async def test_dhaka_origin_is_stored_on_parse() -> None:
    reply = json.dumps({"days": 3, "budget": "mid", "interests": ["food"]})
    with patch(_PARSE, AsyncMock(return_value=_ok(reply))):
        update = await parse_preferences(
            {"raw_input": "3 days", "origin": "Dhaka"}, {}
        )
    assert update["origin_iata"] == "DAC"
    assert update["origin_city"] == "Dhaka"
    assert update.get("needs_clarification") is not True


@pytest.mark.asyncio
async def test_unreadable_origin_asks_for_clarification() -> None:
    reply = json.dumps({"days": 3, "budget": "mid", "interests": ["food"]})
    with patch(_PARSE, AsyncMock(return_value=_ok(reply))):
        update = await parse_preferences(
            {"raw_input": "3 days", "origin": "not a real origin xyz"}, {}
        )
    assert update["needs_clarification"] is True
    assert update["origin_iata"] is None
