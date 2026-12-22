## MODIFIED Requirements

### Requirement: Post-save flight plan from origin
After a trip with a start date is saved, `GET /api/v1/trips/{id}/flight-plan` MUST use stored origin when present. When stored origin is absent, it MUST try request IP. Fare, flight number, and schedule MUST stay `unknown` unless a real source returned them. When a source returned a fare, the payload MAY include `fare_total` and `fare_currency` and `fare_status` MUST be `quoted`. When a source returned a flight number, a leg MAY include `flight_number` and `flight_number_status` MUST be `known`. When a source returned times, a leg MAY include `departure_at` and `arrival_at` and `schedule_status` MUST be `known`. A leg MAY include `airline` and `connection_airports` only when the source returned them. The payload MUST NOT include a booking URL or offer id. Generate MUST NOT perform this lookup. Flag off MUST keep `available=false` and `enabled=false`.

When the flag is on and the trip has a start date but origin cannot be resolved, the read MUST return `enabled=true`, `origin_needed=true`, `available=false`, and MUST NOT invent an origin airport. When origin and destination airports are known, `available=true` and the outbound (and inbound when an end date exists) MUST name those airports.

#### Scenario: Private IP asks for origin
- **WHEN** a dated flag-on trip has no stored origin and the request IP is private or unresolved
- **THEN** the flight plan has `enabled=true`, `origin_needed=true`, `available=false`, and no origin airport

#### Scenario: Stored origin skips IP
- **WHEN** a dated trip already stores origin IATA DAC
- **THEN** the flight plan uses DAC and does not require a public IP

#### Scenario: Sourced fare is allowed
- **WHEN** flight lookup returned a display total for a resolved dated trip
- **THEN** the payload includes that total and `fare_status` `quoted`
