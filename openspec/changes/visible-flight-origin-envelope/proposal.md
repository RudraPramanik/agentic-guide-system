## Why

Dated trips hide the flight plan when IP origin cannot be trusted. Parent change `visible-flight-origin-card` asks this backend to own OpenAPI for optional typed origin, a flight read that can report origin missing, and an owner origin write after save.

## What Changes

- Accept optional free-text `origin` on generate. Match it against the local airport table only. Persist validated `origin_city` and `origin_iata`. Unreadable supplied origin ends as `clarification_needed`.
- After save, `GET /api/v1/trips/{id}/flight-plan` uses stored origin when present, otherwise IP. A dated flag-on trip with missing origin returns `enabled=true` and `origin_needed=true` instead of a fully empty plan.
- `POST /api/v1/trips/{id}/flight-origin` lets the trip owner store a trusted origin and returns the updated flight plan.
- Generate still does not call IP, geocoder, flight, or airport HTTP. `PLANNER_GENERATION_TIMEOUT_SECONDS` stays 45. Flag default off.

## Capabilities

### New Capabilities

- `trip-flight-origin`: Optional origin intake, local airport-table match, persistence, post-save origin write.

### Modified Capabilities

- `planned-flight-plan`: Flight read distinguishes flag-off, origin missing, and route ready. IP is fallback only when no stored origin exists.
- `planner-sse-generate`: Optional `origin` on `PlanRequest`. Generate still does not call flight HTTP.

## Impact

- Code in `src/planner/`, `src/trips/`, `src/geo/airports.py`, one Alembic revision, `docs/FE_guide.md`, `docs/context.md`.
- Non-goals: booking, referral, live fares, Nominatim on generate, raising the generate timeout.
