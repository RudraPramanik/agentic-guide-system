"""Run context — the facts needed to partition measurements. Pure, no I/O.

One builder feeds both the persisted evaluation row and the Langfuse trace metadata,
so the two cannot disagree. A value with no real source is omitted. It is never
replaced with a made-up default.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from src.core.llm.cost import LLMPrices, compute_cost
from src.core.soft_fallbacks import SOFT_FALLBACK_STATE_FLAGS, SOFT_FALLBACK_WARNINGS

# Flags recorded for every generation. Order is stable for readable diffs.
FLAG_NAMES: tuple[str, ...] = (
    "LOCATION_V2_ENABLED",
    "TRAVEL_ENGINE_V2_ENABLED",
    "VALIDATOR_V2_ENFORCE",
    "READINESS_V2_ENABLED",
    "CANONICAL_TRIP_V2_ENABLED",
    "REASONING_LAYER_ENABLED",
    "LODGING_V1_ENABLED",
    "MEDIA_ENRICH_ENABLED",
    "RUN_TRACKING_ENABLED",
)


def settings_bool(settings: Any, name: str) -> bool:
    """Read a bool setting; non-bool stand-ins (e.g. MagicMock) count as False."""
    value = getattr(settings, name, False)
    return value if isinstance(value, bool) else False


def finding_codes(state: dict[str, Any]) -> list[str]:
    """Validator finding codes when present. Never invented."""
    raw: list[Any] = []
    vr = state.get("validation_result")
    if isinstance(vr, dict):
        candidate = vr.get("findings") or vr.get("v2_findings") or []
        if isinstance(candidate, list):
            raw = candidate
    elif state.get("v2_findings"):
        candidate = state.get("v2_findings") or []
        if isinstance(candidate, list):
            raw = candidate
    codes: list[str] = []
    for item in raw:
        if isinstance(item, dict) and item.get("code"):
            codes.append(str(item["code"]))
        elif getattr(item, "code", None):
            codes.append(str(item.code))
    return codes


def resolved_model(settings: Any, state: dict[str, Any]) -> str:
    """The model route used, as stored on the evaluation row."""
    return str(state.get("llm_model") or getattr(settings, "LLM_MODEL", "") or "")


def provider_from_model(model: str) -> str | None:
    """The segment before the first ``/`` of a LiteLLM route. None when absent."""
    head, sep, _rest = model.partition("/")
    if not sep or not head.strip():
        return None
    return head.strip()


def soft_fallback_reasons(state: dict[str, Any]) -> list[str]:
    """Named soft fallbacks that occurred, de-duplicated, in a stable order."""
    reasons: list[str] = []
    for warning in state.get("warnings") or []:
        reason = SOFT_FALLBACK_WARNINGS.get(str(warning))
        if reason and reason not in reasons:
            reasons.append(reason)
    for flag, reason in SOFT_FALLBACK_STATE_FLAGS.items():
        if state.get(flag) is True and reason not in reasons:
            reasons.append(reason)
    return reasons


def call_price(
    settings: Any, model: str, primary: LLMPrices | None
) -> LLMPrices | None:
    """Price of one answered call, by the model that answered it.

    The primary model and any model that is not a configured fallback use the primary
    price, as before. A configured fallback uses its own prices, and with none set it is
    unpriced. A fallback is never priced with the primary's rates.
    """
    primary_model = getattr(settings, "LLM_MODEL", "")
    if model == primary_model:
        return primary
    for entry in getattr(settings, "LLM_FALLBACK_MODELS", None) or ():
        if entry.model == model:
            if (
                entry.input_price_per_million is None
                or entry.output_price_per_million is None
            ):
                return None
            return LLMPrices(
                input_per_million=entry.input_price_per_million,
                output_per_million=entry.output_price_per_million,
            )
    return primary


def generation_cost(
    settings: Any,
    state: dict[str, Any],
    price: LLMPrices | None,
) -> tuple[Decimal | None, list[str]]:
    """(cost, unpriced_models) for one generation.

    With a per-call ledger (``llm_calls``) each model's usage is priced by its own
    prices, and any unpriced model makes the whole cost unknown (None), so the spend
    cap counts it as unpriced. Without a ledger the single-price path is used as before.
    """
    calls = state.get("llm_calls")
    if not isinstance(calls, list) or not calls:
        return compute_cost(state.get("token_usage"), price), []
    by_model: dict[str, dict[str, int]] = {}
    for call in calls:
        if not isinstance(call, dict):
            continue
        model = str(call.get("model") or "")
        bucket = by_model.setdefault(
            model,
            {
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "total_tokens": 0,
                "call_count": 0,
            },
        )
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            bucket[key] += int(call.get(key) or 0)
        bucket["call_count"] += 1
    total = Decimal(0)
    unpriced: list[str] = []
    for model, usage in by_model.items():
        cost = compute_cost(usage, call_price(settings, model, price))
        if cost is None:
            unpriced.append(model)
        else:
            total += cost
    if unpriced:
        return None, sorted(unpriced)
    return total, []


def build_run_context(
    settings: Any,
    state: dict[str, Any],
    terminal_status: str | None,
    price: LLMPrices | None,
) -> dict[str, Any]:
    """Build the run context for one generation from settings and final state.

    ``terminal_status`` is known only to the caller that ran the generation. A caller
    that does not know it passes None and the key is omitted rather than invented.
    """
    context: dict[str, Any] = {
        "flags_in_effect": {name: settings_bool(settings, name) for name in FLAG_NAMES},
        "validator_finding_codes": finding_codes(state),
        "soft_fallbacks": soft_fallback_reasons(state),
    }
    if terminal_status:
        context["terminal_status"] = terminal_status

    routing = getattr(settings, "ROUTING_BACKEND", "")
    if isinstance(routing, str) and routing:
        context["routing_mode"] = routing

    if state.get("run_id"):
        context["run_id"] = str(state["run_id"])

    search_area = state.get("search_area")
    if isinstance(search_area, dict) and search_area.get("strategy"):
        context["location_strategy"] = str(search_area["strategy"])

    model = resolved_model(settings, state)
    if model:
        context["model"] = model
        provider = provider_from_model(model)
        if provider:
            context["provider"] = provider

    if price is not None:
        context["price_basis"] = price.as_basis()
    cost, unpriced = generation_cost(settings, state, price)
    if cost is not None:
        context["llm_cost_estimate"] = str(cost)
    if unpriced:
        context["llm_unpriced_models"] = unpriced
    fallback_basis = _fallback_price_basis(settings, state, price)
    if fallback_basis:
        context["price_basis_by_model"] = fallback_basis

    return context


def _fallback_price_basis(
    settings: Any, state: dict[str, Any], primary: LLMPrices | None
) -> dict[str, dict[str, str]]:
    """Prices used for each fallback model that answered, so a later change cannot
    rewrite what a row was computed from."""
    calls = state.get("llm_calls")
    if not isinstance(calls, list):
        return {}
    basis: dict[str, dict[str, str]] = {}
    for call in calls:
        if not isinstance(call, dict) or not call.get("fallback"):
            continue
        model = str(call.get("model") or "")
        priced = call_price(settings, model, primary)
        if model and priced is not None and model not in basis:
            basis[model] = priced.as_basis()
    return basis
