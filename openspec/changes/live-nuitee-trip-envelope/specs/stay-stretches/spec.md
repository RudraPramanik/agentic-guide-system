## MODIFIED Requirements

### Requirement: One hotel covers consecutive nearby days
`GET /api/v1/trips/{id}/stay-stretches` MUST use the same ownership as trip GET. `STAY_STRETCH_V1_ENABLED` MUST default false. While the flag is false, the read MUST return an empty stretch list and MUST NOT call lodging HTTP. The first stretch MUST start at Day 1. Consecutive later days MUST keep the same stretch when each day's stop centroid stays within 10 km of the first day centroid in that stretch. A later day farther than 10 km MUST open a new stretch. Each stretch MUST offer at most one primary lodging suggestion. Price and availability MUST stay `unknown` unless a real lodging source returned them. A stretch stay MAY include sourced photo, rating, and stay total. A live stay total MUST set `quote_kind` to `live`. A sandbox stay total MUST set `quote_kind` to `sandbox`. A stay MUST NOT become a route stop and MUST NOT appear in trip GeoJSON.

#### Scenario: Nearby days share one hotel
- **WHEN** Day 1, Day 2, and Day 3 centroids all lie within 10 km of the Day 1 centroid
- **THEN** the read returns one stretch covering those days and at most one primary stay

#### Scenario: Flag off returns empty stretches
- **WHEN** `STAY_STRETCH_V1_ENABLED` is false
- **THEN** the payload has an empty stretch list and lodging HTTP does not run
