# ADR-016 — Media facade, places.media cache, and attribution

## Context

Slice 9 needs a credited photo per stop after the trip is saved. Generate must stay inside 45 seconds. `PlaceOut` must not grow a media field that forces every list client to change.

## Decision

1. Media lives under `src/geo/media/`. Resolution order is fixed: OSM `image` tag, then Wikimedia, then OpenTripMap. `MEDIA_SOURCES` enables or disables sources; it does not reorder them.
2. A showable item requires `url`, `source` in `{osm,wikimedia,opentripmap}`, non-empty `attribution`, and `fetched_at`. Missing attribution is not stored. Attribution is plain text (`src/geo/media/credit.py`, 500 characters max); markup is removed before storage and again on read.
3. Cache on nullable `places.media` JSONB. Null = unresolved. `[]` = resolved empty (do not refetch). Non-null is returned as stored.
4. Reads are sibling envelopes: `GET /places/{id}/media` and `GET /trips/{id}/media`. Not folded into `PlaceOut`.
5. `MEDIA_ENRICH_ENABLED` defaults false. Media HTTP never runs inside generate. G16 forbids planner service and travel_engine from importing the media package.
6. No media proxy and no stock/`google` source in Slice 9.
7. **Errors are not misses.** Each provider returns hit, miss, error, or skipped. A timeout, connection error, HTTP 429, or 5xx is an error; a clean answer with nothing usable is a miss. The facade stores `[]` only when every called provider answered cleanly. A provider error with nothing found leaves `places.media` NULL, so the next read retries. A found item is stored even if another provider errored. A 429 is not retried.
8. **Evidence ladder for Wikimedia.** Each step runs only when its input exists: Commons tag (`File:` or `Category:`), OSM `image` tag that points at Commons, Wikidata `P18`, Wikipedia lead image, then a Commons `geosearch` within 200 m that keeps only titles sharing a distinctive word with the place name. There is no plain name search. A place with a name, coordinates, and no evidence is a miss.
9. **Still-image rule.** An item is showable only if its Commons media type is JPEG, PNG, WebP, or GIF and its width is at least 400 px, and its URL extension is not a document, audio, video, or vector type (PDF, DjVu, TIFF, SVG, OGG, WebM, MP4, and others). The same extension check runs again on read, so rows stored before this rule are not shown.
10. **Trip read budget.** `GET /trips/{id}/media` resolves unresolved routed stops with at most `MEDIA_RESOLVE_CONCURRENCY` in flight (default 4) and waits at most `MEDIA_TRIP_BUDGET_SECONDS` (default 15). Providers work on a `PlaceSnapshot`, never the ORM row. Unfinished stops are cancelled, stay NULL, and are returned as empty lists. Results are written in the request task with one commit. The response keeps trip order.

Amended 2026-11-27 by `fix-place-media-accuracy`. Rows stored before this change were cleared once (see `docs/v8.2/rollout_checklist.md`).

## Alternatives

1. **Fold media into PlaceOut.** Rejected — larger blast radius on list endpoints.
2. **Resolve during generate.** Rejected — latency and N11.
3. **Stock photo fallback labeled as the venue.** Rejected — N15.

## Consequences

- Flag-off generate stays byte-compatible with the snapshot suite.
- Frontend keeps the category gradient when the media list is empty.
- Rollback is `MEDIA_ENRICH_ENABLED=false`. `alembic downgrade` drops only `places.media`.

## Status

Accepted — 2026-11-18
