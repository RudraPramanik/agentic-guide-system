## Why

The trip hero shows nothing for most trips. It borrows the photo of the first stop that has one, and after the accuracy fix in `fix-place-media-accuracy` only about 3 in 10 stops have a photo, so the hero is usually a gradient. A probe of the 30 busiest local destinations showed a better source: 25 have a Wikidata link and 19 of them have a main image or Wikipedia lead image that suits a wide hero, and most of the rest are streets, banks, and cafés whose containing city does have a Wikidata link (Dhaka, Darjeeling, Siliguri, Chittagong). A photo of the area is far more reliably available than a photo of any one stop, and it can be identified by Wikidata id rather than by name search, which is the method that produced the wrong photos before.

## What Changes

- Add an **area photo** per destination: one credited photo that represents the destination's city or area, read from a new endpoint `GET /api/v1/destinations/{destination_id}/media`. It returns `{ area_name, items }` with at most one item. It is public, like the destination readiness read.
- Resolve the area by identity, in this order: the destination's own Wikidata entity, then the containing city (Nominatim reverse lookup at city scale) when the destination has no entity or the entity has no usable image.
- Pick the image from that entity in this order: the Wikidata main image (`P18`), then the Wikipedia lead image, with a still-image check and a size and shape rule on each (at least 1200 by 675 px, between 1.3:1 and 2.4:1). A lead image that is a map, flag, or logo is rejected. The Wikidata page banner (`P948`) is not used: banners are about 7:1 and 300 px tall, so a hero would show a blurry crop of them.
- Add an **alternative provider as a fallback**: Pexels stock photo, used only when no Wikimedia-family image is found. It stays off unless `PEXELS_API_KEY` is set, `pexels` is listed in `MEDIA_SOURCES`, and its image host is allowed. Its photo is accepted only when its description shares a distinctive word with the area name, and its credit says it is a stock photo of the area.
- Cache the result on the destination, with the same rule as stop photos: store "no photo" only when every called provider answered cleanly; leave it unresolved after an error so the next read retries.
- Return the area name from the Wikidata English label, falling back to the destination name, so the caption reads "Dhaka" and not a Bengali string or "Uttora Bank Ltd".
- Add `PEXELS_API_KEY`, `MEDIA_AREA_BUDGET_SECONDS`, and a small per-destination in-process dedupe and failure cooldown.

### Non-goals

- No change to `POST /planner/generate`, `PlaceOut`, `DestinationOut`, `GET /trips/{id}/media`, or the stop photo ladder.
- No image bytes stored or proxied. The API returns URLs and credit only.
- No backfill job for the existing 300-odd destinations. They resolve on first read.
- No Unsplash or Pixabay. Unsplash needs a download call and says it is for non-automated use; Pixabay forbids permanent hotlinking. The provider slot stays open for them later.
- No change to how destinations are searched, created, or named.
- No Google Places photos.

### AGENT.md constraints that apply

- External HTTP only inside `src/geo/`: the area resolver and the Pexels adapter live there, and Nominatim calls reuse the geocoder's throttle, user agent, and retry rules.
- Router → Service → Repository only; the new route returns `ApiResponse[T]`.
- All settings through `get_settings()`; no new package.
- Media never runs on the generate path; the architecture guard that keeps `src/planner/service.py` and `src/travel_engine/` from importing media must still pass.
- Missing evidence is a miss, not a guess. No photo is better than a wrong one.

### Conflicts and prerequisites to flag

- `fix-place-media-accuracy` is applied but not archived. This change builds on its credit cleaner, still-image rule, URL policy, and hit / miss / error model, so it must land after that change is merged.
- ADR-016 says media is a sibling read, never a field on `PlaceOut`. This change follows that for destinations too, and records the rule in a new ADR-018.
- The Pexels fallback needs a key the project does not have yet. Until a key exists and one real response is recorded as a fixture, the fallback ships inert.

## Capabilities

### New Capabilities

- `destination-area-media`: one credited, identity-resolved photo for a destination's area, with a cache that never stores a transient error as "no photo", and an optional labelled stock fallback.

### Modified Capabilities

(none — `place-media` stop behavior is unchanged; its `fix-place-media-accuracy` delta is still pending, so this change does not touch it)

## Impact

- **guideagent code:** new `src/geo/area.py` (area identity), a new area ladder and Pexels adapter under `src/geo/media/`, new `src/destinations/media_service.py`, a new route in `src/destinations/router.py`, a shared read-time filter extracted from `src/places/media_service.py`, `src/config.py`, `.env.example`.
- **Database:** additive migration on `destinations`: nullable `media` (JSONB), `area_name`, `area_wikidata`. Downgrade drops only those columns. No data rewrite.
- **API:** one new additive route. `PlaceMediaOut.source` gains the value `pexels`, which only the new route returns.
- **Frontend:** a sibling change `trip-area-hero` in `guideagent-frontend` consumes the route. Apply this backend change first, then regenerate the frontend types.
- **Docs:** ADR-018, `docs/context.md`, `docs/FE_guide.md`; parent vault note for `docs/context/symptoms.md` and the open question in `docs/context/free-media-map-guidebook.md`.
- **External services:** Nominatim lookup and reverse (1 request per second, shared throttle), Wikidata, Wikipedia, Commons, and optionally Pexels (200 requests per hour, 20,000 per month; one call per destination, then cached).
