## ADDED Requirements

### Requirement: Generate does not enrich the guidebook
`POST /planner/generate` MUST NOT call a lodging provider or a media provider, and the planner service MUST NOT import the media package. SSE event names, the `itinerary_done` payload, and the display-only `accommodation_label` echo MUST stay as they are. With `LODGING_V1_ENABLED` and `MEDIA_ENRICH_ENABLED` both false, a generate replay MUST match the flag-off baseline. `PLANNER_GENERATION_TIMEOUT_SECONDS` MUST stay 45.

#### Scenario: Flags off leave generate unchanged
- **WHEN** both guidebook flags are false and a generate request runs
- **THEN** the SSE event names match the frozen sequence and no lodging or media HTTP call is made

#### Scenario: A saved trip does not wait on stays
- **WHEN** generate persists a trip
- **THEN** the terminal event is not delayed by a lodging or media lookup
