"""Area identity for a destination: which Wikidata entity stands for its city or area.

Two Nominatim calls, both through the geocoder gateway (shared throttle, user agent, retry):
- `lookup_entity`: the destination's own OSM object, read with `extratags` for its `wikidata` tag;
- `reverse_city`: the city that contains a point (zoom 10), for destinations that are a street, a
  bank, a cafe, or anything else without an entity of its own.

Identity comes from the Wikidata id, never from a name search. A call that could not answer raises
`AreaLookupError`, so the caller does not cache it as "no area".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from src.core.exceptions import ExternalServiceError
from src.core.observability.logging import get_logger
from src.geo.geocoder import nominatim_get

logger = get_logger(__name__)

_QID = re.compile(r"^Q[1-9]\d{0,15}$")
_OSM_TYPE_LETTER = {"node": "N", "way": "W", "relation": "R"}
_OSM_ID = re.compile(r"^\d{1,18}$")
CITY_ZOOM = 10


class AreaLookupError(Exception):
    """Nominatim could not answer (timeout, connection error, 403/429, 5xx)."""


@dataclass(frozen=True)
class AreaCandidate:
    wikidata: str
    name: str | None  # Nominatim's name for the object, a fallback label only


def osm_lookup_id(osm_place_id: object) -> str | None:
    """`node/123` as `N123` for Nominatim `lookup`. None for any other shape."""
    if not isinstance(osm_place_id, str) or "/" not in osm_place_id:
        return None
    kind, _, number = osm_place_id.strip().partition("/")
    letter = _OSM_TYPE_LETTER.get(kind.strip().lower())
    number = number.strip()
    if letter is None or not _OSM_ID.match(number):
        return None
    return f"{letter}{number}"


def _candidate_from(raw: object) -> AreaCandidate | None:
    if not isinstance(raw, dict):
        return None
    extratags = raw.get("extratags")
    qid = extratags.get("wikidata") if isinstance(extratags, dict) else None
    if not isinstance(qid, str) or not _QID.match(qid.strip().upper()):
        return None
    name = raw.get("name")
    return AreaCandidate(
        wikidata=qid.strip().upper(),
        name=name.strip() if isinstance(name, str) and name.strip() else None,
    )


async def _get(endpoint: str, params: dict[str, str | int]) -> list | dict | None:
    try:
        return await nominatim_get(endpoint, params)
    except (ExternalServiceError, httpx.HTTPError, ValueError) as exc:
        raise AreaLookupError(type(exc).__name__) from exc


async def lookup_entity(osm_place_id: object) -> AreaCandidate | None:
    """The destination's own Wikidata entity, or None when it has none (or no usable OSM id)."""
    lookup_id = osm_lookup_id(osm_place_id)
    if lookup_id is None:
        return None
    data = await _get(
        "lookup", {"osm_ids": lookup_id, "format": "jsonv2", "extratags": 1}
    )
    if not isinstance(data, list) or not data:
        return None
    return _candidate_from(data[0])


async def reverse_city(lat: float, lng: float) -> AreaCandidate | None:
    """The Wikidata entity of the city that contains the point, or None."""
    data = await _get(
        "reverse",
        {
            "lat": f"{lat:.6f}",
            "lon": f"{lng:.6f}",
            "zoom": CITY_ZOOM,
            "format": "jsonv2",
            "extratags": 1,
        },
    )
    return _candidate_from(data)
