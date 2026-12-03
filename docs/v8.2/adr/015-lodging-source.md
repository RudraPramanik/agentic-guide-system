# ADR-015 — Lodging source and the unknown-price rule

## Context

Blueprint v8.3 Slice 9 needs suggested stays near a saved trip without booking inventory. OSM already supplies `tourism=hotel|guest_house|hostel`. The existing `places` table and upsert path can store them. Attraction Overpass, readiness, LLM enrich, and Qdrant indexing would treat a hotel as supply if lodging shared those paths.

## Decision

1. Lodging is a `places` row with `category=lodging`. There is no lodging table.
2. A separate Overpass query (`fetch_lodging`) posts only those three tourism values. The attraction query is unchanged.
3. `upsert_lodging` never overwrites a non-lodging row that already owns the `osm_id`.
4. Stay suggestions are ranked on read (`GET /trips/{id}/stays`). They are not `TripPlace` rows and do not enter GeoJSON.
5. `price_status` and `availability_status` are always `unknown` in Slice 9. No booking URL.
6. **Phase sync:** public place list, readiness V2 load, `scripts/enrich_places.py`, and `scripts/index_places.py` exclude `category=lodging`. Without that filter, hotels would become planner candidates. This filter is outside the blueprint 9.1 path list and is intentional.
7. `LODGING_V1_ENABLED` defaults false. Lodging HTTP never runs inside `POST /planner/generate`.

## Alternatives

1. **Widen attraction Overpass.** Rejected — changes seed/prepare and can overwrite attraction categories.
2. **Persist stays as `stop_status=suggested`.** Rejected — that status is owned by guide-agent dropped stops.
3. **Invent prices.** Rejected — invariant N13 / N6.

## Consequences

- Explore and readiness stay attraction-only.
- Confirm-as-base reuses day reoptimize and does not insert a stop.
- Rollback is `LODGING_V1_ENABLED=false`. Lodging rows may remain; they stay excluded from attraction supply.

## Status

Accepted — 2026-11-18
