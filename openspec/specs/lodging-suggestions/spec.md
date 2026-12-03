# lodging-suggestions Specification

## Purpose

Suggests saved-trip stays from OSM lodging places near the trip base, without turning those places into route stops or inventing price and availability.

## Requirements

### Requirement: Lodging ingest uses the existing place row
The system MUST store a lodging candidate as a `places` row with `category` exactly `lodging`. OSM `tourism` values `hotel`, `guest_house`, and `hostel` MUST map to that category. The attraction Overpass query and its category mapping MUST stay unchanged. An empty provider result MUST yield an empty list and MUST NOT raise a server error. A lodging upsert MUST NOT create a lodging table. When an `osm_id` already belongs to a non-lodging place, the upsert MUST skip that element and MUST leave the existing category unchanged. Lodging ingest MUST NOT change `destinations.place_count`.

#### Scenario: Hotel tags become lodging
- **WHEN** a lodging fetch returns one named element tagged `tourism=hotel` with coordinates
- **THEN** the stored place has `category` `lodging` and a canonical place id

#### Scenario: Attractions stay attractions
- **WHEN** the existing attraction fetch returns a museum
- **THEN** that place is not stored as `lodging`

#### Scenario: Empty provider result
- **WHEN** the lodging provider returns no elements
- **THEN** the ingest result is an empty list and the caller receives no 500

#### Scenario: Existing attraction osm id is kept
- **WHEN** a lodging element reuses the `osm_id` of a place whose category is not `lodging`
- **THEN** that place's category is unchanged and no second row is inserted for that `osm_id`

### Requirement: Stay suggestions are not stops
`GET /api/v1/trips/{trip_id}/stays` MUST return `ApiResponse` for a caller who may read that trip. Each suggestion MUST include `place_id`, `name`, `lat`, `lng`, `category` equal to `lodging`, `distance_to_base_km`, `price_status` equal to `unknown`, and `availability_status` equal to `unknown`. The payload MUST NOT include a price, a rating, or a booking URL. Suggestions MUST be ordered by distance to the trip base, then by distance to the nearest routed day's stop centroid. The list MUST contain at most 8 items. A suggestion MUST NOT be inserted as a trip place, MUST NOT receive route geometry, and MUST NOT appear in trip GeoJSON. A place outside the query area MUST be absent. When the stored search area is missing or is not a radius, the query MUST use a disclosed fallback around the trip base, or the destination center when the trip has no base, and the payload MUST set a fallback flag. Provider failure MUST return an empty suggestion list and MUST NOT fail the trip read.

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

### Requirement: Confirming a stay sets the trip base
`POST /api/v1/trips/{trip_id}/stays/{place_id}/base` MUST require the same ownership and edit rate limit as a day edit. While `LODGING_V1_ENABLED` is false, the route MUST respond 404 and MUST NOT change the trip. While the flag is true, the place MUST be one of the current stay suggestions. Success MUST set the trip base to that place's coordinates, MUST reoptimize existing routed days, and MUST NOT insert the place as a stop. The success body MUST be `ApiResponse` of the updated trip. A failed reoptimize MUST leave the previous base and route in place. While `CANONICAL_TRIP_V2_ENABLED` is true, a stale trip version MUST be HTTP 409 `trip_version_conflict` and MUST NOT change the base. While that flag is false, a version header MUST NOT change the edit rules. Not calling this route MUST leave the base and the route unchanged.

#### Scenario: Confirm moves the base and keeps the stay off the route
- **WHEN** the owner confirms a current suggestion
- **THEN** the trip base matches that place's coordinates, routed days are reoptimized, and the place is still not a trip stop

#### Scenario: Decline leaves the route
- **WHEN** the owner does not call the confirm route
- **THEN** the trip base and the routed stops stay as they were

#### Scenario: Flag off does not confirm
- **WHEN** `LODGING_V1_ENABLED` is false and a caller posts the confirm route
- **THEN** the response is 404 and the trip is unchanged

#### Scenario: Unknown suggestion is rejected
- **WHEN** the place is not in the current suggestion list
- **THEN** the trip base is unchanged

### Requirement: Lodging stays out of attraction supply
The public place list, readiness V2 input, the place-summary enrich job, and the vector index job MUST omit rows whose category is `lodging`. A lodging row MUST NOT be selectable as a generated stop through those paths. The existing add-stop route MAY still add a lodging `place_id` when the client sends that id explicitly.

#### Scenario: Place list hides lodging
- **WHEN** a destination has both an attraction and a lodging place
- **THEN** the public place list contains the attraction and omits the lodging place

#### Scenario: Enrich and index skip lodging
- **WHEN** the summary enrich job and the vector index job run for a destination that has a lodging place with no summary
- **THEN** that lodging place is not summarized and is not indexed
