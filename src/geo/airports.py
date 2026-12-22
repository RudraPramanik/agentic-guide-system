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
