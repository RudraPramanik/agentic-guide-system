"""The preferences node must receive the graph config, so it can emit ``preferences_done``.

LangGraph injects ``config`` only when the parameter is annotated as plain
``RunnableConfig``. An Optional annotation is silently skipped, the node gets no config,
and the event (and the token usage it snapshots) is lost. This runs the real node inside
a real LangGraph graph, which a direct call to the function cannot prove.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from langgraph.graph import END, START, StateGraph

from src.core.llm.client import ChatCompletionResult, LLMUsage
from src.planner.graph.nodes.parse_preferences import parse_preferences

_PARSE = "src.planner.graph.nodes.parse_preferences.chat_completion"


@pytest.mark.asyncio
async def test_node_run_by_langgraph_emits_preferences_done_with_a_state_snapshot() -> None:
    reply = json.dumps({"days": 2, "budget": "mid", "interests": ["food"]})
    result = ChatCompletionResult(content=reply, usage=LLMUsage(10, 5, 15), retry_count=0)
    emitted: list[tuple[str, dict[str, Any]]] = []

    def emit(event: str, data: dict, state_snapshot: dict[str, Any] | None = None) -> None:
        emitted.append((event, state_snapshot or {}))

    graph = StateGraph(dict)
    graph.add_node("parse_preferences", parse_preferences)
    graph.add_edge(START, "parse_preferences")
    graph.add_edge("parse_preferences", END)

    with patch(_PARSE, AsyncMock(return_value=result)):
        await graph.compile().ainvoke(
            {"raw_input": "2 days food"},
            config={"configurable": {"emit": emit}},
        )

    assert [event for event, _snapshot in emitted] == ["preferences_done"]
    snapshot = emitted[0][1]
    assert snapshot["token_usage"]["total_tokens"] == 15
    assert snapshot["token_usage"]["call_count"] == 1
