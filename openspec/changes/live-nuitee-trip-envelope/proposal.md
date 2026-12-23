## Why

Hotel cards already load after save, but production quotes must be labeled live, and the flight plan still returns unknown fare, flight number, and schedule. Parent change `live-nuitee-trip-cards` asks this backend to own OpenAPI for live hotel totals and post-save Nuitée flight facts.

## What Changes

- Stay reads keep Nuitée when `NUITEE_STAY_V1_ENABLED` and `NUITEE_API_KEY` allow it. A production total sets `quote_kind` to `live`. A sandbox-marked total stays `sandbox`.
- After save, a dated flight plan with resolved origin and destination airports may call Nuitée flight rates when `NUITEE_FLIGHT_V1_ENABLED` is true and the same key is set. Default occupancy is one adult. Currency uses `NUITEE_CURRENCY`.
- `GET /api/v1/trips/{id}/flight-plan` keeps the route card. It adds sourced `fare_total`, `fare_currency`, and per-leg `flight_number`, `airline`, `departure_at`, `arrival_at`, and `connection_airports` only when the source returned them. Missing facts keep unknown status copy. Offer ids stay off the payload.
- Generate still does not call lodging or flight HTTP. `PLANNER_GENERATION_TIMEOUT_SECONDS` stays 45. Flags default off. `.env` is not committed.

## Capabilities

### New Capabilities

- `nuitee-flight-lookup`: Post-save Nuitée flight rates, cheapest sourced journey, fail-soft unknown copy.

### Modified Capabilities

- `lodging-suggestions`: A live stay total sets `quote_kind` to `live`. Sandbox quotes stay labeled.
- `stay-stretches`: Stretch stays use the same live or sandbox quote labeling.
- `planned-flight-plan`: A dated resolved flight plan may include sourced fare, flight number, schedule, airline, and connections.
- `planner-sse-generate`: Generate still does not call Nuitée hotels or flights.

## Impact

- Code in `src/geo/nuitee.py`, `src/trips/`, `src/config.py`, `docs/FE_guide.md`, `docs/context.md`.
- Non-goals: checkout, prebook, payment, booking URLs, raising the generate timeout, committing secrets.
