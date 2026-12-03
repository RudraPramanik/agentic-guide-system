"""Destinations HTTP router — public catalog search, resolve, readiness, and prepare."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database.session import get_db
from src.core.responses import ApiResponse
from src.destinations.dependencies import rate_limit_destinations_prepare
from src.destinations.schemas import (
    DestinationOut,
    DestinationPrepareOut,
    DestinationReadinessOut,
    DestinationResolveOut,
    PrepareIn,
)
from src.destinations.media_service import DestinationMediaService
from src.destinations.service import DestinationService
from src.trips.schemas import DestinationMediaOut

router = APIRouter(prefix="/api/v1/destinations", tags=["destinations"])


@router.get("/search")
async def search_destinations(
    q: str = Query(min_length=2, max_length=200),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[list[DestinationOut]]:
    """DB-first search with Nominatim cache-aside fallback."""
    results = await DestinationService(db).search(q)
    return ApiResponse(data=[DestinationOut.model_validate(d) for d in results])


@router.get("/resolve")
async def resolve_destination(
    q: str = Query(min_length=2, max_length=200),
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[DestinationResolveOut]:
    """Search-first resolve: single destination, hub HITL, or ambiguous candidates."""
    result = await DestinationService(db).resolve(q)
    return ApiResponse(data=result)


@router.get("/{destination_id}/readiness")
async def get_destination_readiness(
    destination_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    days: int = Query(default=1, ge=1, le=30),
) -> ApiResponse[DestinationReadinessOut]:
    """Readiness score. Optional days defaults to 1. Response fields are unchanged."""
    return ApiResponse(
        data=await DestinationService(db).get_readiness(destination_id, days=days)
    )


@router.get("/{destination_id}/media")
async def get_destination_media(
    destination_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> ApiResponse[DestinationMediaOut]:
    """One credited photo of the destination's city or area (public, optional, fail-soft).

    Empty `items` is a normal answer: no photo, media disabled, or not resolved yet.
    A `pexels` source is a stock photo. Never on the generate path.
    """
    return ApiResponse(data=await DestinationMediaService(db).get(destination_id))


@router.post("/{destination_id}/prepare")
async def prepare_destination(
    destination_id: uuid.UUID,
    response: Response,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(rate_limit_destinations_prepare),
    body: PrepareIn | None = None,
) -> ApiResponse[DestinationPrepareOut]:
    """Public Overpass seed kickoff. 200 if already at floor; 202 if scrape started."""
    payload = body or PrepareIn()
    result = await DestinationService(db).prepare(
        destination_id,
        radius_km=payload.radius_km,
    )
    response.status_code = 200 if result.status == "ready" else 202
    return ApiResponse(data=result)
