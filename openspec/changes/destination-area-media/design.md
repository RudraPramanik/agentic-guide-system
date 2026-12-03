## Context

See `proposal.md` for why. Current state that shapes the approach:

- Stop photos come from `src/geo/media/` (facade plus the Wikimedia, OpenStreetMap, and OpenTripMap providers). `fix-place-media-accuracy` gave them an evidence ladder, a still-image rule, a plain-text credit cleaner, a URL policy, a hit / miss / error result type, and a read-time re-check. This change reuses all of that and does not touch the stop ladder.
- A destination row has `name`, `country`, `display_name`, `osm_place_id` (for example `node/3411073296` or `relation/62422`), `lat`, and `lng`. It has no image or Wikidata field. The geocoder does not request Nominatim `extratags`, so a Wikidata id is never stored. There is no `GET /destinations/{id}`; the destination routes are search, resolve, readiness, and prepare.
- Destination names are whatever Nominatim returned. In the local database they include "Mall Road", "Uttora Bank Ltd", "Dooars Taste", and Bengali names.
- A probe of the 30 busiest destinations (Nominatim lookup by OSM id, then Wikidata) found: 25 with a Wikidata entity, 19 of those with an image that passes the hero rule (main image or Wikipedia lead, at least 1200 by 675 px, 1.3:1 to 2.4:1). The other 11 have no passing image of their own (for example Delhi's lead is a portrait, and the street, bank, and café destinations have no entity or only a venue entity with no image). 19 of 25 entities also have a page banner, but banners measure about 2100 by 300 or 5000 by 750 (7:1), too short for a hero. For the 6 venue-like destinations (streets, a bank, a café, an embassy), a Nominatim reverse lookup at city scale reached a city with an entity in all 6 (Dhaka, Darjeeling, Siliguri, Chittagong). Reverse results come back in the local script (for example the Bengali name for Dhaka), which is why the caption uses the English Wikidata label. Whether every one of those cities has a usable image is checked in the first task.
- Nominatim calls must go through `src/geo/` and respect its 1 request per second throttle.

## Goals / Non-Goals

**Goals:**

- A hero photo for most destinations, found by identity, with no wrong-place photos from name search.
- A cache that treats a transient failure as "try again", as stop photos now do.
- A labelled stock fallback that can be switched on later without code changes.
- No cost on the generate path and no new package.

**Non-Goals:**

- Re-resolving or backfilling existing destinations in bulk.
- Storing Wikidata ids at destination creation (possible later; not needed for correctness).
- Changing the stop photo ladder or its endpoints.
- Image resizing or proxying on our side.

## Decisions

### 1. Area identity: own entity, then containing city

A new `src/geo/area.py` does two Nominatim calls, both through the geocoder's throttle, user agent, and retry rules:

1. `lookup?osm_ids=<N|W|R><id>&extratags=1&format=jsonv2` for the destination's own `wikidata` tag.
2. `reverse?lat&lon&zoom=10&extratags=1&format=jsonv2` for the containing city's `wikidata` tag and name. This call is made only when step 1 gave no entity, or the entity yielded no usable image.

Candidates are tried in that order. The first that yields a passing image wins, and its Wikidata id and English label are stored as `area_wikidata` and `area_name`.

**Why identity and not a name search:** the wrong stop photos came from searching by name. A Wikidata id cannot be a different place with the same name.

**Why lazy and not at creation:** the existing rows have no id, so a lazy path is needed anyway. One path serves old and new destinations. Adding `extratags=1` to the geocoder is a later optimization, not a prerequisite.

**Alternatives:** (a) search Wikipedia by destination name and check coordinates: works for cities, fails for "Mall Road" and Bengali names; (b) use the destination's own point to find the nearest Wikipedia article: ambiguous in dense cities; (c) reverse lookup first: loses the destination's own image when it has one (for example Ghoom's main image).

### 2. Image choice from an entity

One Wikidata call (`wbgetentities`, props `claims|labels|sitelinks`, English label and English Wikipedia site link) gives the main image (`P18`), the English label, and the Wikipedia title. Candidate files are then read through the existing Commons `imageinfo` helper (`url|extmetadata|mime|size`), so credit extraction and the still-image check are reused.

Order: main image, then Wikipedia lead image (through the existing lead-image helper). A file passes only if it is a still image, at least 1200 px wide and 675 px tall, with width between 1.3 and 2.4 times height. For lead images only, a file name containing a map, locator, flag, coat-of-arms, seal, or logo marker is rejected.

**Why not the page banner (`P948`):** it is curated for a wide header, but it is about 7:1 and 300 to 750 px tall. The frontend hero is 16:9 on phones and 21:9 on wide screens and fills its height, so a 300 px banner is upscaled about 2x on a retina screen and shows only a third of its width. The 675 px height and 2.4:1 limits exclude banners and panoramas by rule, not by a special case. Wikivoyage's lead is also not used: it can be a map (Goa).

**Why 1200 by 675 and 1.3 to 2.4:** 1200 px is the least that stays sharp across the hero on a normal screen, 675 is 16:9 at that width, and the ratio band keeps portraits and near-squares (which waste the crop) and panoramas (which blur) out. A 4000 by 2667 photo (3:2) passes, and so does a 4:3 photo (ratio 1.33), which is the shape of many ordinary camera photos. A first floor of 1.4 wrongly rejected the Chittagong and Mumbai lead images (4096 by 3072 and 3751 by 2812), so the spike (task 1.1) moved it to 1.3. In a 30-destination check, 19 destinations passed from their own entity before that change. Spike result for the fallback cities: Dhaka (lead 1884 by 1080) and Darjeeling (lead 3093 by 2021) pass, Siliguri passes (lead 1800 by 1016), Chittagong passes only at 1.3 (lead 4096 by 3072; its main image is a portrait collage), Mumbai passes at 1.3 (lead 3751 by 2812; its main image is a 2.67:1 panorama), and Delhi has no passing image (portrait lead, no main image) so it reaches the stock fallback or the frontend's next hero choice.

**Alternative:** a scoring model over many candidates. Rejected: more calls and more complexity for a single image, and the fixed order already prefers curated files.

### 3. Pexels as an inert-by-default fallback

An adapter `src/geo/media/pexels.py` calls `GET https://api.pexels.com/v1/search` with `query="<area_name> <country>"`, `orientation=landscape`, `size=large`, `per_page=5`, and the key in the `Authorization` header. It accepts the first photo that passes the same size and shape rule as above and whose `alt` text shares a distinctive word with the area name, using the existing name-match helper. The returned image is the provider's `landscape` rendition (1200 by 627), which needs no client-side crop. The credit is "Photo by {photographer} on Pexels", plain text. `source` is `pexels`.

It runs only if all of these hold: `PEXELS_API_KEY` is set; `pexels` is in `MEDIA_SOURCES`; the Wikimedia-family step produced no photo for every candidate; `images.pexels.com` is in `MEDIA_ALLOWED_HOSTS`. The URL policy rejects the result when the host is not allowed, so a missing allowlist entry makes the adapter harmless.

**Why Pexels:** a free key, 200 requests per hour and 20,000 per month, hotlinking is the documented use, and it asks for photographer credit. Our usage is one call per destination, then cached, so the budget is ample.

**Why not Unsplash:** its guidelines require a download call and say the API is for "non-automated" experiences, and the demo tier is small. **Why not Pixabay:** permanent hotlinking is not allowed, so we would have to host the images.

**Why the `alt` check:** a stock search by place name is the failure mode we removed for stops. Pexels gives no coordinates, so the description is the only evidence. A description that does not name the area is a miss.

**Allowlist rule:** the existing comment in `config.py` says a host is added only with a recorded sample. The key is needed to record one, so adding the host is a task that waits for the key.

**Credit link:** Pexels asks for a link back "when possible". The media DTO has no link field and this change does not add one; the plain-text credit names the photographer and the provider. A link field is a possible later addition.

### 4. Storage and error semantics on the destination

An additive migration adds `destinations.media` (JSONB, nullable), `destinations.area_name` (varchar 255, nullable), `destinations.area_wikidata` (varchar 32, nullable). Null `media` means unresolved; `[]` means resolved with no photo; a non-empty list is returned after the read-time re-check. The area columns are written only when a photo is stored (`area_wikidata` stays NULL for a stock photo). A clean miss stores `media = []` with NULL area columns; an unresolved read stores nothing.

The facade returns `AreaResolution(items, area_name, area_wikidata, clean)`. `clean` is false when any called provider errored and nothing was found. The service stores `[]` only when `clean` is true, and stores any found item regardless. This is the same rule as stop photos and reuses `ProviderResult` and `MediaProviderError`.

**Why on the destination and not the trip:** trips share destinations, so one resolution serves every trip to the same place.

**Alternative:** a separate `destination_media` table. Rejected: one row per destination, never queried by anything but id.

### 5. Shared read-time filter

`_items_from_cache` in `src/places/media_service.py` becomes a shared function in `src/geo/media/` that takes the allowed source set. Stops pass `{osm, wikimedia, opentripmap}`; destinations pass those plus `pexels`. `PlaceMedia.source` gains the value `pexels`; stop reads never show it because their set excludes it. No behavior change for stops, proved by the existing tests.

### 6. Service, route, and bounded work

`src/destinations/media_service.py` holds the read. The route is added to `src/destinations/router.py` and returns `ApiResponse[DestinationMediaOut]` with `area_name` and `items`.

- **Budget:** one resolution is wrapped in a wall-clock budget, `MEDIA_AREA_BUDGET_SECONDS` (default 10, at most 19). On expiry the work is cancelled, nothing is stored, and the response is 200 with no items.
- **Dedupe:** an in-process lock per destination id means concurrent reads cause one resolution; the later reader re-reads the stored result.
- **Cooldown:** after a failed or timed-out resolution, the same destination is not resolved again for 60 seconds in this process, so a page refresh storm cannot hammer Nominatim or Wikimedia.
- **Writes:** the database write happens in the request task, as in the stop service.

These are in-process only. With several workers a destination could resolve twice; that is harmless because the result is idempotent.

### 7. Settings

`PEXELS_API_KEY` (empty by default), `MEDIA_AREA_BUDGET_SECONDS`. The existing `MEDIA_ENRICH_ENABLED` turns the whole feature off. `MEDIA_SOURCES` gains the optional token `pexels`; the default value is unchanged, so stock is off by default even if a key is present.

### 8. Resilience contracts for the new calls

| Call | Timeout and retry | On failure |
|---|---|---|
| Nominatim lookup and reverse | Geocoder rules: throttle 1 per second, retry on timeout and connect error, no retry on 403 or 429 | Candidate step is an error; destination stays unresolved |
| Wikidata `wbgetentities` | 10 s, one retry on timeout or 5xx, none on 429 | Error |
| Commons `imageinfo`, Wikipedia lead | Same as the stop ladder | Error |
| Pexels search | 10 s, one retry on timeout or 5xx, none on 429 | Error; stock is skipped for this read |
| Whole read | `MEDIA_AREA_BUDGET_SECONDS` | 200, no items, unresolved |

Every failure returns 200 with no items. None raises a 5xx.

## Risks / Trade-offs

- [The reverse lookup returns an unexpected area, for example a district name] → The `area_name` is the entity's English label and is shown as the caption, so the photo is always captioned with what it depicts; city scale (zoom 10) matched the expected city in all 6 probed cases.
- [Siliguri and Chittagong may have no usable image] → The ladder falls through to the stock fallback if enabled, else the frontend shows the next hero choice; the spike task checks them.
- [A lead image that is a map or logo passes the size rule] → The file-name marker list rejects the known cases; the list is small and is a heuristic. Main images are curated by editors, which is why they come before the lead image.
- [Commons licenses differ and some require attribution] → The credit comes from Commons `extmetadata` through the existing cleaner; an item with no credit is not returned.
- [The Pexels terms or limits change] → The adapter is optional and behind a key and a source token; removing the token turns it off.
- [A stock photo is mistaken for a photo of the destination] → Its credit names Pexels, the caption in the frontend labels it stock, and it is used only after every real photo fails.
- [Nominatim public usage limits] → One lookup per destination, then cached; the throttle is shared with the geocoder; `NOMINATIM_BASE_URL` can point at a private instance.
- [A destination is resolved twice across workers] → Idempotent; accepted.

## Migration Plan

1. Merge `fix-place-media-accuracy` first.
2. Add the Alembic revision after `f2c5a6b78d94` with the three nullable columns. Downgrade drops only those columns.
3. Ship with `MEDIA_ENRICH_ENABLED` as it is. No reset is needed: the new columns start null.
4. Enable `pexels` only after a key is set, a real response is recorded, and the host is added to the allow list.
5. Rollback: set `MEDIA_ENRICH_ENABLED=false` (the route returns empty), or remove `pexels` from `MEDIA_SOURCES` for the stock fallback only. Downgrade if the columns must go.

## Open Questions

- Resolved by the spike (task 1.1): the limits are 1200 by 675 and 1.3 to 2.4 (see the note under the size rule).
- Live check (task 6.1, 2026-11-28, flag on, no Pexels key): 27 of the 30 busiest local destinations returned a Wikimedia photo (first read 3 to 11 s, cached second read about 0.03 s). The three misses were `دبي` (Dubai), `Grand Trunk Road` and `Sohra (Cherrapunji)`; they return an empty 200 and the frontend shows the next hero choice. Two destinations have area names that differ from their own name because the stored OSM id points elsewhere (`NEWYORK` shows Bunkyō-ku, `বাংলাদেশ` shows Fulbaria Upazila); the caption names the area shown, so it is honest, but the destination data itself is questionable and is not fixed by this change.
- The cooldown length (60 s is the starting point).
- Whether to also request `extratags` at destination creation so new destinations skip the lookup call. Safe to defer.
