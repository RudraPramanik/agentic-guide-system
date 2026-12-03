## Context

See proposal.md for why. Slice 6.2 is already in the tree: `TripPlace.stop_status`, canonical `place_id`, and `CANONICAL_TRIP_V2_ENABLED` default false. `Place` has no media column. `src/geo/overpass.py` fetches attractions only, and `_category_from_tags` would label a hotel as `attraction` if it were fed through that parser. `upsert_from_poi` overwrites category on `osm_id` conflict. `list_all_for_destination` feeds readiness V2. `scripts/enrich_places.py` and `scripts/index_places.py` select every place that lacks a summary or has one. Generate must stay inside 45 seconds. G16 already forbids `src/planner/service.py` and `src/travel_engine/` from importing lodging or `src.geo.media`.

## Goals / Non-Goals

**Goals:**

- Rows 9.1–9.5 behind two default-off flags, with mocked provider tests and a flag-off generate path.
- One place model. Lodging cannot enter readiness, enrich, or Qdrant unless the client calls the existing add-stop route.

**Non-Goals:**

- Row 9.6, map styles, a media proxy, Google, and any change to the attraction Overpass template.

## Decisions

### 1. Separate lodging query, shared Overpass poster

Add `fetch_lodging(lat, lng, radius_km)` beside the attraction fetch. It posts a query for `tourism` in `hotel|guest_house|hostel` only, and it maps those three values to `lodging`. It does not call `_category_from_tags` and it does not edit `_OVERPASS_QL_TEMPLATE`.

The attraction poster uses a 90 second read because seed jobs need it. The trip-page call uses its own client: connect 5s, read 20s, two tenacity attempts, fallback `[]`. A 4xx returns `{elements: []}`. Timeout and connect errors log `lodging_fetch_failed` and return `[]`.

Alternative: widen the attraction query. Rejected. That would change POI ingest and could overwrite attraction categories.

### 2. Upsert that cannot steal an attraction

`PlaceRepository.upsert_lodging` inserts like `upsert_from_poi`. On `osm_id` conflict it updates only when the stored category is already `lodging`. Otherwise it returns the existing row and leaves category, tags, and coordinates alone. Ingest does not call `DestinationRepository` and does not change `place_count`.

### 3. Stays are computed, not stored as trip places

`GET /api/v1/trips/{id}/stays` lives on the trips router and uses the same ownership as trip GET. `TripService.list_stays` ranks places. It does not write `TripPlace` rows.

Area: when `trip.search_area.strategy == "radius"` and that object has a finite radius and anchor coordinates, use them and set `fallback_used` false. Otherwise use `_resolve_base` (destination center when the trip has no base) and `min(LOCATION_CITY_FALLBACK_RADIUS_KM, LOCATION_MAX_RADIUS_KM)`, and set `fallback_used` true. `LOCATION_V2_ENABLED` is not required.

Provider call: only when the flag is true and that destination has zero `lodging` rows. Later reads use PostGIS. A failed first fetch leaves zero rows, so a later read may try again. Flag false returns `{suggestions: [], fallback_used: false}` and does not call Overpass.

Rank in Python: haversine to the trip base, then haversine to the nearest routed-day centroid (statuses `confirmed` and `user_added`, or every stop when `stop_status` is absent). Cap 8. Drop places outside the radius. DTO fields are exactly the spec list. No booking URL.

Alternative: persist suggestions as `stop_status=suggested`. Rejected. Those rows are the guide-agent dropped stops, and the map already treats them as a separate list. A hotel must not join that list by itself.

### 4. Confirm reuses day reoptimize

`POST /api/v1/trips/{id}/stays/{place_id}/base` uses `rate_limit_trip_edit` and the same version helper as day edits. Flag false → 404, no write. The place must be in the current suggestion set; otherwise 404 `lodging_suggestion_not_found` and no write.

