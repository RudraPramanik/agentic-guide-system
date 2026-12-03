## ADDED Requirements

### Requirement: The enforced spend cap is an explicit operator setting
The enforced daily LLM spend cap MUST be an explicit operator setting that defaults to off. The source MUST NOT contain a currency amount or a default cap. Until the operator sets it, no daily cap MUST be claimed as active, and unmeasured cost MUST NOT be treated as zero. Enforcement behavior is specified by the `daily-spend-cap` capability and cost derivation by the `llm-cost-accounting` capability. A recommended value derived from measured cost per trip is owned by the later baseline change.

#### Scenario: No cap is claimed before the operator sets one
- **WHEN** the operator has not set a cap value
- **THEN** no daily spend cap is advertised as enforcing and no amount exists in code

### Requirement: Production posture check flags process-local shared state
At startup, when the environment is production and `REDIS_URL` is empty, the system MUST log a structured configuration fault stating that rate limiting and the planner cache are process-local and not shared across workers. The check MUST NOT block startup by default, because a single worker is valid. A settings-controlled strict mode MUST, when enabled, fail startup in that posture. The check MUST NOT change fail-open behavior on transient Redis errors.

#### Scenario: Production without Redis logs a fault
- **WHEN** the environment is production and `REDIS_URL` is empty
- **THEN** startup logs the configuration fault and continues

#### Scenario: Strict mode fails startup
- **WHEN** strict mode is enabled, the environment is production, and `REDIS_URL` is empty
- **THEN** startup fails with a clear configuration error

#### Scenario: Development is unaffected
- **WHEN** the environment is not production and `REDIS_URL` is empty
- **THEN** no configuration fault is logged for process-local state

### Requirement: Open review items close only with evidence
The security review MUST mark the prompt-delimitation item and the media-URL item as met only when it cites the covering tests. Until then they MUST remain open with an owner, and enabling `MEDIA_ENRICH_ENABLED` at limited beta or later MUST be blocked while the media-URL item is open.

#### Scenario: Media beta is blocked while the URL item is open
- **WHEN** the media-URL review item is open
- **THEN** the rollout checklist holds `MEDIA_ENRICH_ENABLED` below limited beta

#### Scenario: Met item cites tests
- **WHEN** the prompt-delimitation item is marked met
- **THEN** the review cites the test files that cover each declared call site

## REMOVED Requirements

### Requirement: Daily LLM spend cap is derived from measured cost
**Reason**: It specified that the default cap is computed at runtime from the measured value times headroom. That hides the expected-volume assumption inside a formula and couples request handling to a documentation artifact.
**Migration**: Replaced by "The enforced spend cap is an explicit setting with a derived recommendation" here, plus the `daily-spend-cap` and `llm-cost-accounting` capabilities. The cap becomes an explicit setting and the derivation becomes a documented, tested script with all inputs visible.
