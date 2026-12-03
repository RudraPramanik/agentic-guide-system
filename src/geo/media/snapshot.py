"""Immutable copy of the Place fields the media providers read.

Providers run concurrently in `list_for_trip`. They take this snapshot, never the ORM row, so no
provider can touch the session or lazy-load a relationship from a background task.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from geoalchemy2.shape import to_shape


@dataclass(frozen=True)
class PlaceSnapshot:
    id: uuid.UUID
    name: str | None
    osm_id: str | None
    tags: dict[str, Any] = field(default_factory=dict)
    # (latitude, longitude), or None when the place has no usable point.
    point: tuple[float, float] | None = None

    @classmethod
    def from_place(cls, place: Any) -> PlaceSnapshot:
        tags = place.tags if isinstance(place.tags, dict) else {}
        return cls(
            id=place.id,
            name=place.name,
            osm_id=place.osm_id,
            tags=dict(tags),
            point=_point_of(place.location),
        )


def _point_of(location: Any) -> tuple[float, float] | None:
    if location is None:
        return None
    try:
        shape = to_shape(location)
    except (AttributeError, TypeError, ValueError):
        return None
    return (float(shape.y), float(shape.x))