Success writes `preferences.base_lat` and `preferences.base_lng`, then reoptimizes each day that has routed stops through the existing reoptimize path. Inspect that path before coding: the base write and the day writes MUST commit or roll back together. If today's `reoptimize_day` commits per day, call the inner optimize and the existing persist helper once instead of committing the base first. Do not insert a `TripPlace`. Do not call generate.

### 5. Media facade under `src/geo/media/`

`resolve_place_media(place)` walks a fixed order: OSM image tag, Wikimedia, OpenTripMap. `MEDIA_SOURCES` (default `osm,wikimedia,opentripmap`) can drop a source. It cannot reorder them.

- OSM: use `tags.image` only when it is `http` or `https` and `tags.attribution` or `tags.artist` is non-empty. A `wikimedia_commons` filename is input to the Wikimedia step, not a display URL.
- Wikimedia: HTTP with User-Agent `WIKIMEDIA_USER_AGENT` when that string is non-empty, otherwise `NOMINATIM_USER_AGENT`. If both are empty, skip. Timeout connect 5s, read 8s, two attempts. Keep a hit only when the response includes attribution text.
- OpenTripMap: skip when `OPENTRIPMAP_API_KEY` is empty. Reuse `OPENTRIPMAP_BASE_URL`. Same timeout and attribution rule.

The first credited item wins. Store a one-element list. Do not fetch image bytes and do not proxy.

`places.media` null means unresolved. `[]` means resolved and empty. A non-null value is returned as stored. Resolution runs inside the place-media and trip-media services, never in `save_from_state`.

Trip media builds a list of `{place_id, items}` for routed stops only, in route order. An array is the OpenAPI shape; the frontend looks up `place_id`.

Place media uses the same unauthenticated access as `GET /places/{id}`. Trip media uses trip ownership.

### 6. Attraction supply filter

`list_by_destination`, `list_all_for_destination`, and `count_by_destination` exclude `category=lodging`. The two scripts add the same predicate. This is the phase-sync exception to the blueprint's 9.1 path list: without it, the next enrich run spends LLM tokens on hotels and the index makes them planner candidates. ADR-015 records that exception. No change to `travel_engine` or the planner graph.

### 7. Settings and docs

Add `LODGING_V1_ENABLED=false` and `MEDIA_ENRICH_ENABLED=false` on `Settings` and `.env.example`. Add `MEDIA_SOURCES` and `WIKIMEDIA_USER_AGENT` (default empty). Read them only through `get_settings()`. Do not raise the generate timeout. Write ADR-015 and ADR-016 under `docs/v8.2/adr/`. Document the four routes in `docs/FE_guide.md` as additive. Update `docs/context.md` only with facts the tests have shown.

## Risks / Trade-offs

- [A destination with no hotels retries Overpass on every stays read] → The read timeout is 20s and the fallback is an empty list. A negative cache is a later slice, not a new column here.
- [OSM `image` URLs are untrusted] → Store them only with attribution and an http(s) scheme. The browser loads them. No server-side fetch of the image host.
- [Confirm plus reoptimize can fail halfway] → One transaction. A failure returns the error and leaves the previous base.
- [Public place list hides lodging] → The Stay block uses the stays route. Explore stays attraction-only, which matches today's honesty rule.
- [Cached media can be wrong] → Refresh is out of scope. Rollback is the flag, which stops new HTTP; stored rows remain until downgrade drops the column.

## Migration Plan

1. Deploy the revision with both flags false. Generate and place list stay on the current path. `places.media` is null.
2. Turn on `LODGING_V1_ENABLED`, then `MEDIA_ENRICH_ENABLED`, after the frontend sibling can read the routes.
3. Rollback: set both flags false. `alembic downgrade -1` drops only `places.media`. Lodging rows may remain and stay excluded from the place list, enrich, and index. They are ordinary `places` rows, not a table to drop.

## Open Questions

None. Photo refresh and a lodging negative-cache are later work and do not change these tasks.
