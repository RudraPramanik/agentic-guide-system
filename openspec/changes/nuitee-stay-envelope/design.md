## Context

See proposal.md. Stay reads currently load OSM lodging after save. Slice 9 locked price and availability as unknown. A local Nuitée sandbox key already lives in `.env` and MUST NOT be committed.

## Goals / Non-Goals

**Goals:**
- Post-save Nuitée lookup behind a default-off flag.
- OSM fallback.
- Honest sourced card fields and a stable `place_id`.

**Non-Goals:**
- Checkout, prebook, payment, or a booking URL.
- Flight fares.
- Raising the 45s generate ceiling.

## Decisions

### 1. Nuitée client lives in `src/geo/`
Hotel list and rates HTTP go through `src/geo/nuitee.py`. The key is read only through `get_settings()`. Failures return an empty list.

### 2. Persist hotels as lodging places
Each Nuitée hotel is upserted as `category=lodging` with `osm_id` `nuitee/{hotelId}`. Confirm-as-base keeps using `place_id`.

### 3. Rates only when the trip has dates
A dated trip requests rates for one room and two adults, currency `USD`, and the source default guest nationality. An undated trip returns hotel metadata without a stay total.

### 4. Additive stay-card fields
`LodgingSuggestionOut` keeps existing fields and adds optional `photo_url`, `star_rating`, `price_total`, `price_currency`, and `quote_kind`. `price_status` is `quoted` only when a total was returned.

### 5. Prefer Nuitée rows when the lookup succeeds
When Nuitée returns hotels, ranking uses those lodging rows. Suggestions with a sourced stay total rank ahead of suggestions without one, then by distance. Otherwise the current OSM path runs.

## Risks / Trade-offs

- [Sandbox prices are not live rates] → `quote_kind=sandbox`.
- [Nuitée timeout] → OSM, then empty.
- [Third-party photos] → HTTPS `photo_url` only.

## Migration Plan

1. Flag stays default false.
2. Local `.env` may enable the flag and keep the key uncommitted.
3. Rollback is flag-off plus OSM / empty stays.
