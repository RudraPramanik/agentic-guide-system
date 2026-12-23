"""Planner result cache — MVP key + CacheBackend get/set + cache-hit replay."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from typing import Any

import structlog

from src.config import get_settings
from src.core.cache import get_cache_backend
from src.planner.schemas import PlanRequest

log = structlog.get_logger()

_KEY_PREFIX = "wandr:planner:v1:"
_WHITESPACE_RE = re.compile(r"\s+")

# Itinerary-affecting flags that share the generate cache with flag-off traffic
# unless fingerprinted. Location and reasoning keep dedicated suffixes.
ITINERARY_AFFECTING_FLAGS: tuple[str, ...] = (
    "TRAVEL_ENGINE_V2_ENABLED",
    "VALIDATOR_V2_ENFORCE",
    "READINESS_V2_ENABLED",
    "CANONICAL_TRIP_V2_ENABLED",
)

# Boolean Settings ending in _ENABLED / _ENFORCE that are not in the fingerprint.
# Each entry must keep a one-line reason (guard tests assert non-empty).
CACHE_FLAG_EXEMPTIONS: dict[str, str] = {
    "LOCATION_V2_ENABLED": "dedicated location_suffix on the cache key",
    "REASONING_LAYER_ENABLED": "dedicated reasoning_suffix on the cache key",
    "LODGING_V1_ENABLED": "post-save lodging; not generate itinerary cache shape",
    "MEDIA_ENRICH_ENABLED": "sibling media reads; not generate itinerary cache shape",
    "FLIGHT_PLAN_V1_ENABLED": "post-save flight sketch; not generate itinerary cache shape",
    "STAY_STRETCH_V1_ENABLED": "post-save stay stretches; not generate itinerary cache shape",
    "NUITEE_STAY_V1_ENABLED": "post-save Nuitée stay cards; not generate itinerary cache shape",
    "NUITEE_FLIGHT_V1_ENABLED": "post-save Nuitée flight facts; not generate itinerary cache shape",
    "RUN_TRACKING_ENABLED": "planner run rows only",
    "EVALUATION_JUDGE_ENABLED": "offline judge; not generate path",
    "DAILY_SPEND_CAP_ENABLED": "spend gate; not itinerary shape",
    "SEARCH_SPARSE_ENABLED": (
        "retrieval infrastructure; default true would rewrite every live key"
    ),
}

# Fields sufficient for SSE display + TripService.save_from_state
_CACHEABLE_FIELDS = (
    "destination_id",
    "destination_name",
    "schedule",
    "itinerary",
    "interests",
    "budget",
    "include_offbeat",
    "include_trekking",
    "days",
    "start_date",
    "end_date",
    "origin_city",
    "origin_iata",
    "plan_complete",
    "abort_triggered",
    "base_lat",
    "base_lng",
    "raw_input",
    "warnings",
    "discovery_anchor",
    "search_area",
)


def normalize_raw_input(raw_input: str) -> str:
    """Strip + collapse internal whitespace for MVP cache key."""
    return _WHITESPACE_RE.sub(" ", (raw_input or "").strip())


def build_flag_fingerprint(flags: Mapping[str, bool]) -> str:
    """Stable suffix from enabled itinerary-affecting flags. Empty when all off."""
    enabled = sorted(
        name for name in ITINERARY_AFFECTING_FLAGS if flags.get(name) is True
    )
    if not enabled:
        return ""
    return "flags:" + ",".join(enabled)


def flag_fingerprint_from_settings(settings: Any | None = None) -> str:
    """Fingerprint from current settings (or the given settings object)."""
    cfg = settings if settings is not None else get_settings()
    return build_flag_fingerprint(
        {name: bool(getattr(cfg, name, False)) for name in ITINERARY_AFFECTING_FLAGS}
    )


def build_planner_cache_key(
    body: PlanRequest,
    base_lat: float,
    base_lng: float,
    *,
    location_suffix: str = "",
    reasoning_suffix: str = "",
    flag_fingerprint: str = "",
) -> str:
    """
    Locked MVP key (step6 v2):
      sha256(f"{destination_id}:{sha256(normalized_raw_input)}:{days_or_0}:"
             f"{round(base_lat,3)}:{round(base_lng,3)}")
    Optional location_suffix distinguishes flag-on anchors without changing the
    empty-suffix material used by every legacy caller.
    Optional reasoning_suffix (``reasoning-v1``) separates layer-on trips.
    Optional flag_fingerprint isolates travel-engine / validator / readiness /
    canonical V2 flag sets; empty when all those flags are false.
    """
    normalized = normalize_raw_input(body.raw_input)
    raw_hash = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
    days_or_0 = body.days if body.days is not None else 0
    material = (
        f"{body.destination_id}:{raw_hash}:{days_or_0}:"
        f"{round(base_lat, 3)}:{round(base_lng, 3)}"
    )
    travel_dates = (body.travel_dates or "").strip()
    if travel_dates:
        material = f"{material}:dates:{travel_dates}"
    origin = (body.origin or "").strip()
    if origin:
        material = f"{material}:origin:{origin}"
    if location_suffix:
        material = f"{material}:{location_suffix}"
    if reasoning_suffix:
        material = f"{material}:{reasoning_suffix}"
    if flag_fingerprint:
        material = f"{material}:{flag_fingerprint}"
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"{_KEY_PREFIX}{digest}"


def _cacheable_subset(state: dict[str, Any]) -> dict[str, Any] | None:
    """Build lean JSON-serializable subset; None if not cache-worthy."""
    if not state.get("plan_complete") or state.get("abort_triggered"):
        return None
    schedule = state.get("schedule") or []
    if not isinstance(schedule, list) or not schedule:
        return None
    subset = {k: state.get(k) for k in _CACHEABLE_FIELDS if k in state}
    subset["plan_complete"] = True
    subset["abort_triggered"] = False
    if "destination_id" not in subset and state.get("destination_id") is not None:
        subset["destination_id"] = state["destination_id"]
    subset["schedule"] = schedule
    return subset


async def maybe_get_cached_state(
    body: PlanRequest,
    base_lat: float,
    base_lng: float,
    *,
    location_suffix: str = "",
    reasoning_suffix: str = "",
    flag_fingerprint: str = "",
) -> dict[str, Any] | None:
    """
    Lookup cached TravelState subset for PlanRequest + resolved base coords.
    Backend errors → miss (None). Never raises.
    """
    key = build_planner_cache_key(
        body,
        base_lat,
        base_lng,
        location_suffix=location_suffix,
        reasoning_suffix=reasoning_suffix,
        flag_fingerprint=flag_fingerprint,
    )
    try:
        raw = await get_cache_backend().get(key)
    except Exception as exc:
        log.warning("planner_cache.get_error", error=str(exc))
        return None
    if raw is None:
        return None
    try:
        data = json.loads(raw)
    except (TypeError, json.JSONDecodeError) as exc:
        log.warning("planner_cache.decode_error", error=str(exc))
        return None
    if not isinstance(data, dict):
        return None
    return data


async def maybe_set_cached_state(
    body: PlanRequest,
    base_lat: float,
    base_lng: float,
    state: dict[str, Any],
    *,
    location_suffix: str = "",
    reasoning_suffix: str = "",
    flag_fingerprint: str = "",
) -> None:
    """Best-effort cache write after a successful fresh generation. Never raises."""
    subset = _cacheable_subset(state)
    if subset is None:
        return
    key = build_planner_cache_key(
        body,
        base_lat,
        base_lng,
        location_suffix=location_suffix,
        reasoning_suffix=reasoning_suffix,
        flag_fingerprint=flag_fingerprint,
    )
    ttl = get_settings().PLANNER_CACHE_TTL_SECONDS
    try:
        payload = json.dumps(subset, default=str)
        await get_cache_backend().set(key, payload, ttl)
    except Exception as exc:
        log.warning("planner_cache.set_error", error=str(exc))


async def _replay_cached(
    cached_state: dict[str, Any],
    on_event: Callable[[str, dict], None],
) -> dict[str, Any]:
    """
    Emit preferences_done / phase_changed / itinerary_done from cache without the tool loop.
    Returns a final_state dict shaped for TripService.save_from_state.
    Does NOT emit tool_started / tool_done.
    """
    prefs = {
        "interests": cached_state.get("interests") or [],
        "budget": cached_state.get("budget"),
        "days": cached_state.get("days"),
        "include_offbeat": cached_state.get("include_offbeat"),
        "include_trekking": cached_state.get("include_trekking"),
    }
    on_event("preferences_done", prefs)
    on_event("phase_changed", {"phase": "WRAP_UP", "from_cache": True})

    itinerary = cached_state.get("itinerary") or {}
    on_event(
        "itinerary_done",
        {
            "itinerary": itinerary,
            "from_cache": True,
            "days": len(cached_state.get("schedule") or []),
        },
    )

    # Return a copy so callers can mutate safely; ensure save flags
    final_state = dict(cached_state)
    final_state["plan_complete"] = True
    final_state["abort_triggered"] = False
    return final_state
