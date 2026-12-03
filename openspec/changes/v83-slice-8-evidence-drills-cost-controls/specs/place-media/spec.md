## MODIFIED Requirements

### Requirement: Media resolves in a fixed provider order
`MEDIA_ENRICH_ENABLED` MUST default to false. While it is false, media reads MUST NOT call a media provider. While it is true, resolution MUST try the OSM image tag, then Wikimedia, then OpenTripMap, skipping a source that is not enabled or that cannot be called. OpenTripMap MUST be skipped when its existing API key is empty. A Wikimedia call MUST send a non-empty User-Agent taken from settings; when no user agent is available the Wikimedia source MUST be skipped. Each provider call MUST have an explicit timeout, a bounded retry, and an empty-list fallback. A provider miss MUST NOT raise a 500. Media HTTP MUST NOT run inside `POST /planner/generate`. The system MUST NOT import a media client from `src/planner/service.py` or from `src/travel_engine/`.

A stored showable item MUST have `url`, `source` of `osm`, `wikimedia`, or `opentripmap`, a non-empty `attribution`, and `fetched_at`. A result with a missing attribution MUST NOT be stored as showable. A result whose URL is not `https`, whose host is not on the configured media host allowlist, or whose URL carries embedded credentials MUST NOT be stored as showable and MUST NOT be returned by any media read. The host allowlist MUST be read from settings and MUST NOT be hardcoded outside configuration. A rejected URL MUST be logged with its provider and rejection reason, without logging the full URL query string. The system MUST NOT add `google` or `stock` as a source. No media proxy is required.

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

#### Scenario: Plain http URL is dropped
- **WHEN** a provider returns a credited URL that uses `http`
- **THEN** it is not stored as showable and is not returned

#### Scenario: Host outside the allowlist is dropped
- **WHEN** an OSM image tag points at a host that is not on the configured allowlist
- **THEN** it is not stored as showable and the next provider is tried

#### Scenario: Embedded credentials are dropped
- **WHEN** a provider returns a URL containing a username or password
- **THEN** it is not stored as showable and is not returned

#### Scenario: Non-photo treatment remains when everything is rejected
- **WHEN** every provider result is rejected by URL validation
- **THEN** the read returns an empty list and the status is not 500

## ADDED Requirements

### Requirement: Only free media providers are active until a referral provider is approved
The media provider set MUST contain only free providers: the OSM image tag, Wikimedia, and OpenTripMap. The host allowlist MUST contain only hosts that those free providers serve media from. A provider that is paid, or that works through a referral or affiliate program, MUST NOT be added to the provider order or the allowlist by this change. Adding one MUST be a separate, explicit change. No stored or returned media item MAY carry a referral or affiliate link.

#### Scenario: Allowlist holds only free-provider hosts
- **WHEN** the default allowlist is reviewed
- **THEN** every host in it is traced to a recorded response from one of the three free providers

#### Scenario: A referral provider is not active
- **WHEN** media resolution runs with every provider enabled
- **THEN** no referral or affiliate provider is called and no item carries a referral link
