## MODIFIED Requirements

### Requirement: Post-save flight plan from origin
After a trip with a start date is saved, `GET /api/v1/trips/{id}/flight-plan` MUST use stored origin when present. When stored origin is absent, it MUST try request IP. Fare, flight number, and schedule MUST stay `unknown` unless a real source returned them. The payload MUST NOT include a booking URL. Generate MUST NOT perform this lookup. Flag off MUST keep `available=false` and `enabled=false`.

When the flag is on and the trip has a start date but origin cannot be resolved, the read MUST return `enabled=true`, `origin_needed=true`, `available=false`, and MUST NOT invent an origin airport. When origin and destination airports are known, `available=true` and the outbound (and inbound when an end date exists) MUST name those airports.

#### Scenario: Private IP asks for origin
- **WHEN** a dated flag-on trip has no stored origin and the request IP is private or unresolved
- **THEN** the flight plan has `enabled=true`, `origin_needed=true`, `available=false`, and no origin airport

#### Scenario: Stored origin skips IP
- **WHEN** a dated trip already stores origin IATA DAC
- **THEN** the flight plan uses DAC and does not require a public IP
