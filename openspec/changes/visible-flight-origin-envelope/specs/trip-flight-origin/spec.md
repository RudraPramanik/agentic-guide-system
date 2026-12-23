## Purpose

Defines backend behavior for optional free-text flight origin on generate, local airport-table matching, persistence, and the owner origin write after save.

## ADDED Requirements

### Requirement: Generate accepts optional origin text
`PlanRequest` MUST accept optional free-text `origin`. Empty origin MUST keep the current save path and MUST leave stored origin unset. When origin text is supplied, code MUST match it against the local airport table by IATA, airport name, or city. Persistence MUST store only a matched `origin_city` and `origin_iata`. Unreadable or ambiguous origin MUST end generate as `clarification_needed` and MUST NOT save a trip. Generate MUST NOT call IP lookup, geocoder, or flight HTTP.

#### Scenario: Dhaka stores DAC
- **WHEN** generate receives origin `Dhaka` and the airport table has one trusted Dhaka match
- **THEN** the saved trip stores origin city Dhaka and IATA DAC

#### Scenario: Garbage origin clarifies
- **WHEN** generate receives origin text that matches no airport-table place
- **THEN** the terminal event is `clarification_needed` and no trip is saved

### Requirement: Owner can set origin after save
`POST /api/v1/trips/{id}/flight-origin` MUST accept `{ "origin": "<text>" }` for a guest session owner or authenticated owner. A trusted match MUST persist origin and the response MUST be the updated flight plan. Unreadable origin MUST fail without inventing an airport. Flag off MUST reject the write.

#### Scenario: DAC fills a local trip
- **WHEN** the owner posts origin `DAC` on a dated trip whose IP origin was missing
- **THEN** the next flight read returns a route using DAC
