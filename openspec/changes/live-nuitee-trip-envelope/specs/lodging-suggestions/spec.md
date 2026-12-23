## MODIFIED Requirements

### Requirement: Stay suggestions are not stops
`GET /api/v1/trips/{trip_id}/stays` MUST return `ApiResponse` for a caller who may read that trip. Each suggestion MUST include `place_id`, `name`, `lat`, `lng`, `category` equal to `lodging`, `distance_to_base_km`, `price_status`, and `availability_status`. `price_status` and `availability_status` MUST stay `unknown` unless a real lodging source returned those facts. A suggestion MAY include `photo_url`, `star_rating`, `price_total`, `price_currency`, and `quote_kind` only when the lodging source returned them. When a stay total is present and the source marked the quote sandbox, `quote_kind` MUST be `sandbox`. When a stay total is present and the source did not mark sandbox, `quote_kind` MUST be `live`. The payload MUST NOT include a booking URL. Suggestions with a sourced stay total MUST rank ahead of suggestions without one. Remaining order MUST be distance to the trip base, then distance to the nearest routed day's stop centroid. The list MUST contain at most 8 items. A suggestion MUST NOT be inserted as a trip place, MUST NOT receive route geometry, and MUST NOT appear in trip GeoJSON. A place outside the query area MUST be absent. When the stored search area is missing or is not a radius, the query MUST use a disclosed fallback around the trip base, or the destination center when the trip has no base, and the payload MUST set a fallback flag. Provider failure MUST return an empty suggestion list and MUST NOT fail the trip read.

`LODGING_V1_ENABLED` MUST default to false. While it is false, this route MUST return an empty suggestion list and MUST NOT call a lodging provider. Lodging HTTP MUST NOT run inside `POST /planner/generate`.

#### Scenario: Suggestion carries an unknown price
- **WHEN** the flag is true and one lodging place lies inside the query area
- **THEN** the stays payload includes that `place_id` with `price_status` and `availability_status` both `unknown`, and the trip's place list is unchanged

#### Scenario: Suggestion is outside the route
- **WHEN** a stays response contains a lodging `place_id`
- **THEN** trip GeoJSON does not contain that place as a point or as part of a line

#### Scenario: Flag off skips the provider
- **WHEN** `LODGING_V1_ENABLED` is false and a caller reads stays
- **THEN** the suggestion list is empty and no lodging HTTP call is made

#### Scenario: Provider miss stays empty
- **WHEN** the flag is true and the lodging provider times out
- **THEN** the stays response is an empty list and the status is not 500

#### Scenario: Missing search area is disclosed
- **WHEN** the flag is true and the trip has no radius search area
- **THEN** suggestions use the fallback area and the payload marks that fallback as used

#### Scenario: Live stay total is labeled live
- **WHEN** a lodging source returned a stay total and did not mark it sandbox
- **THEN** the payload includes that total and `quote_kind` `live`
