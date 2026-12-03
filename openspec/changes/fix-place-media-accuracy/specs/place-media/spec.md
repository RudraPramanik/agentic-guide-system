## MODIFIED Requirements

### Requirement: Credited media is cached on the place
The place row MUST persist showable items on `places.media`. Null MUST mean the place has not been resolved. An empty list MUST mean resolution ran, every enabled provider that could be called answered, and none returned a showable item. A later read of a non-null cache MUST NOT call providers again. A read in which any provider call failed (timeout, connection error, HTTP 429, or HTTP 5xx) and no showable item was found MUST NOT store an empty list; the column MUST stay null so a later read retries. A read that finds a showable item MUST store it even when another provider failed. `PlaceOut` MUST NOT gain a media field. The public place list payload MUST stay free of media items.

#### Scenario: First resolve fills the cache
- **WHEN** the flag is true, `places.media` is null, and one provider returns a credited https URL
- **THEN** the column stores that item and the read returns it

#### Scenario: Cached empty list is not refetched
- **WHEN** `places.media` is an empty list
- **THEN** the read returns an empty list and does not call a provider

#### Scenario: PlaceOut stays free of media
- **WHEN** a caller gets the place by id
- **THEN** the place payload has no media list

#### Scenario: Clean miss is cached as empty
- **WHEN** every enabled provider that can be called answers with no showable item
- **THEN** the column stores an empty list and the read returns an empty list

#### Scenario: Provider error is not cached as a miss
- **WHEN** a provider call times out or answers HTTP 429 or 5xx and no other provider returns an item
- **THEN** the read returns an empty list, the status is not 500, and `places.media` stays null

#### Scenario: A hit survives another provider's error
- **WHEN** one provider fails and a later provider returns a credited https URL
- **THEN** the column stores that item

## ADDED Requirements

### Requirement: A photo must be tied to the place by evidence
A Wikimedia photo MUST be accepted only when evidence ties it to the place. Evidence MUST be tried in this order and the first showable result MUST win: the place's Commons tag (a `File:` title, or a `Category:` title resolved to a still image in that category); an OSM `image` tag that points at a Commons file; the place's Wikidata image; the place's Wikipedia lead image; and a Commons coordinate search near the place whose file title shares at least one distinctive word with the place name. A search by place name alone MUST NOT be used. A coordinate-search result whose title shares no distinctive word with the place name MUST be rejected. When no evidence yields a showable photo the provider MUST report a miss, and no photo MUST be shown.

#### Scenario: Commons file tag wins
- **WHEN** a place has a `File:` Commons tag that resolves to a showable still image
- **THEN** that file is the photo and no later evidence is tried

#### Scenario: Commons category tag resolves to an image in the category
- **WHEN** a place has a `Category:` Commons tag and that category holds a showable still image
- **THEN** a showable image from that category is the photo

#### Scenario: Wikidata image is used when there is no Commons tag
- **WHEN** a place has a Wikidata id with an image claim and no Commons tag
- **THEN** the claimed image is the photo, credited from its Commons record

#### Scenario: Nearby file with an unrelated title is rejected
- **WHEN** a place has no tag-based evidence and the nearest Commons file's title shares no distinctive word with the place name
- **THEN** that file is not used and the provider reports a miss

#### Scenario: Name-only search is not used
- **WHEN** a place has a name, coordinates, and no tag-based evidence, and no coordinate-search result matches the name
- **THEN** no photo is returned, even if a Commons text search for the name would find a file

### Requirement: Only still images are showable
A showable item MUST be a still image. The Commons record MUST report a media type of JPEG, PNG, WebP, or GIF and a width of at least 400 pixels. A document (PDF, DjVu), a TIFF, an SVG, an audio file, or a video file MUST NOT be stored as showable. A rejected candidate MUST fall through to the next evidence step or provider instead of ending resolution.

#### Scenario: A PDF is rejected
- **WHEN** the top Commons candidate is a PDF
- **THEN** it is not stored and the next candidate or evidence step is tried

#### Scenario: A tiny image is rejected
- **WHEN** a candidate image is 200 pixels wide
- **THEN** it is not stored as showable

#### Scenario: A JPEG that meets the size rule is accepted
- **WHEN** a candidate is a JPEG 1200 pixels wide with a credit
- **THEN** it is stored as showable

### Requirement: Credits are plain text
A stored `attribution` MUST be plain text: no HTML tags, no tag fragments, and no unescaped HTML entities. Whitespace MUST be collapsed and the value MUST be trimmed. When cleaning leaves an empty value for a Commons item, the attribution MUST be "Wikimedia Commons". The stored value MUST NOT exceed 500 characters.

#### Scenario: A linked author name becomes the name
- **WHEN** Commons returns an author as a link with attributes around the name
- **THEN** the stored attribution is the visible name only

#### Scenario: Entities are decoded
- **WHEN** Commons returns an author containing `&amp;`
- **THEN** the stored attribution contains `&`

#### Scenario: Markup-only credit falls back to the source name
- **WHEN** Commons returns an author value that is only markup
- **THEN** the stored attribution is "Wikimedia Commons"

### Requirement: Trip media resolves with bounded concurrency inside a time budget
`GET /api/v1/trips/{trip_id}/media` MUST resolve unresolved stops concurrently, with at most `MEDIA_RESOLVE_CONCURRENCY` provider resolutions in flight (default 4). The route MUST stop waiting after `MEDIA_TRIP_BUDGET_SECONDS` (default 15). A stop that had not finished by then MUST appear with an empty list for that response and MUST stay unresolved (`places.media` null). Stops that finished MUST be cached and returned. The response shape, ordering, ownership checks, and routed-stop filtering MUST NOT change. Resolved stops MUST NOT call a provider again.

#### Scenario: Slow providers do not hold the response past the budget
- **WHEN** some stops are still resolving when the budget ends
- **THEN** the route responds with the finished stops' items, the rest as empty lists, and the status is 200

#### Scenario: Unfinished stops are retried by the next read
- **WHEN** a stop did not finish within the budget and the trip media route is read again
- **THEN** that stop is resolved again and, if it finishes, its items are cached

#### Scenario: Concurrency is capped
- **WHEN** a trip has 18 unresolved stops and the cap is 4
- **THEN** no more than 4 stops are being resolved at the same moment

#### Scenario: Output order is unchanged
- **WHEN** stops resolve in a different order than their position in the trip
- **THEN** the response still lists stops by day number and order in day
