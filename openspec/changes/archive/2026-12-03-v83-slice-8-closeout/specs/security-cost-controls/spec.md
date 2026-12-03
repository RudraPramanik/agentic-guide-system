## ADDED Requirements

### Requirement: Prompt and media review items close only with this change's tests
The security review under `docs/v8.2/` MUST mark the untrusted-text control met only when it cites the delimiting tests and the architecture call-site guard from this change. It MUST mark the media URL control met only when it cites the scheme and host validation tests already covering free providers. A control without those citations MUST stay open with an owner. No other §15 control may be marked met by this change unless its citation is already present.

#### Scenario: Prompt item cites the delimiting tests
- **WHEN** the review is updated after the hygiene tests pass
- **THEN** the untrusted-text item is met and the citation names those tests

#### Scenario: Uncited item stays open
- **WHEN** a §15 control still has no test citation
- **THEN** the review lists it open with an owner and does not call Slice 8.4 fully closed on that control

### Requirement: Media enrich stays internal until the media review item is met
`MEDIA_ENRICH_ENABLED` MUST remain default false. The rollout record MUST hold that flag beyond an internal stage until the media URL review item is marked met with its test citation. Meeting the item MUST NOT by itself advance the flag.

#### Scenario: Flag stays off after the review item is met
- **WHEN** the media URL item is marked met
- **THEN** the flag default is still false and the rollout checklist does not move it to gradual
