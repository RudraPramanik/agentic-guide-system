"""Trip domain Pydantic schemas."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from geoalchemy2.shape import to_shape
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer
from sqlalchemy.orm import attributes

from src.config import get_settings
from src.trips.models import GeometryProvenance, StopStatus, Trip, TripPlace, TripStatus


class TripPlaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    place_id: uuid.UUID
    day_number: int
    order_in_day: int
    travel_time_min: int
    visit_duration_min: int
    suggested_start_time: str | None = None
    arrival_note: str | None = None
    polyline: str | None = None
    stop_status: StopStatus | None = None
    geometry_provenance: GeometryProvenance | None = None
    name: str | None = None
    lat: float | None = None
    lng: float | None = None

    @classmethod
    def from_trip_place(cls, trip_place: TripPlace) -> TripPlaceOut:
        name: str | None = None
        lat: float | None = None
        lng: float | None = None
        place = getattr(trip_place, "place", None)
        if place is not None:
            name = place.name
            point = to_shape(place.location)
            lat = float(point.y)
            lng = float(point.x)
        return cls(
            id=trip_place.id,
            place_id=trip_place.place_id,
            day_number=trip_place.day_number,
            order_in_day=trip_place.order_in_day,
            travel_time_min=trip_place.travel_time_min,
            visit_duration_min=trip_place.visit_duration_min,
            suggested_start_time=trip_place.suggested_start_time,
            arrival_note=trip_place.arrival_note,
            polyline=trip_place.polyline,
            stop_status=getattr(trip_place, "stop_status", None),
            geometry_provenance=getattr(trip_place, "geometry_provenance", None),
            name=name,
            lat=lat,
            lng=lng,
        )


class TripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    session_id: str
    destination_id: uuid.UUID
    days: int
    start_date: date | None = None
    end_date: date | None = None
    origin_city: str | None = None
    origin_iata: str | None = None
    preferences: dict = Field(default_factory=dict)
    discovery_anchor: dict | None = None
    search_area: dict | None = None
    status: TripStatus
    version: int | None = None
    created_at: datetime
    updated_at: datetime
    places: list[TripPlaceOut] = Field(default_factory=list)

    @model_serializer(mode="wrap")
    def _serialize(self, serializer):
        """Omit null discovery_anchor / search_area so flag-off JSON does not grow."""
        data = serializer(self)
        if isinstance(data, dict):
            if data.get("discovery_anchor") is None:
                data.pop("discovery_anchor", None)
            if data.get("search_area") is None:
                data.pop("search_area", None)
            if data.get("start_date") is None:
                data.pop("start_date", None)
            if data.get("end_date") is None:
                data.pop("end_date", None)
            if data.get("origin_city") is None:
                data.pop("origin_city", None)
            if data.get("origin_iata") is None:
                data.pop("origin_iata", None)
            if not get_settings().CANONICAL_TRIP_V2_ENABLED:
                data.pop("version", None)
                for place in data.get("places") or []:
                    if isinstance(place, dict):
                        place.pop("stop_status", None)
                        place.pop("geometry_provenance", None)
        return data

    @classmethod
    def from_trip(cls, trip: Trip) -> TripOut:
        # Avoid async MissingGreenlet when places were not eagerly loaded (e.g. list).
        state = attributes.instance_state(trip)
        if "places" in state.unloaded:
            place_outs: list[TripPlaceOut] = []
        else:
            place_outs = [
                TripPlaceOut.from_trip_place(tp)
                for tp in (getattr(trip, "places", None) or [])
            ]
        return cls(
            id=trip.id,
            user_id=trip.user_id,
            session_id=trip.session_id,
            destination_id=trip.destination_id,
            days=trip.days,
            start_date=getattr(trip, "start_date", None),
            end_date=getattr(trip, "end_date", None),
            origin_city=getattr(trip, "origin_city", None),
            origin_iata=getattr(trip, "origin_iata", None),
            preferences=trip.preferences or {},
            discovery_anchor=getattr(trip, "discovery_anchor", None),
            search_area=getattr(trip, "search_area", None),
            status=trip.status,
            version=getattr(trip, "version", None),
            created_at=trip.created_at,
            updated_at=trip.updated_at,
            places=place_outs,
        )


class ReorderStopsIn(BaseModel):
    place_ids: list[uuid.UUID]
    expected_version: int | None = None


class AddStopIn(BaseModel):
    place_id: uuid.UUID
    expected_version: int | None = None


class LodgingSuggestionOut(BaseModel):
    place_id: uuid.UUID
    name: str
    lat: float
    lng: float
    category: str = "lodging"
    distance_to_base_km: float
    price_status: str = "unknown"
    availability_status: str = "unknown"
    photo_url: str | None = None
    star_rating: float | None = None
    price_total: float | None = None
    price_currency: str | None = None
    quote_kind: str = "unknown"


class TripStaysOut(BaseModel):
    suggestions: list[LodgingSuggestionOut] = Field(default_factory=list)
    fallback_used: bool = False


class AirportOut(BaseModel):
    iata: str
    name: str
    city: str


class FlightLegOut(BaseModel):
    date: date
    origin_iata: str
    destination_iata: str
    connection_status: str = "unknown"
    connection_airports: list[str] = Field(default_factory=list)
    flight_number: str | None = None
    airline: str | None = None
    departure_at: str | None = None
    arrival_at: str | None = None


class TripFlightPlanOut(BaseModel):
    available: bool = False
    enabled: bool = False
    origin_needed: bool = False
    origin_city: str | None = None
    origin_airport: AirportOut | None = None
    destination_airport: AirportOut | None = None
    outbound: FlightLegOut | None = None
    inbound: FlightLegOut | None = None
    fare_status: str = "unknown"
    flight_number_status: str = "unknown"
    schedule_status: str = "unknown"
    fare_total: float | None = None
    fare_currency: str | None = None


class FlightOriginIn(BaseModel):
    origin: str = Field(min_length=1, max_length=120)


class StayStretchOut(BaseModel):
    start_day: int
    end_day: int
    stay: LodgingSuggestionOut | None = None
    stays: list[LodgingSuggestionOut] = Field(default_factory=list)


class TripStayStretchesOut(BaseModel):
    stretches: list[StayStretchOut] = Field(default_factory=list)
    fallback_used: bool = False


class PlaceMediaOut(BaseModel):
    url: str
    source: str
    attribution: str
    fetched_at: datetime

    @field_validator("url")
    @classmethod
    def _https_without_credentials(cls, value: str) -> str:
        # Scheme and credentials only. The host allowlist is applied on read, before this.
        from src.geo.media.url_policy import scheme_userinfo_rejection

        reason = scheme_userinfo_rejection(value)
        if reason is not None:
            raise ValueError(f"media url rejected: {reason}")
        return value


class TripPlaceMediaOut(BaseModel):
    place_id: uuid.UUID
    items: list[PlaceMediaOut] = Field(default_factory=list)


class DestinationMediaOut(BaseModel):
    """`GET /destinations/{id}/media`: at most one credited photo of the destination's area.

    `area_name` names what the photo shows (the English label of the city or area), and is null
    when there is no photo. An item whose `source` is `pexels` is a stock photo.
    """

    area_name: str | None = None
    items: list[PlaceMediaOut] = Field(default_factory=list)


class ConfirmStayBaseIn(BaseModel):
    expected_version: int | None = None
