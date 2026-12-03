## Purpose

Give each destination one credited, correctly identified photo of its city or area, so a trip can show a real hero image even when its individual stops have no photo. The photo is found by identity (Wikidata), is never stored as bytes, and a transient provider failure is never remembered as "no photo".

## ADDED Requirements

### Requirement: Area media is a public sibling read on the destination
The API SHALL expose `GET /api/v1/destinations/{destination_id}/media` returning an `ApiResponse` whose data has an `area_name` (text or null) and `items` (a list holding at most one credited photo). The route SHALL NOT require authentication. An unknown destination id SHALL return 404. The destination output and the place output SHALL NOT gain a media field.

#### Scenario: A destination with a photo
- **WHEN** a client reads the media of a destination whose area has a usable photo
- **THEN** the response is 200 with one item holding `url`, `source`, `attribution`, and `fetched_at`, and an `area_name`

#### Scenario: Unknown destination
- **WHEN** a client reads the media of a destination id that does not exist
- **THEN** the response is 404 with the standard error body

#### Scenario: No authentication needed
- **WHEN** a client with no cookie and no token reads the media of an existing destination
- **THEN** the response is 200, not 401 or 403

#### Scenario: Existing outputs are unchanged
- **WHEN** a client reads a destination search result or a place
- **THEN** the response has no media field

### Requirement: The area is identified by Wikidata, not by a name search
The system SHALL identify the area through candidate entities tried in order: the destination's own Wikidata entity, then the entity of the city that contains the destination's point (a city-scale reverse lookup). The system SHALL move to the next candidate when the current one has no entity or none of its images is usable. The system SHALL NOT search for photos by the destination's name text in the Wikimedia family.

#### Scenario: A city destination uses its own entity
- **WHEN** the destination is a city or town with a Wikidata entity that has a usable image
- **THEN** that entity supplies the photo and the area name

#### Scenario: A venue destination falls back to its city
- **WHEN** the destination is a bank, café, or street with no Wikidata entity and its point lies inside a city that has one
- **THEN** the city's entity supplies the photo, and the area name is the city's name, not the venue's

#### Scenario: An entity with no usable image falls back to its city
- **WHEN** the destination's own entity has no usable image but its containing city has one
- **THEN** the city's photo is returned

#### Scenario: No name search
- **WHEN** a destination has no entity and no containing city entity
- **THEN** the Wikimedia family returns no photo, even if a text search for the name would have found a file

### Requirement: The image is chosen in a fixed order and must suit a wide hero
For one entity, the system SHALL consider, in this order, the entity's main image and its Wikipedia lead image, and SHALL return the first that passes the checks. An image SHALL pass only if it is a still image (JPEG, PNG, WebP, or GIF), is at least 1200 px wide and at least 675 px tall, and has a width between 1.3 and 2.4 times its height. A lead image SHALL also be rejected when its file name marks it as a map, locator, flag, coat of arms, seal, or logo. The system SHALL NOT return a document, audio, video, or vector file. The system SHALL NOT use the entity's page banner image.

#### Scenario: Main image wins
- **WHEN** an entity has a main image and a lead image that both pass
- **THEN** the main image is returned

#### Scenario: Lead image used when the main image fails
- **WHEN** an entity has no main image, or its main image is 3000 by 4000 px, and its lead image is 3093 by 2021 px
- **THEN** the lead image is returned

#### Scenario: A 4:3 photo passes
- **WHEN** an entity's lead image is 4096 by 3072 px
- **THEN** it passes the size and shape rule

#### Scenario: Portrait lead image rejected
- **WHEN** an entity has no main image, and its lead image is 3252 by 3856 px
- **THEN** that lead image is rejected and the next candidate is tried

#### Scenario: Map lead image rejected
- **WHEN** a lead image passes the size rule but its file name marks it as a map
- **THEN** it is rejected

#### Scenario: Thin banner or panorama rejected
- **WHEN** an image is 2100 by 300 px
- **THEN** it is rejected, because it is under 675 px tall and wider than 2.4 times its height

#### Scenario: Small image rejected
- **WHEN** an image is 900 px wide
- **THEN** it is rejected

### Requirement: A stock photo is a labelled fallback, off by default
When no Wikimedia-family photo is found for any candidate, the system MAY return one stock photo from the configured stock provider (Pexels). It SHALL do so only when the stock provider has a key, is enabled in the media source list, and its image host is on the allowed host list. The photo SHALL be accepted only when it passes the same size and shape rule as a Wikimedia-family photo, and its description shares a distinctive word with the area name. Its attribution SHALL state the photographer and the provider as plain text, for example "Photo by Jane Doe on Pexels", and its `source` SHALL be `pexels`. A stock photo SHALL NOT be returned when a Wikimedia-family photo exists.

