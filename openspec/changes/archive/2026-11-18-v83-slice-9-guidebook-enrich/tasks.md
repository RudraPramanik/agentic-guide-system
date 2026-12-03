## 1. Flags and lodging ingest (9.1)

- [x] 1.1 Add `LODGING_V1_ENABLED=false`, `MEDIA_ENRICH_ENABLED=false`, `MEDIA_SOURCES=osm,wikimedia,opentripmap`, and empty `WIKIMEDIA_USER_AGENT` on `Settings` and in `.env.example`. Read them only through `get_settings()`. Leave `PLANNER_GENERATION_TIMEOUT_SECONDS` at 45.
- [x] 1.2 Add `fetch_lodging` with its own Overpass query for `hotel|guest_house|hostel`, a 5s/20s timeout, two retries, and an empty-list fallback. Do not change the attraction query or `_category_from_tags`.
- [x] 1.3 Add `PlaceRepository.upsert_lodging` that inserts `category=lodging` and, on `osm_id` conflict with a non-lodging row, leaves that row unchanged. Do not change `destinations.place_count`.
- [x] 1.4 Add tests: hotel, guest_house, and hostel map to lodging; an attraction fetch is unchanged; empty Overpass returns `[]`; an `osm_id` owned by an attraction is not overwritten. Run `pytest tests/geo tests/places -k lodging`.

## 2. Stay suggestions (9.2)

- [x] 2.1 Add `TripService.list_stays` and `GET /api/v1/trips/{id}/stays` as `ApiResponse`. Use trip-read ownership. Flag off returns an empty list and does not call Overpass.
- [x] 2.2 When the flag is on and the destination has no lodging rows, call `fetch_lodging` once, upsert, then rank. Use a radius `search_area` when present; otherwise the disclosed fallback around `_resolve_base` clamped by the existing location radii. Cap 8. Order by distance to the base, then to the nearest routed-day centroid.
- [x] 2.3 Return `place_id`, name, coordinates, `category=lodging`, `distance_to_base_km`, `price_status=unknown`, `availability_status=unknown`, and `fallback_used`. Omit price, rating, and booking URL. Do not write `TripPlace` rows or GeoJSON.
- [x] 2.4 Add tests for the DTO, "not a stop", outside-area exclusion, disclosed fallback, provider timeout → empty list, and flag off → no HTTP. Run `pytest tests/trips -k lodging`.

## 3. Confirm trip base (9.3)

- [x] 3.1 Add `POST /api/v1/trips/{id}/stays/{place_id}/base` with the day-edit rate limit and the existing version helper. Flag off returns 404 and does not write.
- [x] 3.2 On success, set `preferences.base_lat` and `base_lng` from the suggestion and reoptimize routed days in one transaction. Do not insert a stop. A failed reoptimize rolls back the base. A place that is not a current suggestion returns 404 and does not write.
- [x] 3.3 Add tests: confirm updates the base and reoptimizes; declining leaves the route; flag off and unknown place leave the trip. Run `pytest tests/trips -k trip-base`.

## 4. Media facade and cache (9.4)

- [x] 4.1 Add an Alembic revision for nullable `places.media` JSONB. Downgrade drops only that column. Test upgrade, downgrade, and upgrade on an empty database.
- [x] 4.2 Add `src/geo/media/` with OSM image, Wikimedia, then OpenTripMap. Skip a source that is disabled, skip OpenTripMap when its key is empty, and send `WIKIMEDIA_USER_AGENT` or else `NOMINATIM_USER_AGENT`. Drop missing attribution and non-http(s) URLs. Timeout, two retries, empty fallback.
- [x] 4.3 Cache the first credited item. Null means unresolved. An empty list means resolved and empty, and a later read does not call providers. Do not put media on `PlaceOut`.
- [x] 4.4 Add tests: provider miss → `[]`; missing attribution is not stored; flag off → no HTTP. Run `pytest tests/geo -k media`.

## 5. Media reads (9.5)

- [x] 5.1 Add `GET /api/v1/places/{id}/media` with the same access as place GET, and `GET /api/v1/trips/{id}/media` with trip ownership. Both return `ApiResponse`. Trip media is a list of `{place_id, items}` for routed stops only.
- [x] 5.2 Add tests: envelopes, 404, guest 403, empty lists, suggested rows omitted, and the place list payload still has no media. Run `pytest tests/places -k media`.

## 6. Keep lodging out of the planner

- [x] 6.1 Exclude `category=lodging` from `list_by_destination`, `list_all_for_destination`, `count_by_destination`, `scripts/enrich_places.py`, and `scripts/index_places.py`.
- [x] 6.2 Add a readiness test that a lodging row does not change the usable count, and a test that generate does not import `src.geo.media` or call lodging HTTP. Run `pytest tests/destinations -k readiness` and `pytest tests/architecture -v`.
- [x] 6.3 Run the legacy snapshot suite and confirm flag-off generate event names are unchanged: `pytest tests/snapshots -v`.

## 7. Docs and proof

- [x] 7.1 Document the four routes in `docs/FE_guide.md` as additive. Write `docs/v8.2/adr/015-lodging-source.md` and `docs/v8.2/adr/016-place-media.md`.
- [x] 7.2 Update `docs/context.md` with verified facts only: flags default off, stays are not stops, media is not on `PlaceOut`, generate does not call these providers.
- [x] 7.3 Record the subslice report from blueprint §19 for rows 9.1–9.5, including the flag-off rollback.
