## Purpose

Looks up Nuitée flight rates after a dated trip is saved, and returns only sourced journey facts.

## ADDED Requirements

### Requirement: Nuitée flight lookup is post-save and fail-soft
`NUITEE_FLIGHT_V1_ENABLED` MUST default false. The Nuitée key MUST be read only through `get_settings()`. While the flag is false or the key is empty, the flight-plan read MUST keep the current route card and MUST NOT call Nuitée flights. When the flag is true, the key is set, and origin and destination airports are known, the flight-plan read MAY call `POST /flights/rates` with the saved dates. Default occupancy MUST be one adult. Currency MUST use `NUITEE_CURRENCY`. Generate MUST NOT call Nuitée flights. A timeout, error, or empty journey list MUST keep the route card and unknown fare, flight number, and schedule, and MUST NOT return HTTP 500.

#### Scenario: Flag off skips flight search
- **WHEN** `NUITEE_FLIGHT_V1_ENABLED` is false and a caller reads a dated flight plan
- **THEN** Nuitée flight HTTP does not run

#### Scenario: Empty search keeps unknown copy
- **WHEN** flight lookup returns no journey
- **THEN** the route card stays available and fare, flight number, and schedule stay unknown

### Requirement: Flight payload exposes only sourced facts
The adapter MUST choose the cheapest journey that has a display total when one exists. The public payload MUST NOT include an offer id, booking URL, or the API key. Fare, flight number, schedule, airline, and connection airports MUST appear only when the source returned them.

#### Scenario: Source returns a priced connecting journey
- **WHEN** Nuitée returns a journey with a display total, flight numbers, times, airline, and a connection airport
- **THEN** the flight plan includes those facts and omits the offer id
