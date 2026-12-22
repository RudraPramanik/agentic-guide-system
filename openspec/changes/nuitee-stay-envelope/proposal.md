## Why

Saved trips still show unknown-price OSM stays, and Overpass lodging often fails. Parent change `nuitee-stay-cards` asks this backend to own OpenAPI for post-save Nuitée hotel cards, OSM fallback, and sourced stay facts.

## What Changes

- After save, stay reads may call Nuitée when `NUITEE_STAY_V1_ENABLED` is true and `NUITEE_API_KEY` is set. Trip dates are used when present. Default occupancy is one room and two adults. Guest nationality uses the source default.
- Stay suggestions keep `place_id` as the confirm-as-base identity. Name is always returned when a hotel is shown. Photo, star rating, and stay total appear only when the source returned them. Sandbox quotes set `quote_kind` to `sandbox`.
- OSM lodging remains the fallback when the adapter is off, the key is empty, or Nuitée fails. Empty lookup stays an empty stay result.
- Generate still does not call lodging HTTP. `PLANNER_GENERATION_TIMEOUT_SECONDS` stays 45. Flags default off. `.env` is not committed.

## Capabilities

### New Capabilities

- `nuitee-stay-lookup`: Post-save Nuitée hotel list and rates, OSM fallback, sourced stay-card fields, sandbox labeling.

### Modified Capabilities

- `lodging-suggestions`: Stay suggestions may include sourced photo, rating, and price. Unknown remains the rule otherwise.
- `stay-stretches`: A stretch stay may carry the same sourced card fields. Nearby days still share one primary hotel.
- `planner-sse-generate`: Generate still does not call lodging HTTP, including Nuitée.

## Impact

- Code in `src/geo/nuitee.py`, `src/trips/`, `src/config.py`, `docs/FE_guide.md`, `docs/context.md`.
- Non-goals: checkout, prebook, payment, booking URLs, raising the generate timeout, committing secrets.
