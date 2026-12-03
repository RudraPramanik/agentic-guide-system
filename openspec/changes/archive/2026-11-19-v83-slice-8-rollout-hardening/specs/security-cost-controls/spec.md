## Purpose

Closes Slice 8.4 with an evidence-based §15 security review and cost controls whose numeric limits are derived from measured baselines, not invented constants.

## ADDED Requirements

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
