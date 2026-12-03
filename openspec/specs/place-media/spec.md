# place-media Specification

## Purpose

Resolves one credited photo per place after a trip exists, and serves it from sibling reads so generate and `PlaceOut` stay unchanged.

## Requirements

### Requirement: Media resolves in a fixed provider order
`MEDIA_ENRICH_ENABLED` MUST default to false. While it is false, media reads MUST NOT call a media provider. While it is true, resolution MUST try the OSM image tag, then Wikimedia, then OpenTripMap, skipping a source that is not enabled or that cannot be called. OpenTripMap MUST be skipped when its existing API key is empty. A Wikimedia call MUST send a non-empty User-Agent taken from settings; when no user agent is available the Wikimedia source MUST be skipped. Each provider call MUST have an explicit timeout, a bounded retry, and an empty-list fallback. A provider miss MUST NOT raise a 500. Media HTTP MUST NOT run inside `POST /planner/generate`. The system MUST NOT import a media client from `src/planner/service.py` or from `src/travel_engine/`.

A stored showable item MUST have `url`, `source` of `osm`, `wikimedia`, or `opentripmap`, a non-empty `attribution`, and `fetched_at`. A result with a missing attribution, or a URL that is not `http` or `https`, MUST NOT be stored as showable. The system MUST NOT add `google` or `stock` as a source. No media proxy is required.

#### Scenario: Flag off makes no media HTTP
- **WHEN** `MEDIA_ENRICH_ENABLED` is false and a caller reads place media
- **THEN** the item list is empty and no media provider is called

#### Scenario: Missing attribution is dropped
- **WHEN** a provider returns a URL and no attribution
- **THEN** that URL is not in the stored showable list

#### Scenario: Provider miss is an empty list
- **WHEN** every enabled provider fails or returns nothing
- **THEN** the read returns an empty list and the status is not 500

#### Scenario: OpenTripMap without a key is skipped
- **WHEN** the OpenTripMap key is empty and an earlier source also misses
- **THEN** OpenTripMap is not called and the list stays empty

### Requirement: Credited media is cached on the place
The place row MUST persist showable items on `places.media`. Null MUST mean the place has not been resolved. An empty list MUST mean resolution ran and nothing was showable. A later read of a non-null cache MUST NOT call providers again. `PlaceOut` MUST NOT gain a media field. The public place list payload MUST stay free of media items.

#### Scenario: First resolve fills the cache
- **WHEN** the flag is true, `places.media` is null, and one provider returns a credited https URL
- **THEN** the column stores that item and the read returns it

#### Scenario: Cached empty list is not refetched
- **WHEN** `places.media` is an empty list
- **THEN** the read returns an empty list and does not call a provider

#### Scenario: PlaceOut stays free of media
- **WHEN** a caller gets the place by id
- **THEN** the place payload has no media list

### Requirement: Media reads are sibling envelopes
`GET /api/v1/places/{place_id}/media` MUST return `ApiResponse` with a list of showable items, or an empty list. An unknown place MUST be 404. Access MUST match the existing single-place read.

`GET /api/v1/trips/{trip_id}/media` MUST return `ApiResponse` whose items are keyed by the routed stops' `place_id`. Ownership MUST match trip read, including guest-cookie mismatch as 403. `suggested` and `removed` rows MUST NOT be included. When `stop_status` is absent, every persisted trip place MUST be included. Each stop with nothing resolved MUST appear with an empty list. This route MUST NOT change GeoJSON or trip JSON.

#### Scenario: Place media envelope
- **WHEN** a known place has one cached credited item
- **THEN** the place media route returns that item inside `ApiResponse`

#### Scenario: Trip media follows ownership
- **WHEN** a guest cookie does not match the trip session
- **THEN** the trip media route responds 403 and returns no items

#### Scenario: Routed stops only
- **WHEN** a trip has a confirmed stop and a suggested row
- **THEN** trip media includes the confirmed `place_id` and omits the suggested row
