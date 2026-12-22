## Purpose

Returns up to three ranked hotel picks per stay stretch, including the lowest sourced stay total when prices exist.

## ADDED Requirements

### Requirement: Stretch reads return ranked hotel picks
`GET /api/v1/trips/{id}/stay-stretches` MUST keep `stay` as the first ranked hotel when one exists. It MUST also return `stays` with up to three ranked hotels when that many exist. Each pick MUST include `place_id` and `name`. When at least one sourced stay total exists for that stretch, one pick MUST be the lowest sourced stay total. The payload MUST NOT invent a hotel, price, or booking URL. Generate MUST NOT call this lookup.

#### Scenario: Three priced hotels include the cheapest
- **WHEN** a stretch has at least three hotels with stay totals
- **THEN** `stays` contains three hotels and one of them has the lowest stay total

#### Scenario: One hotel stays one pick
- **WHEN** a stretch has one hotel
- **THEN** `stays` contains that one hotel and no invented second hotel
