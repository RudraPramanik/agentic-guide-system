"""Trips HTTP router — CRUD + GeoJSON + claim (P6.3) + day-edit (P7.3)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.router import COOKIE_SESSION
from src.config import get_settings
from src.core.database.session import get_db
from src.core.pagination import PageParams, PaginatedResponse, paginate
from src.core.responses import ApiResponse
from src.core.security.jwt import TokenPayload
from src.core.security.permissions import optional_auth, require_auth
from src.trips.dependencies import rate_limit_trip_edit
from src.trips.exceptions import TripEditValidationError
from src.trips.schemas import (
    AddStopIn,
    ConfirmStayBaseIn,
    ReorderStopsIn,
    FlightOriginIn,
    TripFlightPlanOut,
    TripOut,
    TripPlaceMediaOut,
    TripStayStretchesOut,
    TripStaysOut,
)
from src.trips.service import TripService

router = APIRouter(prefix="/api/v1/trips", tags=["trips"])


def _parse_if_match(header: str | None) -> int | None:
    if header is None or not str(header).strip():
        return None
    token = str(header).strip()
    if token.startswith("W/"):
        token = token[2:].strip()
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        token = token[1:-1]
    try:
        return int(token)
    except ValueError as exc:
        raise TripEditValidationError(
            "If-Match must be an integer trip version",
            code="invalid_if_match",
        ) from exc


def _expected_version(if_match: str | None, body_version: int | None) -> int | None:
    if not get_settings().CANONICAL_TRIP_V2_ENABLED:
        return None
    header = _parse_if_match(if_match)
    if header is not None and body_version is not None and header != body_version:
        raise TripEditValidationError(
            "If-Match and expected_version disagree",
            code="version_header_mismatch",
        )
    return header if header is not None else body_version


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    return forwarded.split(",")[0].strip() or (
        request.client.host if request.client else "unknown"
    )


def _set_etag(response: Response, trip: object) -> None:
    if not get_settings().CANONICAL_TRIP_V2_ENABLED:
        return
    version = getattr(trip, "version", None)
    if version is None:
        return
    response.headers["ETag"] = f'"{int(version)}"'


@router.get("")
async def list_trips(
    params: PageParams = Depends(),
    payload: TokenPayload = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
) -> PaginatedResponse[TripOut]:
    """Paginated trips for the authenticated user."""
    trips, total = await TripService(db).list_for_user(payload.user_id, params)
    return paginate([TripOut.from_trip(t) for t in trips], total, params)


@router.get("/{trip_id}")
async def get_trip(
    trip_id: uuid.UUID,
    request: Request,
    response: Response,
    payload: TokenPayload | None = Depends(optional_auth),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripOut]:
    """Single trip — optional_auth + ownership (guest session or owner)."""
    session_id = request.cookies.get(COOKIE_SESSION)
    user_id = payload.user_id if payload else None
    trip = await TripService(db).get_for_access(
        trip_id, user_id=user_id, session_id=session_id
    )
    _set_etag(response, trip)
    return ApiResponse(data=TripOut.from_trip(trip))


@router.get("/{trip_id}/geojson")
async def get_trip_geojson(
    trip_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Public GeoJSON FeatureCollection for map renderers (geojson.io).
    Intentional envelope exception — not wrapped in ApiResponse.
    """
    svc = TripService(db)
    trip = await svc.get_trip_or_404(trip_id)
    return svc.build_geojson(trip)


@router.delete("/{trip_id}", status_code=204)
async def delete_trip(
    trip_id: uuid.UUID,
    request: Request,
    payload: TokenPayload = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
) -> Response:
    # DELETE requires full auth even though GET allows guest ownership —
    # intentional: no anonymous destructive actions.
    session_id = request.cookies.get(COOKIE_SESSION)
    await TripService(db).soft_delete_for_user(
        trip_id, payload.user_id, session_id=session_id
    )
    return Response(status_code=204)


@router.post("/{trip_id}/claim")
async def claim_trip(
    trip_id: uuid.UUID,
    request: Request,
    payload: TokenPayload = Depends(require_auth),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripOut]:
    """Claim an anonymous trip after login (session must match; unclaimed only)."""
    session_id = request.cookies.get(COOKIE_SESSION) or ""
    trip = await TripService(db).claim_trip(trip_id, payload.user_id, session_id)
    return ApiResponse(data=TripOut.from_trip(trip))


