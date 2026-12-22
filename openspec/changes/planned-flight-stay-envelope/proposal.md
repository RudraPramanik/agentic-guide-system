## Why

Saved trips have a day count and no calendar range, so a planned flight and date-aligned stays cannot be honest. Parent change `planned-flight-stay-plan` asks this backend to own the OpenAPI for free-text dates, post-save flight sketches, and clustered stays.

## What Changes

- Accept optional free-text `travel_dates` on generate. Persist validated `start_date` and `end_date` on the trip. Unreadable supplied dates end as `clarification_needed`.
- After save, `GET /api/v1/trips/{id}/flight-plan` resolves silent IP origin and nearest airports. Fare and flight number stay unknown. Flag default off. Generate does not call this lookup.
- After save, `GET /api/v1/trips/{id}/stay-stretches` groups days within 10 km and returns one primary lodging suggestion per stretch. Flag default off.
- `PLANNER_GENERATION_TIMEOUT_SECONDS` stays 45.

## Capabilities

### New Capabilities

- `trip-travel-dates`: Free-text date intake, validation, persistence, clarification.
- `planned-flight-plan`: Post-save flight sketch from IP origin.
- `stay-stretches`: Post-save stay stretches from day centroids.

### Modified Capabilities

- `planner-sse-generate`: Optional `travel_dates` on `PlanRequest`. Generate still does not call flight or lodging HTTP.

## Impact

- Code in `src/planner/`, `src/trips/`, `src/geo/`, `src/config.py`, one Alembic revision, `docs/FE_guide.md`, `docs/context.md`.
- Non-goals: booking, referral, live fares, raising the generate timeout.
