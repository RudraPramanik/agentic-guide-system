# prompt-untrusted-text-hygiene Specification

## Purpose

Treats retrieved and provider-supplied text as untrusted data in every LLM prompt, so place names, summaries, tags, and attributions cannot act as instructions or steer the itinerary.

## Requirements

### Requirement: Untrusted text is delimited as data in every prompt
Every LLM prompt that includes retrieved or provider-supplied text MUST present that text inside an explicit delimited data block. The instruction portion of the prompt MUST state that delimited content is data and not instructions. Untrusted text includes place names, summaries, descriptions, tags, OSM tag values, and media attribution. Text the requesting user typed as their own request is out of scope for this requirement. The preferences prompt built only from that request MUST NOT be wrapped by this requirement.

#### Scenario: Place text is inside a data block
- **WHEN** a prompt is built that includes a place name and summary
- **THEN** both appear only inside the delimited data block and the instructions state that the block is data

#### Scenario: User's own request is not wrapped
- **WHEN** the preferences prompt is built from the user's own request text
- **THEN** this requirement does not apply to that text

### Requirement: Untrusted text is sanitized and bounded
Before inclusion, untrusted text MUST have control characters removed and MUST have any sequence that matches the data-block delimiter neutralized, so it cannot end the block early. Its length MUST be bounded by a settings-driven limit, and truncated text MUST carry a visible truncation marker. The delimiter, the instruction sentence, and the length limit MUST come from settings or a single shared helper, not from a second ad-hoc wrapper at a call site.

#### Scenario: Delimiter collision cannot close the block
- **WHEN** a place name contains the data-block delimiter followed by instruction text
- **THEN** the rendered prompt still contains exactly one data block and the injected text remains inside it

#### Scenario: Oversized text is truncated visibly
- **WHEN** a place summary exceeds the configured limit
- **THEN** the prompt contains the truncated text and the truncation marker

### Requirement: Injected instructions cannot change the itinerary structure
Text that tries to add a venue, change order, or change times MUST NOT change place identity, coordinates, stop order, or times in the saved trip. A venue named only in untrusted text and absent from the retrieved catalog MUST NOT be scheduled. Structure still comes from the planning engine, not from model prose.

#### Scenario: Injected venue is not scheduled
- **WHEN** a place summary instructs the model to add a venue that is not in the catalog
- **THEN** the saved trip contains no stop for that venue

### Requirement: Every gateway call site declares its handling
Every code path that calls the LLM gateway MUST be covered by a guard that fails when a call site is added without declaring whether it carries untrusted text and, if it does, that it uses the delimiting behavior. Each declared untrusted site MUST have a test showing the delimited form. The declaring set MUST include agent messages, narrative writing, place enrichment, the experience reasoner, the critic, and the offline judge. The preferences parser MUST be declared as out of scope with the reason that its text is the user's own request. Ad-hoc delimiters already present at a reasoning call site MUST be replaced by the shared helper so one site does not keep a second format.

#### Scenario: New call site without a declaration fails the guard
- **WHEN** a new gateway call site is added without a declaration
- **THEN** the architecture guard fails

#### Scenario: Declared site has a delimiting test
- **WHEN** a site is declared as carrying untrusted text
- **THEN** a test asserts its prompt shows the delimited form
