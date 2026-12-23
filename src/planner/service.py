"""PlannerService — generation runner with emit bridge + wait_for ceiling (P5.12).

HTTP SSE adapter lives in planner/router.py (P6). Happy-path may double-write
TripEvaluation (graph node + service); accepted for P5 append-only analytics.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any
from uuid import UUID

from langgraph.errors import GraphRecursionError

from src.config import get_settings
from src.core.llm.client import current_llm_calls, llm_call_ledger
from src.core.llm.cost import prices_from_settings
from src.core.observability.logging import get_logger
from src.core.observability.tracing import (
    emit_tool_spans_from_trace,
    end_generation_trace,
    start_generation_trace,
)
from src.destinations.readiness import resolve_trip_days
from src.evaluation.run_context import build_run_context
from src.planner.emit_terminals import emit_terminal_from_state
from src.planner.graph.builder import get_compiled_graph
from src.planner.graph.nodes.record_evaluation import record_evaluation
from src.planner.reasoning.budget import InvocationBudget
from src.planner.reasoning.trace import flush_reasoning_notes
from src.planner.routing_provider import get_routing_provider
from src.planner.tools.schemas import AgentPhase, ToolContext

log = get_logger()

# Bookend nodes outside the agent↔executor cycle (parse + narrative + eval).
_GRAPH_BOOKEND_STEPS = 4
# Worst-case stuck auto-advance: DISCOVER→PLAN→VALIDATE→WRAP_UP (4 phases).
_STUCK_PHASE_HOPS = 4


def _as_uuid(value: UUID | str) -> UUID:
    if isinstance(value, UUID):
        return value
    return UUID(str(value))


def _recursion_limit(settings: Any) -> int:
    """LangGraph steps needed for max tool cycles + stuck auto-advances + bookends.

    Each tool cycle is agent + tool_executor (2 steps). Default LangGraph limit (25)
    is too low when stuck auto-advances through happy-path phases.
    """
    max_tools = int(settings.PLANNER_MAX_TOOL_CALLS)
    stuck = int(settings.PLANNER_AGENT_PHASE_STUCK_LIMIT)
    return max_tools * 2 + stuck * _STUCK_PHASE_HOPS * 2 + _GRAPH_BOOKEND_STEPS


def _trace_outcome(state: dict[str, Any]) -> str:
    """Map terminal TravelState flags to a short Langfuse outcome label."""
    errors = list(state.get("errors") or [])
    if "generation_timeout" in errors:
        return "timeout"
    if "graph_recursion_limit" in errors:
        return "recursion_abort"
    if "generation_cancelled" in errors:
        return "cancelled"
    if state.get("needs_clarification"):
        return "clarification"
    if state.get("plan_complete") and not state.get("abort_triggered"):
        return "success"
    return "error"


def _generation_trace_metadata(
    settings: Any,
    state: dict[str, Any],
    *,
    destination_id: str,
    session_id: str,
    terminal_status: str,
) -> dict[str, Any]:
    """Parent-trace metadata. Run-context fields come from the same builder the
    evaluation row uses, so a trace and its row cannot disagree."""
    context = build_run_context(
        settings,
        state,
        terminal_status,
        prices_from_settings(settings),
    )
    meta: dict[str, Any] = {
        "destination_id": destination_id,
        "session_id": session_id,
        **context,
    }
    usage = state.get("token_usage")
    if isinstance(usage, dict) and usage:
        meta["token_usage"] = usage
    if "llm_retry_count" in state:
        meta["llm_retry_count"] = int(state.get("llm_retry_count") or 0)
    if "used_geo_fallback" in state:
        meta["used_geo_fallback"] = bool(state.get("used_geo_fallback"))
    if "used_osrm_fallback" in state:
        meta["used_osrm_fallback"] = bool(state.get("used_osrm_fallback"))
    return meta


def _initial_state(
    *,
    destination_id: UUID | str,
    raw_input: str,
    base_lat: float,
    base_lng: float,
    session_id: str,
        discovery_anchor: dict[str, Any] | None = None,
        search_area: dict[str, Any] | None = None,
        travel_dates: str | None = None,
        origin: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    dest = str(destination_id)
    state: dict[str, Any] = {
        "destination_id": dest,
        "raw_input": raw_input,
        "travel_dates": (travel_dates or "").strip(),
        "origin": (origin or "").strip(),
        "origin_city": None,
        "origin_iata": None,
        "start_date": None,
        "end_date": None,
        "base_lat": float(base_lat),
        "base_lng": float(base_lng),
        "session_id": session_id,
        "agent_phase": AgentPhase.DISCOVER,
        "tool_loop_count": 0,
        "pending_tool_calls": [],
        "tool_trace": [],
        "plan_complete": False,
        "needs_clarification": False,
        "clarification_question": None,
        "replan_loop_count": 0,
        "max_replan_attempts": settings.PLANNER_MAX_REPLAN_ATTEMPTS,
        "abort_triggered": False,
        "llm_retry_count": 0,
        "token_usage": {},
        "used_geo_fallback": False,
        "used_osrm_fallback": False,
        "candidate_pois": [],
        "ranked_pois": [],
        "route": [],
        "schedule": [],
        "itinerary": {},
        "errors": [],
        "warnings": [],
    }
    if discovery_anchor is not None:
        state["discovery_anchor"] = discovery_anchor
    if search_area is not None:
        state["search_area"] = search_area
    return state


async def _bind_known_destination(
    state: dict[str, Any],
    destination_id: UUID,
    days: int | None = None,
) -> None:
    """Put the chosen destination and its readiness on state before the graph runs.

    Generate is always for one destination. The agent must see that name, and
    the golden gate reads readiness_score even when the model skips the tool.
    A missing row leaves the state unchanged.
    """
    from src.core.database.session import AsyncSessionLocal
    from src.destinations.exceptions import DestinationNotFoundError
    from src.destinations.service import DestinationService

    session = AsyncSessionLocal()
    try:
        service = DestinationService(session)
        try:
            dest = await service.get_by_id(destination_id)
        except DestinationNotFoundError:
            return
        state["destination_name"] = dest.name
        readiness = await service.get_readiness(
            destination_id,
            days=resolve_trip_days(days),
        )
        state["readiness_score"] = readiness.score
    finally:
        await session.close()


class PlannerService:
    """Service-level generation runner — not an HTTP router.

    ``clock`` is monotonic seconds. Tests inject a controlled one so duration
    assertions never sleep. Production uses ``time.monotonic`` because wall-clock
    adjustments can make a duration negative or inflated.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock

    async def _record_cancelled(self, final: dict[str, Any]) -> None:
        """Write the evaluation row of a cancelled generation. Never raises.

        The task is already being cancelled, so the write is shielded: a second
        ``cancel()`` (the router issues one in its ``finally``) must not abort it.
        The write itself is bounded, so a hung database cannot stall the disconnect
        path. Cancellation still wins: the caller re-raises it afterwards.
        """
        timeout = float(get_settings().EVALUATION_CANCEL_WRITE_TIMEOUT_SECONDS)
        write = asyncio.ensure_future(
            asyncio.wait_for(record_evaluation(final), timeout=timeout)
        )
        try:
            await asyncio.shield(write)
        except asyncio.CancelledError:
            # A second cancel arrived. The bounded write keeps running to its end.
            raise
        except Exception as exc:  # noqa: BLE001 — cancel cleanup must not mask
            log.warning(
                "cancel_evaluation_write_failed",
                error_type=type(exc).__name__,
                error=str(exc)[:200],
            )

    async def _run_post_terminal_reasoning(
        self,
        state: dict[str, Any],
        *,
        budget: InvocationBudget,
    ) -> dict[str, Any]:
        """Shadow or live critic after the terminal event. Never mutates itinerary."""
        settings = get_settings()
        notes: list[dict[str, Any]] = []

        if settings.REASONING_LAYER_ENABLED:
            if budget.remaining() > 0:
                from src.planner.reasoning.critic import run_critic

                findings: list[Any] = []
                vr = state.get("validation_result")
                if isinstance(vr, dict):
                    raw = vr.get("findings") or vr.get("v2_findings") or []
                    if isinstance(raw, list):
                        findings = list(raw)
                elif state.get("v2_findings"):
                    findings = list(state.get("v2_findings") or [])
                critic = await run_critic(
                    raw_input=str(state.get("raw_input") or ""),
                    search_area=state.get("search_area")
                    if isinstance(state.get("search_area"), dict)
                    else None,
                    evidence_refs=[],
                    itinerary=state.get("itinerary")
                    if isinstance(state.get("itinerary"), dict)
                    else {},
                    findings=findings,
                    budget=budget,
                    mode="live",
                )
                notes.append(
                    {
                        "name": "itinerary_critic",
                        "ok": not critic.skipped,
                        "code": critic.reason,
                        "ms": critic.ms,
                        "diagnostics": critic.as_trace_diagnostics(),
                        "usage": critic.usage,
                    }
                )
            return flush_reasoning_notes(state, notes)

        if float(settings.REASONING_SHADOW_SAMPLE_RATE) <= 0.0:
            return state

        from src.planner.reasoning.shadow import run_shadow_pass

        reasoner, critic, _ranked = await run_shadow_pass(state, budget=budget)
        if reasoner is not None:
            notes.append(
                {
                    "name": "experience_reasoner",
                    "ok": not reasoner.skipped,
                    "code": reasoner.reason,
                    "ms": reasoner.ms,
                    "diagnostics": reasoner.as_trace_diagnostics(),
                    "usage": reasoner.usage,
                }
            )
        if critic is not None:
            notes.append(
                {
                    "name": "itinerary_critic",
                    "ok": not critic.skipped,
                    "code": critic.reason,
                    "ms": critic.ms,
                    "diagnostics": critic.as_trace_diagnostics(),
                    "usage": critic.usage,
                }
            )
        return flush_reasoning_notes(state, notes)

    async def generate(
        self,
        *,
        destination_id: UUID | str,
        raw_input: str,
        base_lat: float,
        base_lng: float,
        session_id: str,
        on_event: Callable[[str, dict], None] | None = None,
        routing: Any | None = None,
        user_id: UUID | str | None = None,
        discovery_anchor: dict[str, Any] | None = None,
        search_area: dict[str, Any] | None = None,
        days: int | None = None,
        travel_dates: str | None = None,
        origin: str | None = None,
        run_id: UUID | str | None = None,
    ) -> dict[str, Any]:
        """Run one generation inside its own LLM call ledger (see ``_generate``)."""
        # The ledger scope covers the graph task and the cancel path: both run inside
        # this coroutine, so every answered call of this generation lands in it.
        with llm_call_ledger():
            return await self._generate(
                destination_id=destination_id,
                raw_input=raw_input,
                base_lat=base_lat,
                base_lng=base_lng,
                session_id=session_id,
                on_event=on_event,
                routing=routing,
                user_id=user_id,
                discovery_anchor=discovery_anchor,
                search_area=search_area,
                days=days,
                travel_dates=travel_dates,
                origin=origin,
                run_id=run_id,
            )

    async def _generate(
        self,
        *,
        destination_id: UUID | str,
        raw_input: str,
        base_lat: float,
        base_lng: float,
        session_id: str,
        on_event: Callable[[str, dict], None] | None = None,
        routing: Any | None = None,
        user_id: UUID | str | None = None,
        discovery_anchor: dict[str, Any] | None = None,
        search_area: dict[str, Any] | None = None,
        days: int | None = None,
        travel_dates: str | None = None,
        origin: str | None = None,
        run_id: UUID | str | None = None,
    ) -> dict[str, Any]:
        """Run compiled planner graph with timeout + emit checkpoints.

        ``routing`` is optional (tests inject FakeRoutingProvider); production
        uses get_routing_provider(). Writes exactly one evaluation row per
        generation: after return, timeout, recursion abort or cancellation.
        ``run_id`` is set by the router when run tracking is on; it is recorded on
        the evaluation row and the trace, and absent otherwise.

        Known gap: a cancel that lands during the initial destination lookup, before
        the graph starts, writes no row. No tokens have been spent at that point.
        """
        started = self._clock()
        settings = get_settings()
        trip_days = resolve_trip_days(days)
        dest_uuid = _as_uuid(destination_id)
        last_known_state: dict[str, Any] = {}

        def _stamp(state: dict[str, Any]) -> dict[str, Any]:
            """Measured duration, run id and answering models onto a terminal state.

            Never defaulted. The LLM ledger is read here, on every terminal path, so the
            evaluation row sees the models that actually answered.
            """
            calls = current_llm_calls()
            stamped = {
                **state,
                "generation_time_ms": max(0, int((self._clock() - started) * 1000)),
                "llm_calls": [
                    {
                        "model": call.model,
                        "prompt_tokens": call.usage.prompt_tokens,
                        "completion_tokens": call.usage.completion_tokens,
                        "total_tokens": call.usage.total_tokens,
                        "fallback": call.fallback,
                    }
                    for call in calls
                ],
                "llm_fallback_used": any(call.fallback for call in calls),
            }
            if calls:
                # The model that answered last finished the generation.
                stamped["llm_model"] = calls[-1].model
            if run_id is not None:
                stamped["run_id"] = str(run_id)
            return stamped

        def _capture_and_emit(
            event: str,
            data: dict,
            state_snapshot: dict[str, Any] | None = None,
        ) -> None:
            if state_snapshot is not None:
                last_known_state.clear()
                last_known_state.update(state_snapshot)
            if on_event:
                on_event(event, data)

        reasoning_budget = InvocationBudget()
        ctx = ToolContext(
            destination_id=dest_uuid,
            base_lat=float(base_lat),
            base_lng=float(base_lng),
            routing=routing if routing is not None else get_routing_provider(),
            db=None,
            readiness_days=trip_days,
            reasoning_notes=[],
            reasoning_budget=reasoning_budget,
        )
        initial = _initial_state(
            destination_id=dest_uuid,
            raw_input=raw_input,
            base_lat=base_lat,
            base_lng=base_lng,
            session_id=session_id,
            discovery_anchor=discovery_anchor,
            search_area=search_area,
            travel_dates=travel_dates,
            origin=origin,
        )
        await _bind_known_destination(initial, dest_uuid, days=trip_days)
        # Seed last_known so a pre-emit timeout still has destination_id for eval.
        last_known_state.update(initial)

        graph = get_compiled_graph()
        config = {
            "configurable": {
                "tool_context": ctx,
                "emit": _capture_and_emit,
            },
            "recursion_limit": _recursion_limit(settings),
        }

        start_generation_trace(
            session_id=session_id,
            user_id=str(user_id) if user_id is not None else None,
            metadata={
                "destination_id": str(dest_uuid),
            },
        )
        final: dict[str, Any] = last_known_state
        recorded = False
        try:
            already_emitted_error = False
            try:
                final = await asyncio.wait_for(
                    graph.ainvoke(initial, config=config),
                    timeout=settings.PLANNER_GENERATION_TIMEOUT_SECONDS,
                )
            except TimeoutError:
                errors = list(last_known_state.get("errors") or [])
                errors.append("generation_timeout")
                final = {
                    **last_known_state,
                    "errors": errors,
                    "abort_triggered": True,
                }
                _capture_and_emit("error", {"code": "generation_timeout"})
                already_emitted_error = True
            except GraphRecursionError:
                # Bound exceeded despite settings-derived limit — controlled abort.
                errors = list(last_known_state.get("errors") or [])
                errors.append("graph_recursion_limit")
                final = {
                    **last_known_state,
                    "errors": errors,
                    "abort_triggered": True,
                }
                _capture_and_emit("error", {"code": "graph_recursion_limit"})
                already_emitted_error = True

            # The terminal outcome is known here. Duration stops now, before the
            # post-terminal reasoning, which runs after the user already has a result.
            if isinstance(final, dict):
                final = _stamp(final)

            # Cold-path terminals (success / clarification / abort) — skip if error already emitted.
            if isinstance(final, dict):
                last_known_state.clear()
                last_known_state.update(final)
                emit_terminal_from_state(
                    final,
                    _capture_and_emit if on_event else None,
                    already_emitted_error=already_emitted_error,
                )

            # Slice 7: flush live notes, then shadow/critic outside the graph wait.
            if isinstance(final, dict):
                final = flush_reasoning_notes(final, list(ctx.reasoning_notes or []))
                if ctx.reasoning_notes is not None:
                    ctx.reasoning_notes.clear()
                try:
                    final = await self._run_post_terminal_reasoning(
                        final,
                        budget=reasoning_budget,
                    )
                except Exception:
                    # Named soft-fail: never rewrite a finished graph into timeout.
                    pass
                last_known_state.clear()
                last_known_state.update(final)

            if isinstance(final, dict):
                final = {**final, "terminal_status": _trace_outcome(final)}
            eval_update = await record_evaluation(final)
            recorded = True
            if eval_update.get("warnings"):
                warnings = list(final.get("warnings") or [])
                warnings.extend(eval_update["warnings"])
                final = {**final, "warnings": warnings}
            return final
        except asyncio.CancelledError:
            # Client disconnect (router cancels the task). Still record one row so
            # abort rate, spend and latency are not understated. A trip is never saved.
            base = final if isinstance(final, dict) else last_known_state
            errors = list(base.get("errors") or [])
            if "generation_cancelled" not in errors:
                errors.append("generation_cancelled")
            final = _stamp({**base, "errors": errors, "abort_triggered": True})
            if "generation_time_ms" in base:
                # Outcome was already timed before the cancel arrived; keep that.
                final["generation_time_ms"] = base["generation_time_ms"]
            final = {**final, "terminal_status": _trace_outcome(final)}
            if not recorded:
                await self._record_cancelled(final)
                recorded = True
            raise
        finally:
            state_for_trace = final if isinstance(final, dict) else last_known_state
            emit_tool_spans_from_trace(
                state_for_trace.get("tool_trace")
                if isinstance(state_for_trace, dict)
                else None
            )
            outcome = _trace_outcome(
                state_for_trace if isinstance(state_for_trace, dict) else {}
            )
            end_generation_trace(
                outcome=outcome,
                metadata=_generation_trace_metadata(
                    settings,
                    state_for_trace if isinstance(state_for_trace, dict) else {},
                    destination_id=str(dest_uuid),
                    session_id=session_id,
                    terminal_status=outcome,
                ),
            )
