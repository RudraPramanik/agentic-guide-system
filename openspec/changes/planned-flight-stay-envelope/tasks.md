## 1. Dates

- [x] 1.1 Accept optional `travel_dates` on `PlanRequest`, parse and validate a range, persist `start_date`/`end_date`, and clarify when supplied dates cannot be trusted. Empty dates keep the day-count path.

## 2. Flight plan

- [x] 2.1 Add `FLIGHT_PLAN_V1_ENABLED` default false and `GET /api/v1/trips/{id}/flight-plan`. Resolve silent IP origin and nearest airports after save. Fare and flight number stay unknown. Generate MUST NOT call this lookup.

## 3. Stay stretches

- [x] 3.1 Add `STAY_STRETCH_V1_ENABLED` default false and `GET /api/v1/trips/{id}/stay-stretches`. Group days within 10 km and return one primary lodging suggestion per stretch. Price stays unknown. Stays stay off the route and GeoJSON.

## 4. Docs and proof

- [x] 4.1 Keep `PLANNER_GENERATION_TIMEOUT_SECONDS` at 45. Update `docs/FE_guide.md` and `docs/context.md`. Add tests for dates, flight-plan, and stay-stretches.