@router.patch("/{trip_id}/days/{day}/stops/reorder")
async def reorder_day_stops(
    trip_id: uuid.UUID,
    day: int,
    body: ReorderStopsIn,
    response: Response,
    payload: TokenPayload = Depends(rate_limit_trip_edit),
    db: AsyncSession = Depends(get_db),
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> ApiResponse[TripOut]:
    trip = await TripService(db).reorder_stops(
        trip_id,
        day,
        body.place_ids,
        payload.user_id,
        expected_version=_expected_version(if_match, body.expected_version),
    )
    _set_etag(response, trip)
    return ApiResponse(data=TripOut.from_trip(trip))


@router.delete("/{trip_id}/days/{day}/stops/{place_id}")
async def remove_day_stop(
    trip_id: uuid.UUID,
    day: int,
    place_id: uuid.UUID,
    response: Response,
    payload: TokenPayload = Depends(rate_limit_trip_edit),
    db: AsyncSession = Depends(get_db),
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> ApiResponse[TripOut]:
    trip = await TripService(db).remove_stop(
        trip_id,
        day,
        place_id,
        payload.user_id,
        expected_version=_expected_version(if_match, None),
    )
    _set_etag(response, trip)
    return ApiResponse(data=TripOut.from_trip(trip))


@router.post("/{trip_id}/days/{day}/stops")
async def add_day_stop(
    trip_id: uuid.UUID,
    day: int,
    body: AddStopIn,
    response: Response,
    payload: TokenPayload = Depends(rate_limit_trip_edit),
    db: AsyncSession = Depends(get_db),
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> ApiResponse[TripOut]:
    trip = await TripService(db).add_stop(
        trip_id,
        day,
        body.place_id,
        payload.user_id,
        expected_version=_expected_version(if_match, body.expected_version),
    )
    _set_etag(response, trip)
    return ApiResponse(data=TripOut.from_trip(trip))


@router.post("/{trip_id}/days/{day}/reoptimize")
async def reoptimize_day(
    trip_id: uuid.UUID,
    day: int,
    response: Response,
    payload: TokenPayload = Depends(rate_limit_trip_edit),
    db: AsyncSession = Depends(get_db),
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> ApiResponse[TripOut]:
    trip = await TripService(db).reoptimize_day(
        trip_id,
        day,
        payload.user_id,
        expected_version=_expected_version(if_match, None),
    )
    _set_etag(response, trip)
    return ApiResponse(data=TripOut.from_trip(trip))


@router.get("/{trip_id}/flight-plan")
async def get_trip_flight_plan(
    trip_id: uuid.UUID,
    request: Request,
    payload: TokenPayload | None = Depends(optional_auth),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripFlightPlanOut]:
    """Planned flight sketch. Unavailable when FLIGHT_PLAN_V1_ENABLED is false."""
    session_id = request.cookies.get(COOKIE_SESSION)
    user_id = payload.user_id if payload else None
    data = await TripService(db).get_flight_plan(
        trip_id,
        user_id=user_id,
        session_id=session_id,
        client_ip=_client_ip(request),
    )
    return ApiResponse(data=data)


@router.post("/{trip_id}/flight-origin")
async def set_trip_flight_origin(
    trip_id: uuid.UUID,
    body: FlightOriginIn,
    request: Request,
    payload: TokenPayload | None = Depends(optional_auth),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripFlightPlanOut]:
    """Store a trusted origin for the planned flight card."""
    session_id = request.cookies.get(COOKIE_SESSION)
    user_id = payload.user_id if payload else None
    data = await TripService(db).set_flight_origin(
        trip_id,
        body.origin,
        user_id=user_id,
        session_id=session_id,
        client_ip=_client_ip(request),
    )
    return ApiResponse(data=data)


@router.get("/{trip_id}/stay-stretches")
async def get_trip_stay_stretches(
    trip_id: uuid.UUID,
    request: Request,
    payload: TokenPayload | None = Depends(optional_auth),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripStayStretchesOut]:
    """Clustered stay stretches. Empty when STAY_STRETCH_V1_ENABLED is false."""
    session_id = request.cookies.get(COOKIE_SESSION)
    user_id = payload.user_id if payload else None
    data = await TripService(db).list_stay_stretches(
        trip_id, user_id=user_id, session_id=session_id
    )
    return ApiResponse(data=data)


@router.get("/{trip_id}/stays")
async def get_trip_stays(
    trip_id: uuid.UUID,
    request: Request,
    payload: TokenPayload | None = Depends(optional_auth),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[TripStaysOut]:
    """Suggested lodging near the trip base. Empty when LODGING_V1_ENABLED is false."""
    session_id = request.cookies.get(COOKIE_SESSION)
    user_id = payload.user_id if payload else None
    data = await TripService(db).list_stays(
        trip_id, user_id=user_id, session_id=session_id
    )
    return ApiResponse(data=data)


@router.post("/{trip_id}/stays/{place_id}/base")
async def confirm_stay_as_base(
    trip_id: uuid.UUID,
    place_id: uuid.UUID,
    response: Response,
    body: ConfirmStayBaseIn = ConfirmStayBaseIn(),
    payload: TokenPayload = Depends(rate_limit_trip_edit),
    db: AsyncSession = Depends(get_db),
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> ApiResponse[TripOut]:
    """Confirm one lodging suggestion as the trip base and reoptimize routed days."""
    expected = _expected_version(if_match, body.expected_version)
    trip = await TripService(db).set_base_from_stay(
        trip_id,
        place_id,
        payload.user_id,
        expected_version=expected,
    )
    _set_etag(response, trip)
    return ApiResponse(data=TripOut.from_trip(trip))


@router.get("/{trip_id}/media")
async def get_trip_media(
    trip_id: uuid.UUID,
    request: Request,
    payload: TokenPayload | None = Depends(optional_auth),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[TripPlaceMediaOut]]:
    """Credited media for routed stops. Empty items when MEDIA_ENRICH_ENABLED is false."""
    from src.places.media_service import PlaceMediaService

    session_id = request.cookies.get(COOKIE_SESSION)
    user_id = payload.user_id if payload else None
    data = await PlaceMediaService(db).list_for_trip(
        trip_id, user_id=user_id, session_id=session_id
    )
    return ApiResponse(data=data)
