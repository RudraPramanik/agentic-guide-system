# security-cost-controls Specification

## Purpose

Closes Slice 8.4 with an evidence-based §15 security review and cost controls whose numeric limits are derived from measured baselines, not invented constants.

## Requirements

### Requirement: Security review is evidence against real paths
The repository MUST add a security review document under `docs/v8.2/` that maps each §15 control (untrusted retrieved text in prompts, tool allowlists, ownership on trips and runs, geometry validation and radius clamp, SSRF posture on provider URLs, no agent DB/shell/SQL access, production rate limiting not process-local) to a concrete code path or test. An unmet control MUST be listed as open with an owner. The review MUST NOT mark a control done without a path or test citation.

#### Scenario: Ownership control cites run and trip checks
- **WHEN** the security review covers run-status and trip reads
- **THEN** it cites the ownership enforcement paths and the tests that cover guest mismatch 403

#### Scenario: Uncited control stays open
- **WHEN** a §15 control has no file or test citation
- **THEN** the review lists it as open and Slice 8.4 is not complete

### Requirement: Production multi-worker rate limiting uses Redis
When the API runs with more than one worker, `REDIS_URL` MUST be set and the rate limiter MUST use the Redis backend. An empty `REDIS_URL` in that posture MUST be treated as a configuration fault documented in the security review and ops checklist. Single-worker local development MAY keep the in-memory backend. Fail-open on Redis errors remains allowed only as already specified for transient backend errors, not as a substitute for configuring Redis in production.

#### Scenario: Multi-worker with empty Redis is a fault
- **WHEN** production is configured for multiple workers and `REDIS_URL` is empty
- **THEN** the security review and rollout checklist record a configuration fault and do not claim production rate limiting is shared

### Requirement: Daily LLM spend cap is derived from measured cost
A daily LLM spend cap setting MAY be introduced only after `docs/v8.2/baseline_metrics.md` records a measured cost-per-trip value with a named command and run artifact. The default cap MUST be computed from that measured value times an explicit configured headroom factor from settings — not a hard-coded currency amount in source. Until cost-per-trip is measured, no daily cap MUST be claimed as active, and unmeasured cost MUST NOT be treated as zero.

#### Scenario: Unmeasured cost blocks claiming an active cap
- **WHEN** cost per trip is still marked unmeasured
- **THEN** no daily spend cap is advertised as enforcing and settings do not invent a dollar amount in code

#### Scenario: Measured cost enables a derived cap
- **WHEN** baseline_metrics records a measured cost per trip from a named run
- **THEN** the configured daily cap equals that measured value times the settings headroom factor for the expected daily trip volume used in the ops doc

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

### Requirement: A documented command derives a recommended daily spend cap
The repository MUST provide a documented derivation that computes a recommended daily spend cap as measured cost per trip multiplied by the expected daily trip volume multiplied by a headroom factor, with all three inputs supplied explicitly. The derivation MUST refuse to produce a value when cost per trip is unmeasured, unpriced, or zero, and MUST print its inputs and their sources with the result. The derivation MUST NOT write settings, MUST NOT enable the spend cap, and MUST NOT place a currency amount in source as a default.

#### Scenario: Unmeasured cost refuses a recommendation
- **WHEN** cost per trip is still unmeasured
- **THEN** the derivation prints a refusal naming that input and produces no recommended cap

#### Scenario: Unpriced cost refuses a recommendation
- **WHEN** token prices are unset so cost per trip is null
- **THEN** the derivation refuses and prints that prices are missing

#### Scenario: Explicit inputs produce a printed recommendation
- **WHEN** measured cost, expected volume, and headroom are all supplied
- **THEN** the derivation prints the product and cites each input source without changing settings
