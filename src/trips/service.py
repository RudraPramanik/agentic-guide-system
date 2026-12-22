"""Trip service — save_from_state UoW, ownership, claim, GeoJSON, day surgery.

Flag off, edits stay last-write-wins. Flag on, trips.version rejects a stale If-Match.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from geoalchemy2.shape import to_shape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified

from src.config import get_settings
from src.core.exceptions import NotFoundError
from src.core.pagination import PageParams
from src.destinations.repository import DestinationRepository
from src.evaluation.service import EvaluationService
from src.geo.airports import Airport, airport_by_iata, match_origin_text, nearest_airport
from src.geo.ip_origin import resolve_ip_origin
from src.geo.nuitee import (
    NuiteeFlightLeg,
    NuiteeFlightQuote,
    NuiteeStay,
    fetch_nuitee_flights,
    fetch_nuitee_stays,
    nuitee_enabled,
    nuitee_flight_enabled,
)
from src.geo.overpass import fetch_lodging
from src.geo.schemas import RawPOI
from src.location_intelligence.confidence import haversine_km
from src.places.opening_hours import apply_hours
from src.places.repository import PlaceRepository
from src.planner.routing_provider import get_routing_provider
from src.travel_engine.findings import collect_findings
from src.travel_engine.place_selector import PlaceCandidate, ScoredPlace
from src.travel_engine.protocols import RouteLeg, RoutingProvider, legs_to_lookup
from src.travel_engine.route_optimizer import (
    OptimizeResult,
    optimize_route,
    populate_leg_polylines,
)
from src.travel_engine.schedule_builder import ScheduledStop, build_day_schedule
from src.travel_engine.travel_rules import BASE_SENTINEL_ID, CLUSTER_RADIUS_KM
from src.travel_engine.trip_validator import (
    DayPlan,
    TripItinerary,
    validate_trip,
)
from src.trips.exceptions import (
    LodgingSuggestionNotFoundError,
    TripAlreadyClaimedError,
    TripEditValidationError,
    TripForbiddenError,
    TripNotFoundError,
    TripStopConflictError,
    TripStopNotFoundError,
    TripVersionConflictError,
)
from src.trips.schemas import (
    AirportOut,
    FlightLegOut,
    LodgingSuggestionOut,
    StayStretchOut,
    TripFlightPlanOut,
    TripStayStretchesOut,
    TripStaysOut,
)
from src.trips.models import (
    EditType,
    GeometryProvenance,
    StopStatus,
    Trip,
    TripPlace,
    TripStatus,
)
from src.planner.travel_dates import dates_from_state
from src.trips.polyline import decode_polyline
from src.trips.repository import TripRepository

_MORNING_SLOT_PREFIX = "morning_slot_violation"
_ROUTED_STATUSES = {StopStatus.CONFIRMED.value, StopStatus.USER_ADDED.value}


def _canonical_enabled() -> bool:
    return bool(get_settings().CANONICAL_TRIP_V2_ENABLED)


def _status_value(trip_place: TripPlace) -> str:
    status = trip_place.stop_status
    if isinstance(status, StopStatus):
        return status.value
    return str(status)


def _is_routed(trip_place: TripPlace) -> bool:
    return _status_value(trip_place) in _ROUTED_STATUSES


def _persisted_status(existing: TripPlace | None, edit_type: EditType) -> StopStatus:
    if edit_type == EditType.ADD_STOP and (
        existing is None or not _is_routed(existing)
    ):
        return StopStatus.USER_ADDED
    if existing is not None and isinstance(existing.stop_status, StopStatus):
        return existing.stop_status
    return StopStatus.CONFIRMED


def _search_area_args(trip: Trip) -> tuple[tuple[float, float] | None, float | None]:
    area = trip.search_area if isinstance(trip.search_area, dict) else None
    if not area:
        return None, None
    anchor = area.get("anchor")
    radius = area.get("radius_km")
    if not isinstance(anchor, dict) or radius is None:
        return None, None
    lat = anchor.get("lat")
    lng = anchor.get("lng")
    if not isinstance(lat, (int, float)) or isinstance(lat, bool):
        return None, None
    if not isinstance(lng, (int, float)) or isinstance(lng, bool):
        return None, None
    try:
        radius_km = float(radius)
    except (TypeError, ValueError):
        return None, None
    return (float(lat), float(lng)), radius_km


def _stays_query_area(
    trip: Trip, base_lat: float, base_lng: float
) -> tuple[float, float, float, bool]:
    """Return (center_lat, center_lng, radius_km, fallback_used) for lodging search."""
    area = trip.search_area if isinstance(trip.search_area, dict) else None
    if isinstance(area, dict) and area.get("strategy") == "radius":
        center, radius = _search_area_args(trip)
        if center is not None and radius is not None and radius > 0 and radius == radius:
            return center[0], center[1], float(radius), False
    settings = get_settings()
    radius_km = min(
        float(settings.LOCATION_CITY_FALLBACK_RADIUS_KM),
        float(settings.LOCATION_MAX_RADIUS_KM),
    )
    return base_lat, base_lng, radius_km, True


_STAYS_CAP = 8
_NUITEE_OSM_PREFIX = "nuitee/"


def _trip_stay_dates(trip: Trip) -> tuple[date | None, date | None]:
    start = trip.start_date
    if start is None:
        return None, None
    end = trip.end_date
    if end is None:
        end = start + timedelta(days=max(int(trip.days), 1))
    return start, end


def _nuitee_poi(stay: NuiteeStay) -> RawPOI:
    tags: dict[str, Any] = {"source": "nuitee", "nuitee_id": stay.hotel_id}
    if stay.photo_url:
        tags["photo_url"] = stay.photo_url
    if stay.star_rating is not None:
        tags["star_rating"] = stay.star_rating
    if stay.price_total is not None:
        tags["price_total"] = stay.price_total
        if stay.price_currency:
            tags["price_currency"] = stay.price_currency
        tags["price_status"] = "quoted"
        tags["availability_status"] = "available" if stay.available else "unknown"
        tags["quote_kind"] = "sandbox" if stay.sandbox else "live"
    return RawPOI(
        osm_id=stay.osm_id,
        name=stay.name,
        lat=stay.lat,
        lng=stay.lng,
        category="lodging",
        raw_tags=tags,
    )


def _tag_float(tags: dict[str, Any], key: str) -> float | None:
    value = tags.get(key)
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _https_photo(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    url = value.strip()
    return url if url.startswith("https://") else None


def _provenance_for_polyline(polyline: str | None) -> GeometryProvenance:
    """Label a polyline that was just written. Never invents a straight line."""
    if polyline:
        return GeometryProvenance.OSRM
    backend = str(get_settings().ROUTING_BACKEND or "").strip().lower()
    if backend in {"osrm", "hybrid"}:
        return GeometryProvenance.NONE
    return GeometryProvenance.HAVERSINE_ESTIMATE

def _as_uuid(value: Any) -> UUID:
    if isinstance(value, UUID):
        return value
    return UUID(str(value))


def _trip_status(state: dict[str, Any]) -> TripStatus:
    if state.get("plan_complete") and not state.get("abort_triggered"):
        return TripStatus.COMPLETE
    if state.get("abort_triggered"):
        return TripStatus.FAILED
    return TripStatus.DRAFT


def _suggestion_rows(
    state: dict[str, Any],
    schedule: list[Any],
    routed_ids: set[UUID],
) -> list[dict[str, Any]]:
    if not _canonical_enabled():
        return []
    cap = max(0, int(get_settings().CANONICAL_TRIP_MAX_SUGGESTIONS_PER_DAY))
    route = state.get("route") or []
    if not isinstance(route, list):
        route = []
    schedule_days = [day for day in schedule if isinstance(day, dict)]
    rows: list[dict[str, Any]] = []
    seen = set(routed_ids)
    for index, day in enumerate(schedule_days):
        day_number = int(day.get("day") or 0)
        route_day: dict[str, Any] = {}
        for candidate in route:
            if isinstance(candidate, dict) and int(candidate.get("day") or -1) == day_number:
                route_day = candidate
                break
        if not route_day and index < len(route) and isinstance(route[index], dict):
            route_day = route[index]
        dropped = route_day.get("dropped_stops") or []
        if not isinstance(dropped, list):
            continue
        taken = 0
        for item in dropped:
            if taken >= cap:
                break
            if not isinstance(item, dict) or item.get("place_id") is None:
                continue
            place_id = _as_uuid(item["place_id"])
            if place_id in seen or place_id == BASE_SENTINEL_ID:
                continue
            seen.add(place_id)
            taken += 1
            rows.append(
                {
                    "place_id": place_id,
                    "day_number": day_number,
                    "order_in_day": 0,
                    "travel_time_min": 0,
                    "visit_duration_min": 60,
                    "suggested_start_time": None,
                    "arrival_note": None,
                    "polyline": None,
                    "stop_status": StopStatus.SUGGESTED,
                    "geometry_provenance": GeometryProvenance.NONE,
                }
            )
    return rows


def _schedule_usable(schedule: Any) -> bool:
    if not isinstance(schedule, list) or not schedule:
        return False
    for day in schedule:
        if not isinstance(day, dict):
            continue
        stops = day.get("stops") or []
        if isinstance(stops, list) and len(stops) > 0:
            return True
    return False


def _coerce_base_float(value: Any) -> float | None:
    """Return float if value coerces; None if missing or not coercible."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _preferences_from_state(state: dict[str, Any]) -> dict[str, Any]:
    preferences: dict[str, Any] = {
        "interests": state.get("interests") or [],
        "budget": state.get("budget"),
        "include_offbeat": state.get("include_offbeat"),
        "include_trekking": state.get("include_trekking"),
    }
    base_lat = _coerce_base_float(state.get("base_lat"))
    base_lng = _coerce_base_float(state.get("base_lng"))
    if base_lat is not None and base_lng is not None:
        preferences["base_lat"] = base_lat
        preferences["base_lng"] = base_lng
    return preferences


