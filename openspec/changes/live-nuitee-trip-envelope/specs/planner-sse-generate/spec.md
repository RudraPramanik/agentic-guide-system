## MODIFIED Requirements

### Requirement: Generate does not enrich the guidebook
`POST /planner/generate` MUST NOT call a lodging provider, a Nuitée stay lookup, a Nuitée flight lookup, or a media provider, and the planner service MUST NOT import the media package or the Nuitée client. SSE event names, the `itinerary_done` payload, and the display-only `accommodation_label` echo MUST stay as they are. With `LODGING_V1_ENABLED`, `MEDIA_ENRICH_ENABLED`, `NUITEE_STAY_V1_ENABLED`, and `NUITEE_FLIGHT_V1_ENABLED` all false, a generate replay MUST match the flag-off baseline. `PLANNER_GENERATION_TIMEOUT_SECONDS` MUST stay 45.

#### Scenario: Flags off leave generate unchanged
- **WHEN** both guidebook flags are false and a generate request runs
- **THEN** the SSE event names match the frozen sequence and no lodging or media HTTP call is made

#### Scenario: A saved trip does not wait on stays
- **WHEN** generate persists a trip
- **THEN** the terminal event is not delayed by a lodging or media lookup

#### Scenario: Generate does not call Nuitée
- **WHEN** a traveler generates a trip
- **THEN** generate completes without a Nuitée lodging-provider or flight-provider call
