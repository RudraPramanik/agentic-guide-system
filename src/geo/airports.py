"""Nearest IATA airport lookup from the bundled OurAirports extract."""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).resolve().parent / "data" / "iata_airports.csv"


@dataclass(frozen=True)
class Airport:
    iata: str
    name: str
    city: str
    country: str
    lat: float
    lng: float


def _haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(a))


@lru_cache(maxsize=1)
def load_airports() -> tuple[Airport, ...]:
    if not _DATA.is_file():
        return ()
    rows: list[Airport] = []
    with _DATA.open(encoding="utf-8", newline="") as handle:
        for raw in csv.DictReader(handle):
            try:
                rows.append(
                    Airport(
                        iata=str(raw["iata"]).strip().upper(),
                        name=str(raw["name"]).strip(),
                        city=str(raw["city"]).strip(),
                        country=str(raw["country"]).strip(),
                        lat=float(raw["lat"]),
                        lng=float(raw["lng"]),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
    return tuple(rows)


def nearest_airport(lat: float, lng: float) -> Airport | None:
    airports = load_airports()
    if not airports:
        return None
    return min(airports, key=lambda item: _haversine_km(lat, lng, item.lat, item.lng))


def airport_by_iata(iata: str | None) -> Airport | None:
    code = (iata or "").strip().upper()
    if len(code) != 3:
        return None
    for airport in load_airports():
        if airport.iata == code:
            return airport
    return None


def _pick_city_airport(matches: tuple[Airport, ...]) -> Airport | None:
    countries = {item.country for item in matches}
    if len(countries) != 1:
        return None
    international = tuple(
        item for item in matches if "international" in item.name.casefold()
    )
    pool = international or matches
    return sorted(pool, key=lambda item: item.iata)[0]


def match_origin_text(query: str | None) -> Airport | None:
    """Match typed origin to one airport-table place. No network I/O."""
    text = (query or "").strip()
    if not text:
        return None
    airports = load_airports()
    if not airports:
        return None
    upper = text.upper()
    if len(upper) == 3 and upper.isalpha():
        return airport_by_iata(upper)
    folded = text.casefold()
    name_hits = tuple(item for item in airports if item.name.casefold() == folded)
    if len(name_hits) == 1:
        return name_hits[0]
    if len(name_hits) > 1:
        return None
    city_hits = tuple(item for item in airports if item.city.casefold() == folded)
    if not city_hits:
        return None
    return _pick_city_airport(city_hits)
