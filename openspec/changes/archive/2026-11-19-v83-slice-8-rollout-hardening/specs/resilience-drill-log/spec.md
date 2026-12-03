## Purpose

Defines required resilience drills for Slice 8.3 and the evidence log that proves each named fallback actually recovers, so rollout does not advance on untested rollback stories.

## ADDED Requirements

### Requirement: Drill catalog is mandatory before gradual rollout
Before any V2 feature flag reaches the gradual stage, the repository MUST contain a drill log under `docs/v8.2/` that records, for each drill, the date, operator, procedure, observed outcome, and pass or fail. The catalog MUST include: per-feature flag rollback, Alembic upgrade then downgrade then upgrade on a disposable database, Qdrant unavailable, OSRM unavailable, Nominatim unavailable, LLM unavailable, SSE client disconnect with reconnect via run status, and explicit cancel when cancel exists. A missing drill entry MUST block gradual rollout for the flags that depend on that failure mode.

#### Scenario: Missing LLM-outage drill blocks gradual
- **WHEN** the drill log has no passed entry for LLM unavailable
- **THEN** gradual enablement of flags that spend LLM tokens is refused

### Requirement: Pass means the named fallback was observed
A drill passes only when the observed behavior matches the product's named fallback (for example haversine or Point-only geometry on OSRM down, empty or deferred enrichment on geo miss, terminal run status on abort, flag-off path restoring legacy generate). A drill that times out, returns a 500, or leaves a run non-terminal MUST be recorded as fail. Passing MUST NOT be claimed from code inspection alone.

#### Scenario: OSRM down without 500
- **WHEN** OSRM is unreachable during a generate that uses hybrid or osrm routing
- **THEN** the drill passes only if the response stays non-500 and the named routing fallback is observed and logged

#### Scenario: Code-read is not a pass
- **WHEN** an operator only greps the fallback branch and does not run the outage
- **THEN** the drill log MUST NOT mark that drill as passed
