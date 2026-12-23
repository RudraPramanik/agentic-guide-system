## Context

See proposal.md. Dates already persist on the trip. Flight plan currently resolves silent IP origin and returns unavailable when that fails. Generate already parses dates in `parse_preferences` with no extra HTTP.

## Goals / Non-Goals

**Goals:**
- Optional `origin` on generate; persist `origin_city` / `origin_iata`.
- Flight read states: flag off, origin needed, route ready.
- Owner `POST /flight-origin`.

**Non-Goals:**
- Booking, Nominatim on generate, raising the timeout.

## Decisions

### 1. Local airport table only
`match_origin_text` in `src/geo/airports.py` matches IATA, exact airport name, or exact city. A city in more than one country is ambiguous and clarifies. One country with several airports picks the international airport when present, otherwise the first IATA.

### 2. Flight plan fields
Add `enabled` and `origin_needed` to `TripFlightPlanOut`. Keep `available` as route-ready so flag-off stays `available=false`.

### 3. Guest owners can write origin
`POST /api/v1/trips/{id}/flight-origin` uses optional auth plus the same ownership check as GET flight-plan, because guests own generated trips.

## Risks / Trade-offs

- [London is ambiguous] → Clarify; do not pick a country.
- [Docker private IP] → `origin_needed=true`; itinerary stays usable.

## Migration Plan

1. Alembic adds nullable `trips.origin_city` and `trips.origin_iata`.
2. Flag stays default false.
3. Rollback is flag-off plus downgrade of the two columns.
