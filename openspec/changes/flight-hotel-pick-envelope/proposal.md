## Why

Stay-stretch reads currently return one hotel per stretch. Parent change `flight-hotel-pick-cards` asks this backend to offer up to three ranked hotels so the trip page can show a lower-price pick.

## What Changes

- `StayStretchOut` keeps `stay` as the first ranked hotel and adds `stays` with up to three ranked hotels. `place_id` remains the pick identity.
- Ranking keeps sourced totals ahead of unpriced hotels, then distance to the stretch centroid. When prices exist, the lowest sourced stay total is included even if it is not in the first three by distance.
- Confirm-as-base accepts a current stretch pick as well as a current stay suggestion.
- Generate still does not call lodging or flight HTTP. `PLANNER_GENERATION_TIMEOUT_SECONDS` stays 45. `.env` is not committed.

## Capabilities

### New Capabilities

- `stay-stretch-picks`: Up to three ranked hotels per stretch, including the lowest sourced total when prices exist.

### Modified Capabilities

- `stay-stretches`: A stretch may offer more than one hotel pick.
- `lodging-suggestions`: Confirm-as-base may use a current stretch pick.

## Impact

- `src/trips/schemas.py`, `src/trips/service.py`, `docs/FE_guide.md`, `docs/context.md`.
- Non-goals: checkout, invented hotels, raising the generate timeout.
