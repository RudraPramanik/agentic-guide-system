## Purpose

Looks up hotels near a saved trip with Nuitée after save, and returns sourced stay-card facts without booking.

## ADDED Requirements

### Requirement: Nuitée stay lookup is post-save and fail-soft
`NUITEE_STAY_V1_ENABLED` MUST default false. The Nuitée key MUST be read only through `get_settings()`. While the flag is false or the key is empty, stay reads MUST keep the current OSM lodging path and MUST NOT call Nuitée. When the flag is true and the key is set, stay reads MAY call Nuitée after the trip is saved, using the saved trip location and, when present, the saved trip dates. Default occupancy MUST be one room and two adults. Guest nationality MUST use the source default. Generate MUST NOT call Nuitée. A Nuitée timeout, error, or empty result MUST fall back to OSM lodging, then to an empty stay result, and MUST NOT return HTTP 500.

#### Scenario: Flag off skips Nuitée
- **WHEN** `NUITEE_STAY_V1_ENABLED` is false and a caller reads stays
- **THEN** Nuitée HTTP does not run

#### Scenario: Dated trip requests rates
- **WHEN** the flag is true, the key is set, and the saved trip has start and end dates
- **THEN** stay lookup uses those dates with one room and two adults

#### Scenario: Nuitée miss falls back
- **WHEN** Nuitée times out or returns no hotel
- **THEN** the stay read uses OSM lodging or an empty stay result and the status is not 500

### Requirement: Stay cards expose only sourced facts
A shown stay MUST include `place_id` and `name`. It MUST include `photo_url`, `star_rating`, and `price_total` only when the source returned those values. A returned HTTPS photo MAY be shown. When a stay total is present, `price_status` MUST be `quoted` and `price_currency` MUST be the source currency. When the source marks the quote as sandbox, `quote_kind` MUST be `sandbox`. The payload MUST NOT include a booking URL, offer id, or the API key. Confirm-as-base MUST keep using `place_id`.

#### Scenario: Source returns name, photo, and total
- **WHEN** Nuitée returns a hotel with a name, HTTPS photo, and stay total
- **THEN** the stay payload includes those facts and `place_id`

#### Scenario: Source returns a name without a price
- **WHEN** Nuitée returns a hotel name and no stay total
- **THEN** `price_status` stays `unknown` and `price_total` is absent
