## MODIFIED Requirements

### Requirement: PlanRequest schema for generate
The system MUST provide `PlanRequest` in `src/planner/schemas.py` with fields:
`destination_id: UUID`, `raw_input: str`, optional `days: int | None`, optional `base_lat` / `base_lng: float | None`, optional `accommodation_label: str | None` (display-only), optional `travel_dates: str | None`, optional `discovery_anchor`, and optional `radius_km: float | None`.

`discovery_anchor`, when present, MUST carry `canonical_name`, `location_type`, `lat`, `lng`, and `provider` (`nominatim`, `catalog`, or `user`), and MAY carry `query` and `provider_id`. `base_lat` and `base_lng` MUST remain the trip base. They MUST NOT be overwritten from `discovery_anchor`.

A body that omits `discovery_anchor`, `radius_km`, and `travel_dates` MUST still be accepted. Generate MUST NOT call flight, airport, IP-origin, or lodging HTTP.

#### Scenario: Schema accepts blueprint PlanRequest fields
- **WHEN** a valid JSON body includes `destination_id`, `raw_input`, and optional `days`, `base_lat`, `base_lng`, `accommodation_label`
- **THEN** FastAPI/Pydantic accepts the body as `PlanRequest`

#### Scenario: An anchor does not replace the trip base
- **WHEN** a body sets `base_lat` and `base_lng` and also sets `discovery_anchor` to a different point
- **THEN** the accepted trip base is the body's `base_lat` and `base_lng`

#### Scenario: Optional travel dates are accepted
- **WHEN** a valid JSON body also includes `travel_dates`
- **THEN** FastAPI/Pydantic accepts the body as `PlanRequest`
