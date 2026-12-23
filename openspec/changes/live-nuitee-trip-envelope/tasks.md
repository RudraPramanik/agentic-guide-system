## 1. Settings and OpenAPI

- [x] 1.1 Add `NUITEE_FLIGHT_V1_ENABLED=false` and flight timeout/adult defaults on `Settings` and `.env.example`. Reuse `NUITEE_API_KEY` through `get_settings()`. Leave `PLANNER_GENERATION_TIMEOUT_SECONDS` at 45. Do not commit `.env`.
- [x] 1.2 Extend `TripFlightPlanOut` and `FlightLegOut` with optional sourced fare, flight number, schedule, airline, and connection fields. Keep unknown status copy when a fact is missing. Keep live hotel `quote_kind`.

## 2. Post-save lookup

- [x] 2.1 Add Nuitée flight rates lookup in `src/geo/nuitee.py`. Default one adult. Fail soft to no journey.
- [x] 2.2 After save, a dated resolved flight plan may call that lookup. Keep live hotel lookup and OSM fallback. Generate MUST NOT call Nuitée.
- [x] 2.3 Return sourced flight facts only when present. Keep offer ids off the payload. Flags default off.

## 3. Docs and tests

- [x] 3.1 Update `docs/FE_guide.md` and `docs/context.md`. Add flight-plan and Nuitée tests for flag-off, sourced facts, empty search, and generate isolation.
