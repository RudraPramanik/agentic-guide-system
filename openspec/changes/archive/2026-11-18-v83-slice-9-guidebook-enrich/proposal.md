## Why

A saved trip still has no real stays and no credited place photo. The Stay block is the static line "Stays are unavailable", `accommodation_label` is display-only, and stop cards are category gradients. Blueprint v8.3 Slice 9 (rows 9.1–9.5) is the next slice after Slice 6: Slice 7 is already implemented and stays off, and Slice 8 is rollout, so it waits until stays and photos exist.

## What Changes

- Ingest OSM hotels, guest houses, and hostels as existing `places` rows with `category=lodging`. No lodging table and no second place model.
- After a trip is saved, rank those places as stay suggestions near the trip base. Price and availability stay `unknown`. A suggestion is not a stop and does not enter route geometry.
- Let the owner confirm one suggestion as the trip base. That reuses the existing day reoptimize path. It does not auto-promote a stay onto the route.
- Add `src/geo/media/` and cache credited photos on a new nullable `places.media` column. Resolve OSM `image`, then Wikimedia, then OpenTripMap. A photo with no attribution is not showable.
- Add `GET /api/v1/places/{id}/media` and `GET /api/v1/trips/{id}/media`, each an `ApiResponse`. Do not add media to `PlaceOut`.
- Keep lodging and media HTTP off `POST /planner/generate`. Both flags default off. Flag-off generate stays the current path.
- Keep lodging out of readiness supply, LLM place enrich, and the Qdrant index so a hotel cannot become an itinerary stop by accident.

## Capabilities

### New Capabilities

- `lodging-suggestions`: Overpass lodging ingest, stay ranking on a saved trip, confirm-as-base, and exclusion from attraction supply.
- `place-media`: Post-save media facade, `places.media` cache rules, and the two media reads.

### Modified Capabilities

- `database-migrations`: Additive nullable `places.media` JSONB, with a downgrade that drops only that column.
- `destination-readiness`: Readiness V2 supply excludes `category=lodging`. The P2 formula and envelope stay.
- `planner-sse-generate`: Generate must not call lodging or media HTTP and must not import `src.geo.media`. SSE event names stay.

## Impact

- **Code:** `src/geo/` (lodging query and `src/geo/media/` only), `src/places/**`, `src/trips/**`, `src/config.py`, `.env.example`, one Alembic revision, `scripts/enrich_places.py`, `scripts/index_places.py`, `src/destinations/service.py` (readiness load filter only), `docs/FE_guide.md`, `docs/context.md`, `docs/v8.2/adr/015-lodging-source.md`, `docs/v8.2/adr/016-place-media.md`.
- **APIs (additive):** `GET /api/v1/trips/{id}/stays`, `POST /api/v1/trips/{id}/stays/{place_id}/base`, `GET /api/v1/places/{id}/media`, `GET /api/v1/trips/{id}/media`.
- **Flags:** `LODGING_V1_ENABLED` and `MEDIA_ENRICH_ENABLED`, both default false. `MEDIA_SOURCES` and `WIKIMEDIA_USER_AGENT` are optional. No new mandatory API key. `PLANNER_GENERATION_TIMEOUT_SECONDS` stays 45.
- **Unchanged:** `PlaceOut`, SSE event names, GeoJSON shape, `accommodation_label`, attraction Overpass query, `travel_engine/`, planner graph.
- **Tests:** `pytest tests/geo tests/places -k lodging`, `pytest tests/trips -k lodging`, `pytest tests/trips -k trip-base`, `pytest tests/geo -k media`, `pytest tests/places -k media`, architecture suite, legacy snapshots.
- **Non-goals:** booking, price, availability, affiliate links, Google Places, a media proxy, stock photos on a stop, map satellite or outdoor styles, PDF export, explore-feed photos, Slice 8 dashboards, flipping `REASONING_LAYER_ENABLED` or `CANONICAL_TRIP_V2_ENABLED`.
- **Sibling:** frontend change `v83-slice-9-6-stay-and-stop-media` consumes these reads after OpenAPI exists. Parent change `v83-slice-9-guidebook-enrich-boundary` only updates the vault.

## Non-goals

See Impact. This change does not implement row 9.6.
