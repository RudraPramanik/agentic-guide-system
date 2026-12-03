## Context

See `proposal.md` for the problem. Current state, from reading the code and the local database:

- `resolve_wikimedia` builds a title from `tags["wikimedia_commons"]`, prefixing `File:` unconditionally, or falls back to the place name. A `Category:Shaheed Minar` tag becomes `File:Category:Shaheed Minar`, which has no image, so the provider returns a miss without ever trying anything else. Places without the tag go to a text search by name (`generator=search`, `gsrlimit=1`, no coordinates, no relevance check, no media-type check). That is where the Idaho temple, the Yazd mosque, the Singapore restaurant, and the PDFs come from.
- Local data (66,991 places): 1,162 carry `wikimedia_commons` (mostly `Category:` values), 4,404 carry `wikidata`, 2,512 carry `wikipedia`, 343 carry `image`, and exactly 1 carries an attribution tag. The OSM `image` provider requires an attribution tag, so it effectively never fires, while the `image` tag on those 343 places usually points at Commons.
- Every provider returns `None` for a timeout, a connection error, a 4xx, and a true miss alike, and the service caches the resulting `[]` permanently (ADR-016 says `[]` means "do not refetch"). A transient 429 or timeout therefore becomes a permanent "no photo".
- `list_for_trip` resolves places one at a time and commits after each. The 18-stop trip took about 25 s, close to the frontend's 20 s request timeout.
- The artist cleaning replaces `"<a "` with a space and strips only a few exact tags, which leaves `href="..." class="..." title="...">` in front of the name.

Constraints: all provider calls stay in `src/geo/media/` (AGENT.md geo rule), each call keeps its timeout, bounded retry, and fail-soft fallback, no new package, settings through `get_settings()`, and no route or DTO change.

## Goals / Non-Goals

**Goals:**
- A shown photo is tied to the place by evidence, or there is no photo.
- Showable items are still images with plain-text credits.
- Transient failures never become permanent misses.
- A trip's media read finishes well inside the frontend timeout.

**Non-Goals:**
- Changing the provider order, `MEDIA_SOURCES`, `MEDIA_ALLOWED_HOSTS`, or any public contract.
- Raising the hit rate at the cost of precision. A smaller number of correct photos is the target.
- A schema migration or a stored resolver version.

## Decisions

### 1. An evidence ladder replaces name search

Steps run in order and the first showable result wins. A step with no input (no tag) makes no network call.

1. `wikimedia_commons` tag. `File:` title: fetch that file. `Category:` title: list up to 10 file members and take the first that passes the still-image rule.
2. OSM `image` tag that is a Commons file page or an `upload.wikimedia.org` Commons URL: derive the `File:` title and fetch it, so the credit comes from Commons rather than from a tag nobody fills in.
3. `wikidata` tag: read the `P18` claim, then fetch the named file.
4. `wikipedia` tag (`lang:Title`): ask that wiki for its lead image file name, then fetch the file.
5. Commons coordinate search within 200 m of the place, filtered to file titles that share a distinctive word with the place name. Pick the nearest passing file.

A distinctive word is a name token, accent-folded and lower-cased, that is not a stop word or a generic place word (gate, mosque, church, museum, temple, fort, park, market, hall, road, and similar). Unicode letters count, so Bengali and Hindi names work. A place with no name skips step 5.

Why this order: steps 1 to 4 are identifiers someone attached to this exact place, so they are the most precise. Step 5 is the only guess, and it has two independent guards (distance and word overlap) before a photo is shown.

**Spike findings (task 1.2, recorded in `tests/fixtures/media/`):**
- The word filter compares Latin tokens. A Latin place name never matches a Bengali file title, so step 5 cannot rescue a Bengali-titled nearby file. For SAARC Fountain the nearby 200 m files are all Bengali titles (`সার্ক ফোয়ারা…`). Step 3 covers that case instead: Wikidata `Q7388426` has `P18 = Saarc Fowara1.JPG`. This is a deliberate precision trade-off: a missed photo is better than a guessed one, and the mismatch is recorded here rather than hidden.
- For Tiger Hill the 100, 200, and 500 m searches return the same top 10 (all within 35 m). The radius is not the limiting factor; the word filter is. The Wikipedia lead image (`Tiger_Hill_Darjeeling_West_Bengal_India_(3).JPG`, from `en:Tiger Hill, Darjeeling`) is the correct photo and is reached by step 4 before any nearby guess.
- Commons `imageinfo` with `iiprop=mime|size` returns `image/jpeg` at 2048 px for Asad Gate and `application/pdf` for the Hotel Chamberlin PDF, so the still-image rule can be decided from the record alone.

**Alternatives:** keep name search but add a title check (rejected: the wrong matches all had plausible titles and no coordinates to check against); use coordinates only (rejected: a nearby photo of a different building passes, so the name check stays); use a paid or key-based photo API (rejected by ADR-016 and the cost posture).

The OSM source stays in the fixed order but only handles hosts the allowlist permits. The `image`-tag-to-Commons path lives in the Wikimedia provider because the credit and licence come from Commons. Items it produces have `source: "wikimedia"`.

### 2. Still-image rule from the Commons record

Every Commons call asks for `iiprop=url|extmetadata|mime|size`. A candidate must report `mime` in `image/jpeg`, `image/png`, `image/webp`, `image/gif` and `width >= 400`. A rejected candidate does not end resolution; the ladder moves on (and for a category, the next member is tried). This is checked on the provider's own metadata, not the file extension, so a mislabeled file is still caught. The same extension check also runs on read as a cheap safety net for rows already stored.

### 3. Credits through the standard-library HTML parser