def _resolve_base(trip: Trip, destination: Any) -> tuple[float, float]:
    """
    Prefer trip.preferences base_lat/base_lng when both are numeric (non-bool).
    Else destination.lat / destination.lng.

    Trips saved before P7.0 omit base prefs — destination centroid is the
    known MVP fallback for edit-time routing.
    """
    prefs = trip.preferences or {}
    lat, lng = prefs.get("base_lat"), prefs.get("base_lng")
    if (
        isinstance(lat, (int, float))
        and not isinstance(lat, bool)
        and isinstance(lng, (int, float))
        and not isinstance(lng, bool)
    ):
        return float(lat), float(lng)
    return float(destination.lat), float(destination.lng)


def _concat_day_coords(
    leg_coords: list[list[tuple[float, float]]],
) -> list[list[float]]:
    """Merge leg (lat,lng) lists into GeoJSON [lng,lat] ring, deduping shared endpoints."""
    merged: list[list[float]] = []
    for coords in leg_coords:
        for lat, lng in coords:
            point = [lng, lat]
            if merged and merged[-1] == point:
                continue
            merged.append(point)
    return merged


def _hydrate_scored(trip_place: TripPlace) -> ScoredPlace:
    """Build ScoredPlace from joined Place (score=1.0 for edit-time hydrate)."""
    place = trip_place.place
    if place is None:
        raise TripEditValidationError(
            "trip place missing joined Place for hydration",
            details={"trip_place_id": str(trip_place.id)},
        )
    point = to_shape(place.location)
    tags = place.enriched_tags if isinstance(place.enriched_tags, list) else []
    candidate = PlaceCandidate(
        id=place.id,
        name=place.name,
        category=place.category,
        enriched_tags=[str(t) for t in tags],
        lat=float(point.y),
        lng=float(point.x),
    )
    osm_tags = place.tags if isinstance(place.tags, dict) else None
    return ScoredPlace(
        place=apply_hours(candidate, osm_tags, get_settings().READINESS_V2_ENABLED),
        score=1.0,
        score_breakdown={},
    )


def _snapshot_day(places_for_day: list[TripPlace]) -> list[dict[str, Any]]:
    return [
        {
            "place_id": str(tp.place_id),
            "order_in_day": tp.order_in_day,
            "travel_time_min": tp.travel_time_min,
            "visit_duration_min": tp.visit_duration_min,
            "suggested_start_time": tp.suggested_start_time,
            "polyline": tp.polyline,
        }
        for tp in sorted(places_for_day, key=lambda p: p.order_in_day)
    ]


def _consecutive_legs_for_order(
    order: list[ScoredPlace],
    lookup: dict[tuple[UUID, UUID], RouteLeg],
) -> list[RouteLeg]:
    if not order:
        return []
    legs: list[RouteLeg] = []
    first_key = (BASE_SENTINEL_ID, order[0].place.id)
    first = lookup.get(first_key)
    if first is None:
        raise TripEditValidationError(
            f"missing route leg for base -> {order[0].place.id}",
        )
    legs.append(first)
    for i in range(len(order) - 1):
        key = (order[i].place.id, order[i + 1].place.id)
        hop = lookup.get(key)
        if hop is None:
            raise TripEditValidationError(
                f"missing route leg for {order[i].place.id} -> {order[i + 1].place.id}",
            )
        legs.append(hop)
    return legs


def _polyline_by_place_id(
    ordered: list[ScoredPlace],
    leg_polylines: list[str | None],
) -> dict[UUID, str | None]:
    out: dict[UUID, str | None] = {}
    for i, scored in enumerate(ordered):
        out[scored.place.id] = leg_polylines[i] if i < len(leg_polylines) else None
    return out


def _travel_into_stop(
    lookup: dict[tuple[UUID, UUID], RouteLeg],
    frm: UUID,
    to: UUID,
) -> int:
    leg = lookup.get((frm, to))
    return int(leg.duration_min) if leg is not None else 0


def _day_plan_from_scheduled(
    scheduled: list[ScheduledStop],
    legs: list[RouteLeg],
) -> DayPlan:
    lookup = legs_to_lookup(legs)
    total = 0
    prev = BASE_SENTINEL_ID
    for stop in scheduled:
        total += _travel_into_stop(lookup, prev, stop.place.id)
        prev = stop.place.id
    return DayPlan(stops=scheduled, total_travel_min=total)


def _day_plan_from_stored(places_for_day: list[TripPlace]) -> DayPlan:
    ordered = sorted(places_for_day, key=lambda p: p.order_in_day)
    stops = [
        ScheduledStop(
            place=_hydrate_scored(tp).place,
            score=1.0,
            visit_duration_min=tp.visit_duration_min,
            suggested_start_time=tp.suggested_start_time or "08:00",
            arrival_note=tp.arrival_note,
        )
        for tp in ordered
    ]
    total = sum(int(tp.travel_time_min or 0) for tp in ordered)
    return DayPlan(stops=stops, total_travel_min=total)


