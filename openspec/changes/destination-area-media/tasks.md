## 1. Spike and fixtures (no production code)

- [x] 1.1 Run the entity-to-image steps (main image, lead image, size and shape rules) against the 30 busiest destinations and the 6 reverse-lookup cities. Record how many get a passing image and which fail. Confirm or adjust the 1200 by 675 px and 1.3 to 2.4 limits; note the result in `design.md` Open Questions.
- [x] 1.2 Save one real Nominatim lookup, one reverse, one Wikidata entity, one Commons `imageinfo`, and one Wikipedia lead response as test fixtures (a city with a passing main image, a city with only a portrait lead, a page banner that must be rejected, a venue that falls back to a city).

## 2. Settings and schema

- [x] 2.1 In `src/config.py` and `.env.example` add `PEXELS_API_KEY` (empty default) and `MEDIA_AREA_BUDGET_SECONDS` (default 10, validated to at most 19). Allow the token `pexels` in `MEDIA_SOURCES` without changing its default value.
- [x] 2.2 Add the value `pexels` to the `PlaceMedia` source type in `src/geo/media/schemas.py`. Confirm the stop read does not show it (shared filter, section 5).
- [x] 2.3 Add the Alembic revision after `f2c5a6b78d94`: nullable `destinations.media` (JSONB), `area_name`, `area_wikidata`. Add the model columns. Test upgrade and downgrade, and that downgrade removes only those columns.

## 3. Area identity and image choice (`src/geo/`)

- [x] 3.1 Add `src/geo/area.py` with the Nominatim lookup (by OSM id with `extratags`) and reverse (zoom 10) calls. Reuse the geocoder throttle, user agent, retry, and error mapping. Parse the OSM id from `osm_place_id` (`node/`, `way/`, `relation/`).
- [x] 3.2 Add the hero image rules next to the still-image rule: still type, at least 1200 by 675 px, width 1.3 to 2.4 times height, and the file-name marker rejection for lead images.
- [x] 3.3 Add the entity step in `src/geo/media/wikimedia.py` (or a sibling module): one Wikidata call for main image, English label, and Wikipedia title; then the main image, lead order (the page banner is not used) through the existing `imageinfo` and credit helpers.
- [x] 3.4 Add the area ladder in `src/geo/media/`: own entity, then containing city. Return `AreaResolution(items, area_name, area_wikidata, clean)` using `ProviderResult` and `MediaProviderError`; set `clean` false when any call errored and nothing was found.
- [x] 3.5 Add `src/geo/media/pexels.py`: search with landscape and large filters, the `alt` word-match guard, the size and shape rule, the "Photo by … on Pexels" credit, a 10 s timeout, one retry on timeout or 5xx, none on 429. Skip it when the key is empty or `pexels` is not in `MEDIA_SOURCES`.
- [x] 3.6 Call the Pexels step from the area ladder only after every Wikimedia-family candidate produced no photo.

- [ ] 3.7 Only when a Pexels key exists: record one real search response as a fixture, then add `images.pexels.com` to `MEDIA_ALLOWED_HOSTS` and the URL policy. Until then the adapter ships inert and this task stays open.

## 4. Service, repository, route (`src/destinations/`)

- [x] 4.1 Extract the read-time cache check from `src/places/media_service.py` into a shared function in `src/geo/media/` that takes the allowed source set. Stops keep `{osm, wikimedia, opentripmap}`. Existing stop tests must pass unchanged.
- [x] 4.2 Add repository methods to read and write a destination's `media`, `area_name`, and `area_wikidata`.
- [x] 4.3 Add `src/destinations/media_service.py`: read cache, return when resolved; otherwise resolve under the budget, the per-destination lock, and the 60 s failure cooldown; store `[]` only when `clean`; store a found photo always; store the area columns only when a photo is stored.
- [x] 4.4 Add `GET /api/v1/destinations/{destination_id}/media` returning `ApiResponse[DestinationMediaOut]` with `area_name` and `items` (reuse `PlaceMediaOut`). 404 for an unknown id; 200 with no items when media is disabled; no authentication.
- [x] 4.5 Keep the generate path clean: confirm the G16 architecture guard still passes and add the destinations media modules to what it protects if needed.

## 5. Tests

- [x] 5.1 Area identity: own entity used; venue falls back to the city; entity without an image falls back to the city; no entity and no city gives no Wikimedia photo; no name search is made.
- [x] 5.2 Image rules: main image beats lead; lead used when the main image fails; portrait lead rejected; map lead rejected; 2100 by 300 banner rejected; 900 px image rejected; non-still file rejected.
- [x] 5.3 Pexels: used only after real photos fail; `alt` mismatch gives a miss; inert without a key, without the source token, or with a disallowed host; credit format.
- [x] 5.4 Cache semantics: clean miss stores `[]` and a second read makes no call; a 429 leaves it unresolved and the next read retries; a found photo is kept despite another candidate's error; an old row with a bad URL or marked-up credit is cleaned on read.
- [x] 5.5 Bounds: flag off makes no call; budget expiry returns 200 with no items and stores nothing; two concurrent reads cause one resolution; the cooldown skips a second call; no provider failure produces a 5xx.
- [x] 5.6 Route: 200 with item, 404 unknown id, works without authentication, destination and place outputs have no media field.
- [x] 5.7 Run the full test suite and the lint, type, and architecture checks. Dump the OpenAPI schema and confirm the only change is the new route and the `pexels` source value.

## 6. Live check

- [x] 6.1 With the media flag on, read the media of the 30 busiest destinations through the route. Record the coverage (target: most return a photo; each shown caption names the area). Confirm a second read is served from the cache and that the generate path makes no media call.

## 7. Docs

- [x] 7.1 Add `docs/v8.2/adr/018-destination-area-media.md` (identity-resolved area photo, lazy resolve, sibling read, labelled stock fallback, why not Unsplash or Pixabay).
- [x] 7.2 Update `docs/FE_guide.md` for the new route and the `pexels` source value (the frontend must label any item whose source is `pexels` as a stock photo).
- [x] 7.3 Update `docs/context.md`: the area photo, the new columns, the new settings, and the allowlist rule for `images.pexels.com`.
- [x] 7.4 From the parent workspace: add the hero-image symptom and the answer to open question 3 to `docs/context/symptoms.md` and `docs/context/free-media-map-guidebook.md`.