#### Scenario: Stock used only as a last resort
- **WHEN** no Wikimedia-family photo is found and the stock provider is enabled and returns a matching landscape photo
- **THEN** the response has one item with source `pexels` and a "Photo by … on Pexels" credit

#### Scenario: Stock does not outrank a real photo
- **WHEN** a Wikimedia-family photo is found
- **THEN** the stock provider is not called

#### Scenario: Description must match the area
- **WHEN** the stock provider's top results describe a different place than the area name
- **THEN** none is accepted and the result is a miss

#### Scenario: Inert without a key
- **WHEN** the stock provider has no key, or `pexels` is not in the media source list, or its host is not allowed
- **THEN** it is not called, or its result is rejected, and the response is the Wikimedia-family result only

### Requirement: Credits and URLs follow the provider URL policy
Every returned photo SHALL have an `https` URL on an allowed host with no embedded credentials, and a non-empty plain-text attribution of at most 500 characters with no markup. A photo that fails any of these SHALL NOT be returned or stored.

#### Scenario: Markup in a credit
- **WHEN** a Commons credit contains a link tag
- **THEN** the returned attribution is the visible text only

#### Scenario: Disallowed host
- **WHEN** a provider returns a URL on a host that is not allowed
- **THEN** that photo is rejected

### Requirement: The result is cached on the destination without remembering errors
The system SHALL cache the area result on the destination. A destination with no cached result is unresolved. The system SHALL store an empty result only when every provider it called answered cleanly, and SHALL store a found photo regardless of other errors. When a provider call fails with a timeout, a connection error, HTTP 429, or HTTP 5xx and no photo was found, the destination SHALL stay unresolved so the next read tries again. The system SHALL NOT retry an HTTP 429 within one read. A cached result SHALL be checked again against the URL, still-image, and credit rules when it is read, so a result stored before a rule changed is not shown.

#### Scenario: Clean miss is remembered
- **WHEN** every called provider answers and none has a photo
- **THEN** an empty result is stored and the next read makes no provider call

#### Scenario: Error is not remembered
- **WHEN** Commons answers HTTP 429 and nothing else has a photo
- **THEN** the destination stays unresolved and the next read calls the providers again

#### Scenario: Found photo kept despite another error
- **WHEN** one candidate errors but a later candidate yields a photo
- **THEN** the photo is stored

#### Scenario: Old cached row is re-checked
- **WHEN** a stored photo URL has a disallowed extension or its credit contains markup
- **THEN** the response drops the photo or shows the cleaned credit

### Requirement: The area name is a readable English label
The `area_name` SHALL be the English label of the chosen entity, or the destination's own name when the label is missing, and SHALL be null when no area was resolved. It SHALL name the area the photo shows, which can differ from the destination's own name.

#### Scenario: Native-script destination
- **WHEN** a destination is named in Bengali and its entity has the English label "Dhaka"
- **THEN** `area_name` is "Dhaka"

#### Scenario: Venue destination
- **WHEN** a destination named "Uttora Bank Ltd" resolves to its containing city
- **THEN** `area_name` is the city's name

### Requirement: Area media is bounded, fail-soft, and never on the generate path
When media is disabled the route SHALL return 200 with `area_name` null and no items, and SHALL make no provider call. A read SHALL stop waiting after a configured budget and return 200 with no items, leaving the destination unresolved. Two reads of the same unresolved destination at the same time SHALL cause one resolution, not two. After a failed resolution the same destination SHALL NOT be resolved again for a short cooldown. A provider failure SHALL never turn the response into a 5xx. Trip generation SHALL NOT call this feature.

#### Scenario: Flag off
- **WHEN** media is disabled and a client reads the route
- **THEN** the response is 200 with no items and no provider is called

#### Scenario: Budget expiry
- **WHEN** resolution takes longer than the budget
- **THEN** the response is 200 with no items and the destination stays unresolved

#### Scenario: Concurrent reads
- **WHEN** two clients read the same unresolved destination at the same moment
- **THEN** the providers are called once and both receive the same result

#### Scenario: Cooldown after failure
- **WHEN** a resolution just failed and another read arrives within the cooldown
- **THEN** the response is 200 with no items and no provider is called

#### Scenario: Generate is untouched
- **WHEN** a trip is generated
- **THEN** no area media provider is called