A small function in `src/geo/media/credit.py` removes markup, then runs `html.unescape`, collapses whitespace, and trims to 500 characters. Empty becomes "Wikimedia Commons". The same function runs on read so previously stored markup-heavy credits are also shown clean.

**Implementation note (deviates from the first draft):** the first version used `HTMLParser`. The stored credits are fragments with no leading `<a`, so the parser kept attribute text such as `href=…`, and a leftover `<a` swallowed a real author name. The shipped version uses three regex passes instead: remove complete tags (`<…>`, including `</…>` and `<!…>`), remove leftover attribute runs (`name="value" …>`), then unescape, turn stray brackets into spaces, and collapse whitespace. Tests in `tests/geo/test_media_credit.py` use the real stored strings.

**Alternative:** a regex that removes attribute pairs (what the frontend now does defensively). Rejected as the only defense: the backend cleans the stored value too, so the frontend check is a second layer, not the fix.

### 4. Each provider reports hit, miss, or error

The facade returns the items plus a flag for "every provider that could be called answered cleanly". A provider reports an error for a timeout, a connection error, HTTP 429, or HTTP 5xx, and a miss for a clean answer with nothing usable (including other 4xx responses, which the current code already treats as empty). The service stores `[]` only when the flag is true. If any item was found it is stored regardless. A 429 is not retried, to avoid hammering the provider.

**Alternative:** store `[]` with a `checked_at` and a TTL. Rejected: it needs a schema change, and the real bug is caching errors, not caching misses.

### 5. Providers work on a snapshot, not the ORM row

The service copies `id`, `osm_id`, `name`, `tags`, and the point from each unresolved `Place` into a frozen `PlaceSnapshot` (`src/geo/media/snapshot.py`; `point` is `(lat, lon)` or None), then runs providers on snapshots. The providers return a `ProviderResult` (`hit`, `miss`, `error`, or `skipped`); the OSM provider is synchronous and the Wikimedia and OpenTripMap providers are async. This is required for concurrency: the request's `AsyncSession` must not be touched from several tasks, and an ORM attribute access inside a task can trigger a lazy load. Providers do network I/O only; all database writes stay in the request task.

### 6. Concurrency with a deadline, one commit

`list_for_trip` finds the unresolved routed stops (deduplicated by place), resolves them as tasks behind a semaphore of `MEDIA_RESOLVE_CONCURRENCY` (default 4, in line with Wikimedia's guidance for polite clients), and waits up to `MEDIA_TRIP_BUDGET_SECONDS` (default 15, under the frontend's 20 s timeout). Finished tasks are written to their rows and committed once. Unfinished tasks are cancelled and their rows stay null, so the next read retries them. The response keeps the same order as today, built from the original row order rather than completion order.

A summary log line records counts of resolved, empty, errored, and timed-out stops plus the elapsed time, with no URLs.

**Alternative:** fire-and-forget background resolution after generate. Rejected: ADR-016 forbids media work in generate, and it needs a job system the backend does not have.

### 7. Invalidating old rows is an operational step, not a migration

Rows resolved by the old matcher include wrong matches and permanent `[]`. At rollout, run `UPDATE places SET media = NULL WHERE media IS NOT NULL` once. In production the flag has been off by default, so the count is expected to be zero or tiny; the runbook step is "check the count, then reset".

If someone forgets the reset, old rows keep being served. The read-time checks (still-image extension, clean credit) limit the damage, but a wrong match cannot be detected on read. That risk is accepted because the reset is one command and the rollout is flag-gated.

**Alternative:** a `media_resolver_version` column. Rejected for now: a migration for a one-time event. It becomes worth it if the matcher changes again.

### 8. Resilience contract for the new calls

| Call | Timeout | Retry | Fallback |
|------|---------|-------|----------|
| Commons API (imageinfo, categorymembers, geosearch) | existing 5 s connect, 8 s read | existing 2 attempts, 5xx and network only | error, then no photo from this step |
| Wikidata `wbgetclaims` (new host) | same | same | error, next step |
| Wikipedia lead image | same | same | error, next step |

All use the existing User-Agent rule; with no User-Agent the Wikimedia source is skipped as today. A failure never raises a 500.

## Risks / Trade-offs

- **Fewer photos** (no name search, stricter rules) → intended; measure the hit rate before and after on the same trips and report it. A photo of the wrong place is the worse failure.
- **Geosearch radius too tight or too loose** → 200 m is a starting point; tune it in the spike against real trips before locking it.
- **Wikimedia rate limits under concurrency** → cap of 4, a real User-Agent, no retry on 429, and errors are not cached so a limit only delays results.
- **Partial first load** → a slow trip returns some photos and some tiles on the first read; the frontend caches that read for 5 minutes, so the rest appear on the next fresh read. Acceptable; the alternative is a response that outlives the frontend timeout.
- **Reset forgotten** → described in Decision 7.
- **Wikidata and Wikipedia API shapes change** → each step is isolated and fail-soft; recorded fixtures pin the shapes in tests.

## Migration Plan

1. Deploy code with `MEDIA_ENRICH_ENABLED` unchanged (off by default).
2. Before turning the flag on anywhere: run the one-time reset after checking the row count.
3. Turn the flag on in a dev or staging environment, read a real trip, and compare against the before-table in the tasks.
4. Rollback: set the flag off. The data written is plain `places.media`, readable by the old code; no schema change to undo.

## Open Questions

- Resolved by the spike: geosearch radius is **200 m** (100, 200, and 500 m gave identical top results for Tiger Hill, so the radius does not change the outcome, and 200 m keeps the call tight). Minimum width is **400 px**. The spike did not produce a measurement that argues for another value; 400 px is a judgment call, and it stays a constant rather than a setting.
- Whether to add the licence short name to the credit later (for example "CC BY-SA 4.0"). Not needed for this change.
