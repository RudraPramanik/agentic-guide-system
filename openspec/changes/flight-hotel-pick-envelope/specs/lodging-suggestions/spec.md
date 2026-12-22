## MODIFIED Requirements

### Requirement: Confirming a stay sets the trip base
`POST /api/v1/trips/{trip_id}/stays/{place_id}/base` MUST require the same ownership and edit rate limit as a day edit. While `LODGING_V1_ENABLED` is false, the route MUST respond 404 and MUST NOT change the trip. While the flag is true, the place MUST be one of the current stay suggestions or one of the current stay-stretch picks. Success MUST set the trip base to that place's coordinates, MUST reoptimize existing routed days, and MUST NOT insert the place as a stop. The success body MUST be `ApiResponse` of the updated trip. A failed reoptimize MUST leave the previous base and route in place. While `CANONICAL_TRIP_V2_ENABLED` is true, a stale trip version MUST be HTTP 409 `trip_version_conflict` and MUST NOT change the base. While that flag is false, a version header MUST NOT change the edit rules. Not calling this route MUST leave the base and the route unchanged.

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
