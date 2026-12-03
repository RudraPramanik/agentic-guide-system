"""Compact agent messages for chat_with_tools (P5.7)."""

from __future__ import annotations

import json
from typing import Any

from src.config import get_settings
from src.core.llm.hygiene import wrap_untrusted
from src.planner.graph.state import TravelState
from src.planner.tools.orchestration import choose_replan_tool
from src.planner.tools.schemas import PHASE_TOOLS, AgentPhase

_TOOL_TRACE_LIMIT = 5


def _as_phase(value: Any) -> AgentPhase:
    if isinstance(value, AgentPhase):
        return value
    if isinstance(value, str):
        try:
            return AgentPhase(value)
        except ValueError:
            pass
    return AgentPhase.DISCOVER


def _drop_reasons(route: Any) -> list[str]:
    if not isinstance(route, list):
        return []
    reasons: list[str] = []
    for day in route:
        if not isinstance(day, dict):
            continue
        for stop in day.get("dropped_stops") or []:
            if isinstance(stop, dict):
                reason = stop.get("reason")
                if reason:
                    reasons.append(str(reason))
    return reasons


def _has_dropped_stops(route: Any) -> bool:
    if not isinstance(route, list):
        return False
    for day in route:
        if not isinstance(day, dict):
            continue
        dropped = day.get("dropped_stops") or []
        if dropped:
            return True
    return False


def _validation_errors(state: dict[str, Any]) -> list[str]:
    errors = state.get("errors") or []
    if isinstance(errors, list) and errors:
        return [str(e) for e in errors[-5:]]
    result = state.get("validation_result")
    if isinstance(result, dict):
        vr_errors = result.get("errors") or []
        if isinstance(vr_errors, list):
            return [str(e) for e in vr_errors[-5:]]
    return []


def _format_tool_trace(entries: list[Any]) -> str:
    if not entries:
        return "(none)"
    lines: list[str] = []
    for entry in entries[-_TOOL_TRACE_LIMIT:]:
        if isinstance(entry, dict):
            name = entry.get("name", "?")
            ok = entry.get("ok")
            code = entry.get("code")
            ms = entry.get("ms")
            lines.append(f"- {name} ok={ok} code={code} ms={ms}")
        else:
            lines.append(f"- {entry}")
    return "\n".join(lines)


def _place_rows(items: Any) -> list[dict[str, Any]]:
    """Name, summary, and tags only. Coordinates and order stay out of the prompt."""
    if not isinstance(items, list):
        return []
    rows: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        tags = item.get("enriched_tags")
        if tags is None:
            tags = item.get("tags") or []
        rows.append(
            {
                "name": str(item.get("name") or ""),
                "summary": str(item.get("summary") or item.get("description") or ""),
                "tags": list(tags) if isinstance(tags, list) else [],
            }
        )
    # Retrieval rank can swap tied places between runs. The prompt is data, so
    # the same names must hash to the same replay fixture.
    rows.sort(key=lambda row: (row["name"], row["summary"], json.dumps(row["tags"], default=str)))
    return rows


def _retrieved_block(data: dict[str, Any]) -> str:
    ranked = _place_rows(data.get("ranked_pois"))
    candidates = _place_rows(data.get("candidate_pois"))
    payload = {
        "destination_name": str(data.get("destination_name") or ""),
        "places": ranked or candidates,
    }
    return wrap_untrusted(json.dumps(payload, default=str))


def build_agent_messages(state: TravelState | dict[str, Any]) -> list[dict]:
    """Build system (+ optional user) messages for the tool-loop agent."""
    data: dict[str, Any] = dict(state) if state is not None else {}
    phase = _as_phase(data.get("agent_phase"))
    allowed = PHASE_TOOLS.get(phase, [])
    days = data.get("days")
    interests = data.get("interests") or []
    candidates = data.get("candidate_pois") or []
    ranked = data.get("ranked_pois") or []
    route = data.get("route") or []
    dropped = _has_dropped_stops(route)
    tool_trace = data.get("tool_trace") or []

    destination_name = str(data.get("destination_name") or "").strip()
    destination_line = (
        "Destination is already chosen. Do not ask which destination, city, or region. "
        "The destination name is in the data block."
        if destination_name
        else "Destination is already chosen for this run. Do not ask which destination."
    )
    lines = [
        "You are a trip planner tool-using agent.",
        destination_line,
        f"Current phase: {phase.value}.",
        f"Allowed tools for this phase only: {', '.join(allowed)}.",
        "Hard rules: never invent places, place IDs, coordinates, times, or stop order.",
        "Call tools to act; do not invent tool names outside the allowed list.",
        "When readiness_score is missing, call check_readiness before search_places.",
        (
            "State summary: "
            f"days={days if days is not None else 'unknown'}, "
            f"interests={list(interests)}, "
            f"candidate_pois={len(candidates) if isinstance(candidates, list) else 0}, "
            f"ranked_pois={len(ranked) if isinstance(ranked, list) else 0}, "
            f"validation_errors={_validation_errors(data)}, "
            f"any_day_has_dropped_stops={dropped}."
        ),
        f"Recent tool_trace (last {_TOOL_TRACE_LIMIT}):\n{_format_tool_trace(list(tool_trace) if isinstance(tool_trace, list) else [])}",
    ]
    engine_v2 = bool(get_settings().TRAVEL_ENGINE_V2_ENABLED)
    mapped: str | None = None
    if phase == AgentPhase.REPLAN and engine_v2:
        mapped = choose_replan_tool(data.get("v2_findings"))
        if mapped:
            lines.append(
                f"REPLAN guidance: call {mapped}. Do not call a different repair."
            )
        reasons = _drop_reasons(route)
        if reasons:
            lines.append("Dropped stop reasons: " + ", ".join(reasons) + ".")
    if phase == AgentPhase.REPLAN and dropped and not (engine_v2 and mapped):
        lines.append(
            "REPLAN guidance: dropped_stops are present — prefer expand_poi_search "
            "over drop_weakest_stop."
        )

    lines.append(_retrieved_block(data))
    messages: list[dict] = [{"role": "system", "content": "\n".join(lines)}]
    raw_input = data.get("raw_input")
    if raw_input:
        messages.append({"role": "user", "content": str(raw_input)})
    return messages
