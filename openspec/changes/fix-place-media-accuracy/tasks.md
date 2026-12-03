## 1. Baseline and spike

- [x] 1.1 Record the "before" table for the 18-stop Dhaka trip (`36be01ac-c9e0-49e9-9c67-396cdb3a94bc`) and one hill-station trip: per stop, the stop name, the stored file title, the source, and whether it is right, wrong, a document, or missing. Save it under the change folder as `before.md`. Known wrong today: the Idaho Falls temple, the Yazd Jame Mosque, the Singapore kebab restaurant, and two PDF files.
- [x] 1.2 Spike the real Commons and Wikidata calls with a proper User-Agent (Commons imageinfo with `mime|size`, `categorymembers`, `geosearch` at 100, 200, and 500 m, Wikidata `wbgetclaims` for `P18`, the Wikipedia lead image) and record one response each as a fixture under `tests/fixtures/`. Use the results to set the radius and minimum width, and note the chosen values in `design.md` Open Questions.

## 2. Plain-text credits and the still-image rule

- [x] 2.1 Add `src/geo/media/credit.py`: a function that returns plain text from an attribution using `html.parser.HTMLParser`, `html.unescape`, whitespace collapse, trim, 500 character cap, and "Wikimedia Commons" when empty. Unit tests for a linked author, a half-stripped fragment from the real stored data, entities, markup-only, and a plain name.
- [x] 2.2 Add the still-image check (media type in JPEG, PNG, WebP, GIF; width at least the chosen minimum) and a read-time extension check, in `src/geo/media/`. Unit tests for a PDF, a TIFF, an SVG, an audio file, a 200 px image, and a 1200 px JPEG.
- [x] 2.3 Apply the credit cleaning and the extension check to items read from `places.media` in `src/places/media_service.py`, so rows stored earlier are shown clean. Test with a stored row that has half-stripped markup and a stored `.pdf`.

## 3. Evidence ladder in the Wikimedia provider

- [x] 3.1 Replace the title and search logic in `src/geo/media/wikimedia.py` with the ladder from design Decision 1. Each step makes no call when its input is missing. Send `iiprop=url|extmetadata|mime|size` on every Commons call.
- [x] 3.2 Commons tag step: a `File:` title fetches that file; a `Category:` title lists up to 10 file members and takes the first that passes the still-image rule. Tests for both, using the recorded fixtures.
- [x] 3.3 OSM `image` tag step: derive the `File:` title from a Commons file page URL and from an `upload.wikimedia.org` Commons URL (including percent-encoded names). Ignore other hosts. Tests for each URL shape and for a non-Commons host.
- [x] 3.4 Wikidata step (`www.wikidata.org` `wbgetclaims` for `P18`) and Wikipedia lead image step (`lang:Title`). Tests for a place with a claim, with no claim, and with a malformed tag.
- [x] 3.5 Coordinate step: Commons `geosearch` near the place, then the distinctive-word filter from the design (accent folding, stop words, generic place words, Unicode letters), picking the nearest passing file. Tests: an unrelated nearby title is rejected, a related title is accepted, a place with no name is skipped, a Bengali name token matches.
- [x] 3.6 Remove the plain name search. Test that a place with a name, coordinates, and no evidence returns a miss even when a text search would have found a file.
- [x] 3.7 Run the credit function on every Commons item before it is returned.

## 4. Hit, miss, or error

- [x] 4.1 Make each provider (`wikimedia`, `opentripmap_preview`, `osm_image`) report error for a timeout, connection error, HTTP 429, or HTTP 5xx, and miss for a clean answer with nothing usable. Do not retry a 429. Tests per provider.
- [x] 4.2 Change the facade in `src/geo/media/__init__.py` to return the items plus whether every callable provider answered cleanly. Keep the fixed order and `MEDIA_SOURCES` behavior. Update `tests/geo/test_media.py`.
- [x] 4.3 In `src/places/media_service.py`, store `[]` only when the facade reports a clean result; store any found item regardless of other errors; leave the column null on an error with no item. Tests for the three cache scenarios in the spec.

## 5. Concurrent trip resolve with a budget

- [x] 5.1 Add `MEDIA_RESOLVE_CONCURRENCY` (default 4) and `MEDIA_TRIP_BUDGET_SECONDS` (default 15) to `src/config.py` and `.env.example`.
- [x] 5.2 Add a frozen snapshot of the place fields providers need (id, osm id, name, tags, latitude, longitude) and make providers take it instead of the ORM row. Update the provider tests.
- [x] 5.3 Rework `list_for_trip`: deduplicate unresolved routed stops, resolve them behind the semaphore, wait up to the budget, cancel unfinished tasks, write finished results in the request task, commit once, and keep the original response order. The single-place read keeps working on the same resolver.
- [x] 5.4 Add a summary log line with resolved, empty, errored, and timed-out counts and elapsed time, with no URLs. Tests: budget expiry returns 200 with finished items and empty lists for the rest and leaves unfinished rows null; a rerun resolves the rest; concurrency never exceeds the cap; response order is unchanged.
- [x] 5.5 Confirm the architecture guard (no media import from `src/planner/service.py` or `src/travel_engine/`) still passes.

## 6. Docs and rollout

- [x] 6.1 Amend ADR-016: errors are not cached as misses, the evidence ladder, the still-image rule, and the one-time reset. Update `docs/context.md` and the rollout notes with the reset command and the "check the count first" step.
- [x] 6.2 Update `docs/FE_guide.md` only if its media section describes the old behavior; the contract itself is unchanged.

## 7. Proof

- [x] 7.1 Run `pytest tests/geo tests/places tests/trips tests/architecture tests/snapshots -q` and confirm green. Confirm `/openapi.json` is unchanged by diffing it before and after.
- [x] 7.2 Run the one-time reset on the local database, turn on `MEDIA_ENRICH_ENABLED` for the API process only, and read the same two trips. Fill an `after.md` table in the same format as `before.md`. Confirm: none of the wrong matches in 1.1 remain, no PDF, credits are plain text, and the first read of the 18-stop trip finishes within the budget. Report the hit rate before and after honestly, including any stops that lost a photo.
- [x] 7.3 Break it on purpose: make Commons return 429 and confirm the stops stay null and the read returns 200; make it time out and confirm the same; turn the flag off and confirm empty lists with no provider call.
- [x] 7.4 Reset `places.media` to null on the local database and restart the API without the flag, so local state matches the starting point.
