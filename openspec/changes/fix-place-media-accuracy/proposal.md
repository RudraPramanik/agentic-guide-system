## Why

With `MEDIA_ENRICH_ENABLED` on, a real 18-stop Dhaka trip got photos for 15 stops, but several were wrong or broken: a Wikimedia photo of an Idaho temple for a Dhaka church, a Singapore kebab restaurant for "Kebab on 7", Yazd's Jame Mosque for Dhaka's Jame Mosque, two `.pdf` gazette files returned as "photos", and credits stored as half-stripped markup (`href="..." class="new" title="...">Mohammad Reza Domiri Ganji`). The frontend now hides the worst of this, but a wrong photo with a credit is worse than no photo. The cause is in the backend resolver, so the fix belongs here.

## What Changes

- Wikimedia resolution accepts a photo only when it is tied to the place by evidence, tried in this order: the place's `wikimedia_commons` tag (a `File:` title, or a `Category:` title resolved to an image in that category), an OSM `image` tag that points at a Commons file, the place's Wikidata image (`P18`), the place's Wikipedia lead image, and finally a Commons search by coordinates whose file title shares a distinctive word with the place name. The blind search by place name is removed. No evidence means no photo.
- Only still images are showable: Commons `mime` must be JPEG, PNG, WebP, or GIF and the width must be at least 400 px. PDF, TIFF, SVG, audio, and video are rejected.
- Credits are converted to plain text with a real HTML parser (standard library, no new package), so no markup reaches `attribution`.
- A provider error (timeout, connection error, HTTP 429, HTTP 5xx) is no longer cached as "resolved, nothing found". Only a clean miss from every provider that could be called is stored as `[]`. An error leaves `places.media` null so the next read retries.
- `GET /trips/{id}/media` resolves unresolved places concurrently (default 4 at a time) inside a time budget (default 15 s, under the frontend's 20 s timeout), then writes the cache in one commit. A place that did not finish in time stays null and returns an empty list for that read.
- Rollout adds a one-time reset (`UPDATE places SET media = NULL`) so rows stored by the old matcher, including wrong matches and permanent `[]` misses, are resolved again. No schema migration.
- No change to any route, DTO, or OpenAPI schema. The frontend needs no change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `place-media`: the cache requirement changes (errors are not cached as misses; a one-time reset invalidates rows from the old matcher), and four requirements are added: photos need evidence tying them to the place, only still images are showable, credits are plain text, and trip media resolves with bounded concurrency inside a time budget.

## Impact

- Code: `src/geo/media/wikimedia.py` (rewrite as an evidence ladder), `src/geo/media/__init__.py` (hit, miss, or error outcome per provider), `src/geo/media/osm_image.py` and `src/geo/media/opentripmap_preview.py` (report errors), a new `src/geo/media/credit.py`, `src/places/media_service.py` (concurrent resolve, budget, error-aware caching), `src/config.py` and `.env.example` (two settings).
- Tests: `tests/geo/test_media.py`, `tests/places/test_media.py`, new recorded Commons and Wikidata fixtures under `tests/fixtures/`.
- Docs: amend ADR-016 (`docs/v8.2/adr/016-place-media.md`), `docs/context.md`, and the rollout note for the reset.
- External calls: `commons.wikimedia.org` (already used) and `www.wikidata.org` (new host, API only). Both stay inside `src/geo/media/`, with the existing User-Agent rule, timeouts, bounded retry, and fail-soft behavior.
- API and frontend: none. `MEDIA_ALLOWED_HOSTS` is unchanged.

## AGENT.md constraints that apply

- Geo and provider calls only inside `src/geo/`; the new Wikidata call lives in `src/geo/media/`.
- Every external call has a named fallback and never raises a 500.
- Router calls Service only; Service calls Repository only.
- All env access through `get_settings()`.
- No new package; credit cleaning uses the standard library.
- Media HTTP stays out of generate; `src/planner/service.py` and `src/travel_engine/` must not import the media package (the existing G16 guard).

## Non-goals

- A media proxy, stock photos, or a Google source (ADR-016 still forbids them).
- Multiple photos per place, a gallery, or licence text in the credit.
- Changing the fixed provider order or `MEDIA_SOURCES` semantics.
- Fixing the missing `category` on `TripPlaceOut`, or any frontend work.
- Enabling `MEDIA_ENRICH_ENABLED` by default. Rollout stays a separate decision.
