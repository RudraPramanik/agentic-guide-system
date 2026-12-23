## MODIFIED Requirements

### Requirement: Generate stays free of lodging and media HTTP
`POST /planner/generate` MUST NOT call a lodging provider, a Nuitée stay lookup, or a media provider, and the planner service MUST NOT import the media package or the Nuitée client. SSE event names, the `itinerary_done` payload, and the display-only `accommodation_label` echo MUST stay as they are. With `LODGING_V1_ENABLED`, `MEDIA_ENRICH_ENABLED`, and `NUITEE_STAY_V1_ENABLED` all false, a generate replay MUST match the flag-off baseline. `PLANNER_GENERATION_TIMEOUT_SECONDS` MUST stay 45.

#### Scenario: Generate does not call Nuitée
- **WHEN** a traveler generates a trip
- **THEN** generate completes without a Nuitée lodging-provider call