def _reject_if_dropped(result: OptimizeResult) -> None:
    if not result.dropped_stops:
        return
    details = {
        "dropped_stops": [
            {
                "place_id": str(d.place_id),
                "name": d.name,
                "reason": d.reason,
            }
            for d in result.dropped_stops
        ]
    }
    raise TripEditValidationError(
        "edit would drop other stops",
        code="edit_would_drop_other_stops",
        details=details,
    )


class TripService:
    """
    Trip persistence + P7 day surgery.

    Flag off, concurrent edits are last-write-wins. Flag on, version is checked
    before mutation and incremented in the same transaction as the edit.
    """

    def __init__(
        self,
        session: AsyncSession,
        routing: RoutingProvider | None = None,
    ) -> None:
        self.session = session
        self.repo = TripRepository(session)
        self._routing = routing if routing is not None else get_routing_provider()
        self._dest_repo = DestinationRepository(session)
        self._place_repo = PlaceRepository(session)

    def _routing_or(self, routing: RoutingProvider | None) -> RoutingProvider:
        return routing if routing is not None else self._routing

    @staticmethod
    def _resolve_base(trip: Trip, destination: Any) -> tuple[float, float]:
        """Delegate to module helper — prefs base wins, else destination centroid."""
        return _resolve_base(trip, destination)

    def _places_for_day(self, trip: Trip, day: int) -> list[TripPlace]:
        return [
            tp
            for tp in (getattr(trip, "places", None) or [])
            if tp.day_number == day
        ]

    @staticmethod
    def _prepare_add(trip: Trip, day: int, place_id: UUID) -> None:
        matches = [tp for tp in (trip.places or []) if tp.place_id == place_id]
        if not matches:
            return
        if not _canonical_enabled() or any(_is_routed(tp) for tp in matches):
            raise TripStopConflictError()
        matches[0].day_number = day

    def _routed_for_day(self, trip: Trip, day: int) -> list[TripPlace]:
        rows = self._places_for_day(trip, day)
        if not _canonical_enabled():
            return rows
        return [tp for tp in rows if _is_routed(tp)]

    @staticmethod
    def _guard_version(trip: Trip, expected: int | None) -> None:
        if not _canonical_enabled() or expected is None:
            return
        if int(expected) != int(trip.version):
            raise TripVersionConflictError(trip_id=str(trip.id))

    async def _load_owned_trip(self, trip_id: UUID, user_id: UUID) -> Trip:
        trip = await self.repo.get_with_places(trip_id)
        if trip is None:
            raise TripNotFoundError(trip_id=str(trip_id))
        if trip.user_id != user_id:
            raise TripForbiddenError()
        return trip

    async def _fixed_order_day(
        self,
        scored_in_order: list[ScoredPlace],
        base_lat: float,
        base_lng: float,
        routing: RoutingProvider,
    ) -> tuple[list[ScoredPlace], list[RouteLeg], list[str | None]]:
        """Matrix once + consecutive legs + polylines. Must not call optimize_route."""
        if not scored_in_order:
            return [], [], []
        waypoints: list[tuple[UUID, float, float]] = [
            (BASE_SENTINEL_ID, base_lat, base_lng),
            *[(s.place.id, s.place.lat, s.place.lng) for s in scored_in_order],
        ]
        matrix = await routing.travel_matrix(waypoints)
        lookup = legs_to_lookup(matrix)
        consecutive = _consecutive_legs_for_order(scored_in_order, lookup)
        leg_polylines, _day_poly = await populate_leg_polylines(
            scored_in_order, base_lat, base_lng, routing
        )
        return scored_in_order, consecutive, leg_polylines

    async def _optimize_day(
        self,
        day_places: list[ScoredPlace],
        base_lat: float,
        base_lng: float,
        routing: RoutingProvider,
    ) -> OptimizeResult:
        return await optimize_route(day_places, base_lat, base_lng, routing)

    def _schedule_mutated_day(
        self,
        ordered: list[ScoredPlace],
        legs: list[RouteLeg],
        *,
        preserve_order: bool,
    ) -> list[ScheduledStop]:
        return build_day_schedule(ordered, legs, preserve_order=preserve_order)

    def _validate_full_trip(
        self,
        trip: Trip,
        mutated_day_number: int,
        new_day_plan: DayPlan,
        *,
        edit_type: EditType,
    ) -> None:
        flag = _canonical_enabled()
        source_rows = [
            tp
            for tp in (trip.places or [])
            if not flag or _is_routed(tp)
        ]
        days_present = sorted(
            {tp.day_number for tp in source_rows} | {mutated_day_number}
        )
        day_plans: list[DayPlan] = []
        for day_num in days_present:
            if day_num == mutated_day_number:
                day_plans.append(new_day_plan)
            else:
                stored = self._routed_for_day(trip, day_num)
                if not stored:
                    continue
                day_plans.append(_day_plan_from_stored(stored))

        itinerary = TripItinerary(days=day_plans)
        result = validate_trip(itinerary)
        errors = list(result.errors)
        warnings = list(result.warnings)

        if edit_type == EditType.REORDER:
            kept: list[str] = []
            for err in errors:
                if err.startswith(_MORNING_SLOT_PREFIX):
                    warnings.append(err)
                else:
                    kept.append(err)
            errors = kept

        if errors:
            raise TripEditValidationError(
                "trip edit failed validation",
                details={"errors": errors, "warnings": warnings},
            )

        if not flag:
            return
        center, radius = _search_area_args(trip)
        findings = collect_findings(
            itinerary,
            search_center=center,
            search_radius_km=radius,
            geometry_promised=[False] * len(itinerary.days),
        )
        blocking = [
            item
            for item in findings
            if item.blocks_publish and item.code != "MISSING_ROUTE_GEOMETRY"
        ]
        if blocking:
            raise TripEditValidationError(
                "trip edit failed validation",
                details={
                    "errors": errors,
                    "warnings": warnings,
                    "findings": [item.code for item in blocking],
                },
            )

    async def _persist_day_and_audit(
        self,
        trip: Trip,
        day: int,
        *,
        scheduled: list[ScheduledStop],
        legs: list[RouteLeg],
        ordered_for_poly: list[ScoredPlace],
        leg_polylines: list[str | None],
        before: list[dict[str, Any]],
        edit_type: EditType,
        place_id: UUID | None = None,
        commit: bool = True,
    ) -> Trip:
        lookup = legs_to_lookup(legs)
        poly_map = _polyline_by_place_id(ordered_for_poly, leg_polylines)
        after: list[dict[str, Any]] = []
        flag = _canonical_enabled()
        loaded_rows = list(
            (
                await self.session.execute(
                    select(TripPlace).where(TripPlace.trip_id == trip.id)
                )
            ).scalars()
        )
        existing_by_place = {
            tp.place_id: tp for tp in loaded_rows if tp.day_number == day
        }
        any_by_place = {tp.place_id: tp for tp in loaded_rows}
        scheduled_ids = {stop.place.id for stop in scheduled}

        try:
            # SQL DELETE — not session.delete(): Trip.places has cascade
            # delete-orphan, which resurrects ORM-deleted children still in the
            # parent's collection on flush. Flag on keeps the row as removed.
            for pid, tp in list(existing_by_place.items()):
                if pid in scheduled_ids:
                    continue
                if flag and _is_routed(tp):
                    tp.stop_status = StopStatus.REMOVED
                    tp.order_in_day = 0
                    tp.polyline = None
                    tp.geometry_provenance = GeometryProvenance.NONE
                    continue
                if flag:
                    continue
                await self.repo.delete_trip_place(trip.id, pid, day)
                del existing_by_place[pid]

            new_rows: list[dict[str, Any]] = []
            prev = BASE_SENTINEL_ID
            for i, stop in enumerate(scheduled):
                travel = _travel_into_stop(lookup, prev, stop.place.id)
                poly = poly_map.get(stop.place.id)
                order_in_day = i + 1
                provenance = _provenance_for_polyline(poly)
                existing = any_by_place.get(stop.place.id)
                next_status = _persisted_status(existing, edit_type)
                if existing is not None:
                    existing.day_number = day
                    existing.order_in_day = order_in_day
                    existing.travel_time_min = travel
                    existing.visit_duration_min = stop.visit_duration_min
                    existing.suggested_start_time = stop.suggested_start_time
                    existing.arrival_note = stop.arrival_note
                    existing.polyline = poly
                    existing.stop_status = next_status
                    existing.geometry_provenance = provenance
                else:
                    new_rows.append(
                        {
                            "trip_id": trip.id,
                            "place_id": stop.place.id,
                            "day_number": day,
                            "order_in_day": order_in_day,
                            "travel_time_min": travel,
                            "visit_duration_min": stop.visit_duration_min,
                            "suggested_start_time": stop.suggested_start_time,
                            "arrival_note": stop.arrival_note,
                            "polyline": poly,
                            "stop_status": next_status,
                            "geometry_provenance": provenance,
                        }
                    )
                after.append(
                    {
                        "place_id": str(stop.place.id),
                        "order_in_day": order_in_day,
                        "travel_time_min": travel,
                        "visit_duration_min": stop.visit_duration_min,
                        "suggested_start_time": stop.suggested_start_time,
                        "polyline": poly,
                    }
                )
                prev = stop.place.id

            if new_rows:
                await self.repo.create_trip_places(new_rows)
            if flag:
                trip.version = int(trip.version or 1) + 1
            await self.session.flush()
            await self.repo.insert_edit_event(
                trip_id=trip.id,
                edit_type=edit_type,
                day_number=day,
                place_id=place_id,
                payload={"before": before, "after": after},
            )
            await EvaluationService(self.session).mark_trip_edited(trip.id)
            if commit:
                await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        # Drop stale identity-map collections (expire_on_commit=False in tests)
        self.session.expire(trip, ["places"])
        loaded = await self.repo.get_with_places(trip.id)
        assert loaded is not None
        return loaded

    async def reorder_stops(
        self,
        trip_id: UUID,
        day: int,
        place_ids: list[UUID],
        user_id: UUID,
        *,
        routing: RoutingProvider | None = None,
        expected_version: int | None = None,
    ) -> Trip:
        trip = await self._load_owned_trip(trip_id, user_id)
        self._guard_version(trip, expected_version)
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )
        base_lat, base_lng = self._resolve_base(trip, dest)
        day_stops = self._routed_for_day(trip, day)
        before = _snapshot_day(day_stops)
        current_ids = [tp.place_id for tp in day_stops]
        if len(place_ids) != len(current_ids) or set(place_ids) != set(current_ids):
            raise TripEditValidationError(
                "reorder place_ids must be an exact permutation of the day's stops",
                details={
                    "expected": [str(i) for i in current_ids],
                    "got": [str(i) for i in place_ids],
                },
            )

        by_id = {tp.place_id: tp for tp in day_stops}
        scored = [_hydrate_scored(by_id[pid]) for pid in place_ids]
        provider = self._routing_or(routing)
        ordered, consecutive, leg_polylines = await self._fixed_order_day(
            scored, base_lat, base_lng, provider
        )
        scheduled = self._schedule_mutated_day(
            ordered, consecutive, preserve_order=True
        )
        self._validate_full_trip(
            trip,
            day,
            _day_plan_from_scheduled(scheduled, consecutive),
            edit_type=EditType.REORDER,
        )
        return await self._persist_day_and_audit(
            trip,
            day,
            scheduled=scheduled,
            legs=consecutive,
            ordered_for_poly=ordered,
            leg_polylines=leg_polylines,
            before=before,
            edit_type=EditType.REORDER,
        )

    async def remove_stop(
        self,
        trip_id: UUID,
        day: int,
        place_id: UUID,
        user_id: UUID,
        *,
        routing: RoutingProvider | None = None,
        expected_version: int | None = None,
    ) -> Trip:
        trip = await self._load_owned_trip(trip_id, user_id)
        self._guard_version(trip, expected_version)
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )
        base_lat, base_lng = self._resolve_base(trip, dest)
        day_stops = self._routed_for_day(trip, day)
        before = _snapshot_day(day_stops)
        if not any(tp.place_id == place_id for tp in day_stops):
            raise TripStopNotFoundError()
        if len(day_stops) == 1:
            raise TripEditValidationError(
                "day would be empty after remove",
                code="day_would_be_empty",
            )

        remaining = [
            _hydrate_scored(tp) for tp in day_stops if tp.place_id != place_id
        ]
        provider = self._routing_or(routing)
        result = await self._optimize_day(remaining, base_lat, base_lng, provider)
        _reject_if_dropped(result)
        scheduled = self._schedule_mutated_day(
            result.ordered, result.legs, preserve_order=False
        )
        self._validate_full_trip(
            trip,
            day,
            _day_plan_from_scheduled(scheduled, result.legs),
            edit_type=EditType.REMOVE_STOP,
        )
        return await self._persist_day_and_audit(
            trip,
            day,
            scheduled=scheduled,
            legs=result.legs,
            ordered_for_poly=result.ordered,
            leg_polylines=result.leg_polylines,
            before=before,
            edit_type=EditType.REMOVE_STOP,
            place_id=place_id,
        )

    async def add_stop(
        self,
        trip_id: UUID,
        day: int,
        place_id: UUID,
        user_id: UUID,
        *,
        routing: RoutingProvider | None = None,
        expected_version: int | None = None,
    ) -> Trip:
        trip = await self._load_owned_trip(trip_id, user_id)
        self._guard_version(trip, expected_version)
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )
        base_lat, base_lng = self._resolve_base(trip, dest)
        self._prepare_add(trip, day, place_id)
        day_stops = self._routed_for_day(trip, day)
        before = _snapshot_day(day_stops)

        place = await self._place_repo.get_by_id(place_id)
        if place is None:
            raise NotFoundError(
                message="Place not found",
                details={"id": str(place_id)},
            )
        if place.destination_id != trip.destination_id:
            raise TripEditValidationError(
                "place belongs to a different destination",
                details={
                    "place_destination_id": str(place.destination_id),
                    "trip_destination_id": str(trip.destination_id),
                },
            )
        point = to_shape(place.location)
        tags = place.enriched_tags if isinstance(place.enriched_tags, list) else []
        candidate = PlaceCandidate(
            id=place.id,
            name=place.name,
            category=place.category,
            enriched_tags=[str(t) for t in tags],
            lat=float(point.y),
            lng=float(point.x),
        )
        osm_tags = place.tags if isinstance(place.tags, dict) else None
        new_scored = ScoredPlace(
            place=apply_hours(
                candidate, osm_tags, get_settings().READINESS_V2_ENABLED
            ),
            score=1.0,
            score_breakdown={},
        )
        candidates = [_hydrate_scored(tp) for tp in day_stops] + [new_scored]
        provider = self._routing_or(routing)
        result = await self._optimize_day(candidates, base_lat, base_lng, provider)
        _reject_if_dropped(result)
        scheduled = self._schedule_mutated_day(
            result.ordered, result.legs, preserve_order=False
        )
        self._validate_full_trip(
            trip,
            day,
            _day_plan_from_scheduled(scheduled, result.legs),
            edit_type=EditType.ADD_STOP,
        )
        return await self._persist_day_and_audit(
            trip,
            day,
            scheduled=scheduled,
            legs=result.legs,
            ordered_for_poly=result.ordered,
            leg_polylines=result.leg_polylines,
            before=before,
            edit_type=EditType.ADD_STOP,
            place_id=place_id,
        )

    async def reoptimize_day(
        self,
        trip_id: UUID,
        day: int,
        user_id: UUID,
        *,
        routing: RoutingProvider | None = None,
        expected_version: int | None = None,
    ) -> Trip:
        trip = await self._load_owned_trip(trip_id, user_id)
        self._guard_version(trip, expected_version)
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )
        base_lat, base_lng = self._resolve_base(trip, dest)
        day_stops = self._routed_for_day(trip, day)
        before = _snapshot_day(day_stops)
        if not day_stops:
            raise TripEditValidationError(
                "day has no stops to reoptimize",
                details={"day": day},
            )

        scored = [_hydrate_scored(tp) for tp in day_stops]
        provider = self._routing_or(routing)
        result = await self._optimize_day(scored, base_lat, base_lng, provider)
        _reject_if_dropped(result)
        scheduled = self._schedule_mutated_day(
            result.ordered, result.legs, preserve_order=False
        )
        self._validate_full_trip(
            trip,
            day,
            _day_plan_from_scheduled(scheduled, result.legs),
            edit_type=EditType.REOPTIMIZE_DAY,
        )
        return await self._persist_day_and_audit(
            trip,
            day,
            scheduled=scheduled,
            legs=result.legs,
            ordered_for_poly=result.ordered,
            leg_polylines=result.leg_polylines,
            before=before,
            edit_type=EditType.REOPTIMIZE_DAY,
        )

    async def save_from_state(
        self,
        state: dict[str, Any],
        user_id: UUID | None,
        session_id: str,
        run_id: UUID | None = None,
    ) -> Trip | None:
        """
        Persist Trip + TripPlace rows in one transaction (UoW).
        Returns None when there is nothing usable to save (empty / clarification-only).

        When ``run_id`` is set and that run already has a trip, return it.
        A new trip stores ``trip_id`` on the run before commit.
        """
        run = None
        if run_id is not None:
            from src.planner.runs.exceptions import RunNotFoundError
            from src.planner.runs.service import PlannerRunService

            run_svc = PlannerRunService(self.session)
            run = await run_svc.lock(run_id)
            if run is None:
                raise RunNotFoundError(str(run_id))
            if run.trip_id is not None:
                return await self.repo.get_by_id(run.trip_id)

        schedule = state.get("schedule") or []
        if not _schedule_usable(schedule):
            return None

        destination_id = _as_uuid(state["destination_id"])
        preferences = _preferences_from_state(state)
        status = _trip_status(state)

        place_rows: list[dict[str, Any]] = []
        for day in schedule:
            if not isinstance(day, dict):
                continue
            day_number = int(day.get("day") or 0)
            stops = day.get("stops") or []
            if not isinstance(stops, list):
                continue
            for stop in stops:
                if not isinstance(stop, dict):
                    continue
                polyline = stop.get("leg_polyline")
                row: dict[str, Any] = {
                    "place_id": _as_uuid(stop["place_id"]),
                    "day_number": day_number,
                    "order_in_day": int(stop.get("order") or 0),
                    "travel_time_min": int(stop.get("travel_time_min") or 0),
                    "visit_duration_min": int(stop.get("visit_duration_min") or 60),
                    "suggested_start_time": stop.get("suggested_start_time"),
                    "arrival_note": stop.get("arrival_note"),
                    "polyline": polyline,
                }
                if _canonical_enabled():
                    row["stop_status"] = StopStatus.CONFIRMED
                    row["geometry_provenance"] = _provenance_for_polyline(polyline)
                place_rows.append(row)

        if not place_rows:
            return None

        if _canonical_enabled():
            place_rows.extend(
                _suggestion_rows(
                    state,
                    schedule,
                    {row["place_id"] for row in place_rows},
                )
            )

        discovery_anchor = state.get("discovery_anchor")
        search_area = state.get("search_area")
        if not isinstance(discovery_anchor, dict):
            discovery_anchor = None
        if not isinstance(search_area, dict):
            search_area = None

        start_date, end_date = dates_from_state(state)
        origin_city = str(state.get("origin_city") or "").strip() or None
        origin_iata = str(state.get("origin_iata") or "").strip().upper() or None
        trip_days = len(schedule)
        if start_date is not None and end_date is not None:
            trip_days = (end_date - start_date).days + 1

        try:
            trip = await self.repo.create(
                {
                    "user_id": user_id,
                    "session_id": session_id,
                    "destination_id": destination_id,
                    "days": trip_days,
                    "start_date": start_date,
                    "end_date": end_date,
                    "origin_city": origin_city,
                    "origin_iata": origin_iata,
                    "preferences": preferences,
                    "discovery_anchor": discovery_anchor,
                    "search_area": search_area,
                    "status": status,
                }
            )
            for row in place_rows:
                row["trip_id"] = trip.id
            await self.repo.create_trip_places(place_rows)
            if run is not None:
                from src.planner.runs.service import PlannerRunService

                degraded = bool(
                    state.get("used_geo_fallback") or state.get("used_osrm_fallback")
                )
                await PlannerRunService(self.session).bind_new_trip(
                    run,
                    trip.id,
                    degraded=degraded,
                )
            await self.session.commit()
            await self.session.refresh(trip)
            return trip
        except Exception:
            await self.session.rollback()
            raise

    def assert_can_access(
        self,
        trip: Trip,
        *,
        user_id: UUID | None,
        session_id: str | None,
    ) -> None:
        """Raise TripForbiddenError if caller may not access this trip."""
        if user_id is None:
            if not session_id or session_id != trip.session_id:
                raise TripForbiddenError()
            return

        if trip.user_id == user_id:
            return
        if trip.user_id is None and session_id and session_id == trip.session_id:
            return
        raise TripForbiddenError()

    async def claim_for_user(
        self,
        trip: Trip,
        user_id: UUID,
        session_id: str,
    ) -> Trip:
        """Transfer an anonymous trip to an authenticated user (session must match)."""
        if trip.user_id is not None:
            raise TripAlreadyClaimedError(trip_id=str(trip.id))
        if session_id != trip.session_id:
            raise TripForbiddenError()

        trip.user_id = user_id
        await self.session.flush()
        await self.session.commit()
        loaded = await self.repo.get_with_places(trip.id)
        assert loaded is not None
        return loaded

    async def get_for_access(
        self,
        trip_id: UUID,
        *,
        user_id: UUID | None,
        session_id: str | None,
    ) -> Trip:
        """Load trip with places or 404; then enforce ownership (403)."""
        trip = await self.repo.get_with_places(trip_id)
        if trip is None:
            raise TripNotFoundError(trip_id=str(trip_id))
        self.assert_can_access(trip, user_id=user_id, session_id=session_id)
        return trip

    async def get_trip_or_404(self, trip_id: UUID) -> Trip:
        """Load trip with places for public readers (e.g. geojson), or 404."""
        trip = await self.repo.get_with_places(trip_id)
        if trip is None:
            raise TripNotFoundError(trip_id=str(trip_id))
        return trip

    async def list_for_user(
        self,
        user_id: UUID,
        params: PageParams,
    ) -> tuple[list[Trip], int]:
        return await self.repo.list_by_user(user_id, params)

    async def soft_delete_for_user(
        self,
        trip_id: UUID,
        user_id: UUID,
        session_id: str | None = None,
    ) -> None:
        """Auth-only delete: ownership check then soft-delete + commit."""
        trip = await self.repo.get_with_places(trip_id)
        if trip is None:
            raise TripNotFoundError(trip_id=str(trip_id))
        self.assert_can_access(trip, user_id=user_id, session_id=session_id)
        await self.repo.soft_delete(trip_id)
        await self.session.commit()

    async def claim_trip(
        self,
        trip_id: UUID,
        user_id: UUID,
        session_id: str,
    ) -> Trip:
        """Load trip (404 if missing) then claim_for_user."""
        trip = await self.repo.get_with_places(trip_id)
        if trip is None:
            raise TripNotFoundError(trip_id=str(trip_id))
        return await self.claim_for_user(trip, user_id, session_id)

    def _centroids_by_day(self, trip: Trip) -> dict[int, tuple[float, float]]:
        """Centroid of routed stops keyed by day number."""
        by_day: dict[int, list[tuple[float, float]]] = defaultdict(list)
        for tp in trip.places or []:
            if _canonical_enabled() and not _is_routed(tp):
                continue
            place = getattr(tp, "place", None)
            if place is None:
                continue
            point = to_shape(place.location)
            by_day[int(tp.day_number)].append((float(point.y), float(point.x)))
        centroids: dict[int, tuple[float, float]] = {}
        for day, coords in by_day.items():
            if not coords:
                continue
            lat = sum(c[0] for c in coords) / len(coords)
            lng = sum(c[1] for c in coords) / len(coords)
            centroids[day] = (lat, lng)
        return centroids

    def _day_centroids(self, trip: Trip) -> list[tuple[float, float]]:
        """Centroid of routed stops per day that has at least one stop with coords."""
        return list(self._centroids_by_day(trip).values())

    def _rank_lodging(
        self,
        places: list[Any],
        *,
        base_lat: float,
        base_lng: float,
        center_lat: float,
        center_lng: float,
        radius_km: float,
        centroids: list[tuple[float, float]],
        cap: int | None = _STAYS_CAP,
    ) -> list[LodgingSuggestionOut]:
        scored: list[tuple[float, float, LodgingSuggestionOut]] = []
        for place in places:
            point = to_shape(place.location)
            lat, lng = float(point.y), float(point.x)
            if haversine_km(lat, lng, center_lat, center_lng) > radius_km:
                continue
            dist_base = haversine_km(lat, lng, base_lat, base_lng)
            if centroids:
                dist_cluster = min(
                    haversine_km(lat, lng, c_lat, c_lng) for c_lat, c_lng in centroids
                )
            else:
                dist_cluster = dist_base
            tags = place.tags if isinstance(place.tags, dict) else {}
            price_total = _tag_float(tags, "price_total")
            price_currency = tags.get("price_currency")
            quote_kind = str(tags.get("quote_kind") or "unknown")
            price_status = "quoted" if price_total is not None else "unknown"
            availability = str(tags.get("availability_status") or "unknown")
            star_rating = _tag_float(tags, "star_rating")
            if star_rating is not None and star_rating <= 0:
                star_rating = None
            scored.append(
                (
                    0 if price_total is not None else 1,
                    dist_base,
                    dist_cluster,
                    LodgingSuggestionOut(
                        place_id=place.id,
                        name=place.name,
                        lat=lat,
                        lng=lng,
                        category="lodging",
                        distance_to_base_km=round(dist_base, 3),
                        price_status=price_status,
                        availability_status=availability
                        if availability in {"unknown", "available"}
                        else "unknown",
                        photo_url=_https_photo(tags.get("photo_url")),
                        star_rating=star_rating,
                        price_total=price_total,
                        price_currency=(
                            str(price_currency).strip()
                            if price_total is not None and price_currency
                            else None
                        ),
                        quote_kind=quote_kind
                        if quote_kind in {"unknown", "sandbox", "live"}
                        else "unknown",
                    ),
                )
            )
        scored.sort(key=lambda row: (row[0], row[1], row[2]))
        ranked = [row[3] for row in scored]
        if cap is None:
            return ranked
        return ranked[:cap]

    async def list_stays(
        self,
        trip_id: UUID,
        *,
        user_id: UUID | None,
        session_id: str | None,
    ) -> TripStaysOut:
        """Rank lodging near the trip base. Does not write TripPlace rows."""
        if not get_settings().LODGING_V1_ENABLED:
            return TripStaysOut(suggestions=[], fallback_used=False)

        trip = await self.get_for_access(
            trip_id, user_id=user_id, session_id=session_id
        )
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )
        base_lat, base_lng = self._resolve_base(trip, dest)
        center_lat, center_lng, radius_km, fallback_used = _stays_query_area(
            trip, base_lat, base_lng
        )

        lodging = await self._ensure_lodging_rows(
            trip, dest.id, center_lat, center_lng, radius_km
        )
        suggestions = self._rank_lodging(
            lodging,
            base_lat=base_lat,
            base_lng=base_lng,
            center_lat=center_lat,
            center_lng=center_lng,
            radius_km=radius_km,
            centroids=self._day_centroids(trip),
        )
        return TripStaysOut(suggestions=suggestions, fallback_used=fallback_used)

    async def _ensure_lodging_rows(
        self,
        trip: Trip,
        destination_id: UUID,
        center_lat: float,
        center_lng: float,
        radius_km: float,
    ) -> list[Any]:
        place_repo = PlaceRepository(self.session)
        if nuitee_enabled():
            checkin, checkout = _trip_stay_dates(trip)
            stays = await fetch_nuitee_stays(
                center_lat,
                center_lng,
                radius_km,
                checkin=checkin,
                checkout=checkout,
            )
            if stays:
                sourced_ids = {stay.osm_id for stay in stays}
                for stay in stays:
                    await place_repo.upsert_lodging(_nuitee_poi(stay), destination_id)
                await self.session.commit()
                lodging = await place_repo.list_lodging_for_destination(destination_id)
                sourced = [
                    place
                    for place in lodging
                    if str(place.osm_id) in sourced_ids
                ]
                if sourced:
                    return sourced
        lodging_count = await place_repo.count_lodging_for_destination(destination_id)
        if lodging_count == 0:
            pois = await fetch_lodging(center_lat, center_lng, radius_km)
            for poi in pois:
                await place_repo.upsert_lodging(poi, destination_id)
            await self.session.commit()
        return await place_repo.list_lodging_for_destination(destination_id)

    async def _load_lodging_for_trip(
        self, trip: Trip
    ) -> tuple[Any, list[Any], float, float, float, float, float, bool]:
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )
        base_lat, base_lng = self._resolve_base(trip, dest)
        center_lat, center_lng, radius_km, fallback_used = _stays_query_area(
            trip, base_lat, base_lng
        )
        lodging = await self._ensure_lodging_rows(
            trip, dest.id, center_lat, center_lng, radius_km
        )
        return (
            dest,
            lodging,
            base_lat,
            base_lng,
            center_lat,
            center_lng,
            radius_km,
            fallback_used,
        )

    def _airport_out(self, airport: Airport | None) -> AirportOut | None:
        if airport is None:
            return None
        return AirportOut(iata=airport.iata, name=airport.name, city=airport.city)

    async def get_flight_plan(
        self,
        trip_id: UUID,
        *,
        user_id: UUID | None,
        session_id: str | None,
        client_ip: str | None,
    ) -> TripFlightPlanOut:
        """Post-save flight sketch. Does not run on generate."""
        empty = TripFlightPlanOut()
        if not get_settings().FLIGHT_PLAN_V1_ENABLED:
            return empty
        trip = await self.get_for_access(
            trip_id, user_id=user_id, session_id=session_id
        )
        if trip.start_date is None:
            return empty
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )
        dest_airport = nearest_airport(float(dest.lat), float(dest.lng))
        stored = airport_by_iata(getattr(trip, "origin_iata", None))
        origin_city = getattr(trip, "origin_city", None)
        origin_airport = stored
        if origin_airport is None:
            origin = await resolve_ip_origin(client_ip)
            if origin is not None:
                origin_airport = nearest_airport(origin.lat, origin.lng)
                origin_city = origin.city
        if origin_airport is None or dest_airport is None:
            return TripFlightPlanOut(
                enabled=True,
                origin_needed=origin_airport is None,
                destination_airport=(
                    self._airport_out(dest_airport) if dest_airport is not None else None
                ),
            )
        outbound = FlightLegOut(
            date=trip.start_date,
            origin_iata=origin_airport.iata,
            destination_iata=dest_airport.iata,
        )
        inbound = None
        if trip.end_date is not None:
            inbound = FlightLegOut(
                date=trip.end_date,
                origin_iata=dest_airport.iata,
                destination_iata=origin_airport.iata,
            )
        quote = None
        if nuitee_flight_enabled():
            quote = await fetch_nuitee_flights(
                origin_airport.iata,
                dest_airport.iata,
                trip.start_date,
                trip.end_date,
            )
        outbound, inbound, fare_total, fare_currency, fare_status, number_status, schedule_status = (
            self._apply_flight_quote(outbound, inbound, quote)
        )
        return TripFlightPlanOut(
            available=True,
            enabled=True,
            origin_needed=False,
            origin_city=origin_city or origin_airport.city,
            origin_airport=self._airport_out(origin_airport),
            destination_airport=self._airport_out(dest_airport),
            outbound=outbound,
            inbound=inbound,
            fare_status=fare_status,
            flight_number_status=number_status,
            schedule_status=schedule_status,
            fare_total=fare_total,
            fare_currency=fare_currency,
        )

    def _apply_flight_quote(
        self,
        outbound: FlightLegOut,
        inbound: FlightLegOut | None,
        quote: NuiteeFlightQuote | None,
    ) -> tuple[
        FlightLegOut,
        FlightLegOut | None,
        float | None,
        str | None,
        str,
        str,
        str,
    ]:
        if quote is None:
            return outbound, inbound, None, None, "unknown", "unknown", "unknown"
        outbound = self._leg_with_quote(outbound, quote.outbound)
        if inbound is not None:
            inbound = self._leg_with_quote(inbound, quote.inbound)
        fare_total = quote.fare_total
        fare_currency = quote.fare_currency if fare_total is not None else None
        fare_status = "quoted" if fare_total is not None else "unknown"
        numbered = bool(
            (outbound.flight_number if outbound is not None else None)
            or (inbound.flight_number if inbound is not None else None)
        )
        scheduled = bool(
            (outbound.departure_at if outbound is not None else None)
            or (outbound.arrival_at if outbound is not None else None)
            or (inbound.departure_at if inbound is not None else None)
            or (inbound.arrival_at if inbound is not None else None)
        )
        return (
            outbound,
            inbound,
            fare_total,
            fare_currency,
            fare_status,
            "known" if numbered else "unknown",
            "known" if scheduled else "unknown",
        )

    def _leg_with_quote(
        self, leg: FlightLegOut, sourced: NuiteeFlightLeg | None
    ) -> FlightLegOut:
        if sourced is None:
            return leg
        return FlightLegOut(
            date=leg.date,
            origin_iata=leg.origin_iata,
            destination_iata=leg.destination_iata,
            connection_status=sourced.connection_status or leg.connection_status,
            connection_airports=list(sourced.connection_airports),
            flight_number=sourced.flight_number,
            airline=sourced.airline,
            departure_at=sourced.departure_at,
            arrival_at=sourced.arrival_at,
        )

    async def set_flight_origin(
        self,
        trip_id: UUID,
        origin_text: str,
        *,
        user_id: UUID | None,
        session_id: str | None,
        client_ip: str | None,
    ) -> TripFlightPlanOut:
        """Store a trusted origin and return the updated flight plan."""
        if not get_settings().FLIGHT_PLAN_V1_ENABLED:
            raise TripEditValidationError(
                "Flight plan is unavailable",
                code="flight_plan_unavailable",
            )
        trip = await self.get_for_access(
            trip_id, user_id=user_id, session_id=session_id
        )
        matched = match_origin_text(origin_text)
        if matched is None:
            raise TripEditValidationError(
                "Origin could not be matched to a city or airport",
                code="origin_unresolved",
            )
        await self.repo.update(
            trip.id,
            {"origin_city": matched.city, "origin_iata": matched.iata},
        )
        await self.session.commit()
        return await self.get_flight_plan(
            trip_id,
            user_id=user_id,
            session_id=session_id,
            client_ip=client_ip,
        )

    def _stretch_stays_for_centroid(
        self,
        lodging: list[Any],
        *,
        lat: float,
        lng: float,
        base_lat: float,
        base_lng: float,
        center_lat: float,
        center_lng: float,
        radius_km: float,
    ) -> list[LodgingSuggestionOut]:
        ranked = self._rank_lodging(
            lodging,
            base_lat=lat,
            base_lng=lng,
            center_lat=center_lat,
            center_lng=center_lng,
            radius_km=radius_km,
            centroids=[(lat, lng)],
            cap=None,
        )
        picks = ranked[:3]
        priced = [row for row in ranked if row.price_total is not None]
        if priced:
            cheapest = min(priced, key=lambda row: float(row.price_total or 0))
            if all(row.place_id != cheapest.place_id for row in picks):
                if picks:
                    picks[-1] = cheapest
                else:
                    picks = [cheapest]
        return [
            row.model_copy(
                update={
                    "distance_to_base_km": round(
                        haversine_km(row.lat, row.lng, base_lat, base_lng), 3
                    )
                }
            )
            for row in picks
        ]

    def _primary_stay_for_centroid(
        self,
        lodging: list[Any],
        *,
        lat: float,
        lng: float,
        base_lat: float,
        base_lng: float,
        center_lat: float,
        center_lng: float,
        radius_km: float,
    ) -> LodgingSuggestionOut | None:
        picks = self._stretch_stays_for_centroid(
            lodging,
            lat=lat,
            lng=lng,
            base_lat=base_lat,
            base_lng=base_lng,
            center_lat=center_lat,
            center_lng=center_lng,
            radius_km=radius_km,
        )
        return picks[0] if picks else None

    async def list_stay_stretches(
        self,
        trip_id: UUID,
        *,
        user_id: UUID | None,
        session_id: str | None,
    ) -> TripStayStretchesOut:
        """One primary stay per 10 km day stretch. Does not write TripPlace rows."""
        if not get_settings().STAY_STRETCH_V1_ENABLED:
            return TripStayStretchesOut(stretches=[], fallback_used=False)
        trip = await self.get_for_access(
            trip_id, user_id=user_id, session_id=session_id
        )
        (
            _dest,
            lodging,
            base_lat,
            base_lng,
            center_lat,
            center_lng,
            radius_km,
            fallback_used,
        ) = await self._load_lodging_for_trip(trip)
        centroids = self._centroids_by_day(trip)
        day_numbers = list(range(1, int(trip.days) + 1)) or sorted(centroids)
        stretches: list[StayStretchOut] = []
        stretch_start = day_numbers[0] if day_numbers else 1
        stretch_end = stretch_start
        start_centroid = centroids.get(stretch_start)

        def _close(start: int, end: int, centroid: tuple[float, float] | None) -> None:
            stays: list[LodgingSuggestionOut] = []
            if centroid is not None:
                stays = self._stretch_stays_for_centroid(
                    lodging,
                    lat=centroid[0],
                    lng=centroid[1],
                    base_lat=base_lat,
                    base_lng=base_lng,
                    center_lat=center_lat,
                    center_lng=center_lng,
                    radius_km=radius_km,
                )
            stretches.append(
                StayStretchOut(
                    start_day=start,
                    end_day=end,
                    stay=stays[0] if stays else None,
                    stays=stays,
                )
            )

        for day in day_numbers[1:]:
            centroid = centroids.get(day)
            far = (
                start_centroid is not None
                and centroid is not None
                and haversine_km(
                    start_centroid[0], start_centroid[1], centroid[0], centroid[1]
                )
                > CLUSTER_RADIUS_KM
            )
            if far:
                _close(stretch_start, stretch_end, start_centroid)
                stretch_start = day
                start_centroid = centroid
            stretch_end = day
            if start_centroid is None and centroid is not None:
                start_centroid = centroid
        if day_numbers:
            _close(stretch_start, stretch_end, start_centroid)
        return TripStayStretchesOut(stretches=stretches, fallback_used=fallback_used)

    async def set_base_from_stay(
        self,
        trip_id: UUID,
        place_id: UUID,
        user_id: UUID,
        *,
        routing: RoutingProvider | None = None,
        expected_version: int | None = None,
    ) -> Trip:
        """Set trip base from a current lodging suggestion and reoptimize days."""
        if not get_settings().LODGING_V1_ENABLED:
            raise LodgingSuggestionNotFoundError()

        trip = await self._load_owned_trip(trip_id, user_id)
        self._guard_version(trip, expected_version)
        dest = await self._dest_repo.get_by_id(trip.destination_id)
        if dest is None:
            raise NotFoundError(
                message="Destination not found",
                details={"id": str(trip.destination_id)},
            )

        stays = await self.list_stays(
            trip_id, user_id=user_id, session_id=trip.session_id
        )
        match = next((s for s in stays.suggestions if s.place_id == place_id), None)
        if match is None and get_settings().STAY_STRETCH_V1_ENABLED:
            stretches = await self.list_stay_stretches(
                trip_id, user_id=user_id, session_id=trip.session_id
            )
            for stretch in stretches.stretches:
                match = next(
                    (s for s in stretch.stays if s.place_id == place_id),
                    None,
                )
                if match is not None:
                    break
        if match is None:
            raise LodgingSuggestionNotFoundError()

        # Reload after list_stays may have committed lodging upserts.
        trip = await self._load_owned_trip(trip_id, user_id)
        self._guard_version(trip, expected_version)

        prefs = dict(trip.preferences or {})
        prefs["base_lat"] = match.lat
        prefs["base_lng"] = match.lng
        trip.preferences = prefs
        flag_modified(trip, "preferences")
        await self.session.flush()

        provider = self._routing_or(routing)
        days_with_stops = sorted(
            {
                int(tp.day_number)
                for tp in (trip.places or [])
                if (not _canonical_enabled()) or _is_routed(tp)
            }
        )
        try:
            for day in days_with_stops:
                day_stops = self._routed_for_day(trip, day)
                if not day_stops:
                    continue
                before = _snapshot_day(day_stops)
                scored = [_hydrate_scored(tp) for tp in day_stops]
                result = await self._optimize_day(
                    scored, match.lat, match.lng, provider
                )
                _reject_if_dropped(result)
                scheduled = self._schedule_mutated_day(
                    result.ordered, result.legs, preserve_order=False
                )
                self._validate_full_trip(
                    trip,
                    day,
                    _day_plan_from_scheduled(scheduled, result.legs),
                    edit_type=EditType.REOPTIMIZE_DAY,
                )
                trip = await self._persist_day_and_audit(
                    trip,
                    day,
                    scheduled=scheduled,
                    legs=result.legs,
                    ordered_for_poly=result.ordered,
                    leg_polylines=result.leg_polylines,
                    before=before,
                    edit_type=EditType.REOPTIMIZE_DAY,
                    commit=False,
                )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        loaded = await self.repo.get_with_places(trip.id)
        assert loaded is not None
        return loaded

    def build_geojson(self, trip: Trip) -> dict[str, Any]:
        """
        Build a GeoJSON FeatureCollection from an already-loaded trip.
        Points always; LineStrings when polylines decode. Never raises for None polylines.
        No network I/O.
        """
        features: list[dict[str, Any]] = []
        day_legs: dict[int, list[list[tuple[float, float]]]] = defaultdict(list)

        flag = _canonical_enabled()
        places = list(getattr(trip, "places", None) or [])
        if flag:
            places = [tp for tp in places if _is_routed(tp)]
        places.sort(key=lambda tp: (tp.day_number, tp.order_in_day))

        day_ready: dict[int, bool] = {}
        for tp in places:
            provenance = getattr(tp, "geometry_provenance", None)
            value = provenance.value if isinstance(provenance, GeometryProvenance) else provenance
            ready = value == GeometryProvenance.OSRM.value and bool(decode_polyline(tp.polyline))
            day_ready[tp.day_number] = day_ready.get(tp.day_number, True) and ready

        for tp in places:
            name: str | None = None
            lat: float | None = None
            lng: float | None = None
            place = getattr(tp, "place", None)
            if place is not None:
                name = place.name
                point = to_shape(place.location)
                lat = float(point.y)
                lng = float(point.x)

            if lat is not None and lng is not None:
                features.append(
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "Point",
                            "coordinates": [lng, lat],
                        },
                        "properties": {
                            "name": name,
                            "day": tp.day_number,
                            "order": tp.order_in_day,
                            "suggested_start_time": tp.suggested_start_time,
                            "place_id": str(tp.place_id),
                            "trip_place_id": str(tp.id),
                        },
                    }
                )

            decoded = decode_polyline(tp.polyline)
            if decoded and (not flag or day_ready.get(tp.day_number, False)):
                day_legs[tp.day_number].append(decoded)

        for day_number, legs in sorted(day_legs.items()):
            if flag and not day_ready.get(day_number, False):
                continue
            coords = _concat_day_coords(legs)
            if len(coords) < 2:
                continue
            properties: dict[str, Any] = {
                "day": day_number,
                "trip_id": str(trip.id),
            }
            if flag:
                properties["geometry_provenance"] = GeometryProvenance.OSRM.value
            features.append(
                {
                    "type": "Feature",
                    "geometry": {
                        "type": "LineString",
                        "coordinates": coords,
                    },
                    "properties": properties,
                }
            )

        return {"type": "FeatureCollection", "features": features}
