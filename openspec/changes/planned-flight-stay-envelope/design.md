## Context

See proposal.md. Generate is one LangGraph planner with a 45s ceiling. Slice 9 already suggests OSM lodging after save. Trips store a day count and no calendar range. There is no flight domain.

## Goals / Non-Goals

**Goals:**
- Optional `travel_dates` on generate; persist validated `start_date` / `end_date`.
- Post-save `GET /api/v1/trips/{id}/flight-plan` and `GET /api/v1/trips/{id}/stay-stretches`.
- Flags default off. Generate stays free of flight and lodging HTTP.

**Non-Goals:**
- Booking, referral, live fares, raising the generate timeout.

## Decisions

### 1. Code validates dates after preference parse
`parse_preferences` still runs the existing model call. `parse_travel_dates` then accepts only a real calendar range from `travel_dates` and dates written in `raw_input`. Unreadable supplied text sets `needs_clarification` and the graph ends before the tool loop.

### 2. Flight and stay reads stay on TripService
Routers call `TripService`. IP lookup and nearest-airport matching live in `src/geo/`. Generate does not import those modules. Flag off returns unavailable/empty payloads with no HTTP.

### 3. Stretch radius reuses `CLUSTER_RADIUS_KM` (10 km)
Day centroids come from routed stops. One primary lodging suggestion is chosen nearest the stretch start centroid. Slice 9 `GET /stays` stays available.

### 4. TripOut dates omit when null
`start_date` and `end_date` appear on `TripOut` only when set, matching the discovery-anchor omit-null pattern.

## Risks / Trade-offs

- [Localhost IP] → Flight omitted; itinerary stays usable.
- [No free route list] → Connection stays `unknown`; never invent a flight number.

## Migration Plan

1. Alembic adds nullable `trips.start_date` / `end_date`.
2. Ship flags default false.
3. Rollback is flag-off plus downgrade of the two columns.
