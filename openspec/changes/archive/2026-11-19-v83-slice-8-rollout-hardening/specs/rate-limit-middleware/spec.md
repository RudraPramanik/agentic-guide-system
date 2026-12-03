## ADDED Requirements

### Requirement: Production shared limiting requires Redis configuration
The rate-limit capability already selects Redis when `REDIS_URL` is set. For Slice 8 production hardening, multi-worker production deployments MUST set a non-empty `REDIS_URL` so limits are shared across workers. Documentation and the security review MUST state that empty `REDIS_URL` yields process-local memory limiting, which MUST NOT be described as production-complete for multi-worker hosts. Existing fail-open behavior on transient Redis errors MUST remain unchanged.

#### Scenario: Ops checklist distinguishes backends
- **WHEN** an operator reviews the production checklist with `REDIS_URL` empty
- **THEN** the checklist records in-memory limiting and does not claim shared production rate limits

#### Scenario: Redis URL selects Redis backend
- **WHEN** `REDIS_URL` is set to a reachable Redis instance
- **THEN** the process uses the Redis rate-limiter backend for middleware limits
