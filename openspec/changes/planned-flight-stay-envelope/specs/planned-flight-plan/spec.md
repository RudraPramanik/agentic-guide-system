## Purpose

Defines the post-save planned flight sketch from silent IP origin to the trip destination, with unknown fare and no booking.

## ADDED Requirements

### Requirement: Flight plan is a post-save read
`GET /api/v1/trips/{id}/flight-plan` MUST use the same ownership as trip GET. `FLIGHT_PLAN_V1_ENABLED` MUST default false. While the flag is false, the read MUST return an unavailable plan and MUST NOT call IP geolocation. Generate MUST NOT call this lookup. `PLANNER_GENERATION_TIMEOUT_SECONDS` MUST stay 45.

#### Scenario: Flag off skips lookup
- **WHEN** `FLIGHT_PLAN_V1_ENABLED` is false and a client reads the flight plan
- **THEN** the payload is unavailable and no IP geolocation HTTP runs

#### Scenario: Generate stays free of flight lookup
- **WHEN** a visitor runs planner generate
- **THEN** `src/planner/service.py` does not import airport or IP-origin modules

### Requirement: Origin comes from IP with no stored raw IP
After a trip with a validated date range is saved, the flight plan MUST resolve origin from the request IP. Loopback, private, failed lookup, or a missing city MUST omit the flight. The payload MUST show the inferred origin city or airport when resolution succeeds. The raw IP MUST NOT be stored on the trip.

#### Scenario: Unresolved IP omits the flight
- **WHEN** the request IP cannot be resolved to a city
- **THEN** the flight plan is unavailable and no origin airport is invented

### Requirement: The flight is a plan, not a booking
The plan MUST name the origin airport nearest the IP city and the destination airport nearest the trip destination, plus the start date. When an end date exists, a return leg MUST be present. Fare, flight number, and live schedule MUST stay `unknown` unless a real source returned them. The payload MUST NOT include a booking URL.

#### Scenario: Dated trip gets an outbound sketch
- **WHEN** a saved trip has a start date and both airports resolve
- **THEN** the flight plan names those airports and the start date, and fare stays unknown
