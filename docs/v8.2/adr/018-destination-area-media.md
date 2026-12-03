# ADR-018 — Destination area photo (hero image)

## Context

Trip detail needs a hero image for the whole area. Stop photos (ADR-016) are often missing, and a hero built only from them leaves the header on a gradient. Images must never be stored in the database; only URLs and credits are cached.

## Decision

1. **Identity, not name search.** The area is resolved by Wikidata id. The destination's own OSM entity comes from Nominatim `lookup` (`N/W/R` + id, `extratags=1`). If it has no usable photo, Nominatim `reverse` at zoom 10 gives the containing city. A venue-like destination therefore shows its city.
2. **Image order per entity.** Wikidata main image (`P18`), then the English Wikipedia lead image. The page banner `P948` is not used. A lead image whose file name contains a whole word in {map, maps, locator, flag, flags, seal, logo, emblem, arms, coa} is rejected.
3. **Hero rule.** Still image, at least 1200 by 675 px, width / height between 1.3 and 2.4. The floor of 1.3 admits 4:3 photos; banners, panoramas, portraits, and squares fail.
4. **Optional stock fallback.** Pexels runs only after every Wikimedia candidate produced no photo, only when `PEXELS_API_KEY` is set, `pexels` is in `MEDIA_SOURCES`, and `images.pexels.com` is in `MEDIA_ALLOWED_HOSTS`. The result must pass the same size rule, the `alt` text must share a distinctive word with the area name, and the credit is `Photo by {photographer} on Pexels`. Clients must label `pexels` items as stock photos. Unsplash and Pixabay are not used: their terms require hotlink or download tracking that this service does not do.
5. **Lazy resolve, sibling read.** `GET /api/v1/destinations/{id}/media` returns `ApiResponse[DestinationMediaOut]` (`area_name`, `items`). It is not folded into `DestinationOut`. Generate never calls it (guard G16 also forbids importing `src.geo.area` and `src.destinations.media_service` from planner service and travel_engine).
6. **Cache.** Nullable `destinations.media` (JSONB), `area_name`, `area_wikidata`. NULL = unresolved; `[]` = resolved with no photo, stored only when every call answered cleanly; an error leaves it NULL so the next read retries. Area columns are written only when a photo is stored. The read-time URL, still-image, and credit checks are shared with stops (`src/geo/media/cache_read.py`); stops never show `pexels`.
7. **Bounds.** `MEDIA_AREA_BUDGET_SECONDS` (default 10, at most 19). One resolution per destination at a time (in-process keyed lock). A timeout or failure starts a 60 s cooldown during which reads return an empty list without a provider call. No provider failure produces a 5xx.
8. `MEDIA_ENRICH_ENABLED=false` turns the route into an empty 200 with no external call.

## Alternatives

1. **Name search on Commons or Wikipedia.** Rejected — wrong-place matches (the problem ADR-016 step 8 already fixed for stops).
2. **Resolve during generate.** Rejected — latency budget.
3. **Unsplash or Pixabay as fallback.** Rejected — attribution and tracking obligations.
4. **Stock photo as the first choice.** Rejected — an unlabeled stock photo can read as the actual place.

## Consequences

- Rollback is `MEDIA_ENRICH_ENABLED=false`; `alembic downgrade` drops only the three new `destinations` columns.
- Frontend hero order: area photo, first routed stop photo, labelled stock, gradient.
- Coverage on the 30 busiest local destinations is recorded in the change's `design.md`; Delhi has no passing image and ends on stock or the gradient.

## Status

Accepted — 2026-11-28
