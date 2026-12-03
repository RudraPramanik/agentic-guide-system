## ADDED Requirements

### Requirement: Lodging rows are not readiness supply
The readiness loader MUST omit places whose category is `lodging` before it calls the readiness function. `category=lodging` MUST NOT increase the usable count, the category count, or a cluster. The readiness response envelope MUST stay `ready`, `limited`, or `sparse` with the existing message field. `READINESS_V2_ENABLED` default false MUST keep the P2 formula on the existing place-count columns, and lodging ingest MUST NOT change those columns.

#### Scenario: A hotel does not raise the usable count
- **WHEN** readiness V2 is evaluated for a destination whose only extra row is `category=lodging`
- **THEN** that row is absent from the usable set and does not add a category

#### Scenario: Flag off formula is unchanged
- **WHEN** `READINESS_V2_ENABLED` is false and lodging rows exist
- **THEN** readiness still uses the P2 formula and the stored place count, which lodging ingest did not increment
