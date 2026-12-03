# resilience-drill-log Specification

## Purpose

Defines required resilience drills for Slice 8.3 and the evidence log that proves each named fallback actually recovers, so rollout does not advance on untested rollback stories.

## Requirements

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

### Requirement: A live drill pass cites a live artifact
A catalog row for Qdrant unavailable, OSRM unavailable, Nominatim unavailable, LLM unavailable, SSE disconnect with reconnect, client-abort cancel, Alembic upgrade then downgrade then upgrade, and each V2 flag on-then-off MUST be marked passed only when `docs/v8.2/drill_log.md` cites an evidence artifact produced by running that drill. The citation MUST name the artifact path and MUST label the run `simulated` or `live`. A simulated pass MUST NOT be rewritten as a live pass. Code inspection, a green unit test with no artifact, or a fixtures-only eval run MUST NOT mark a live row passed.

#### Scenario: Simulated outage does not close the live row
- **WHEN** the automated fault-injection suite passes for Qdrant unavailable and no live artifact has been committed
- **THEN** the live Qdrant row stays pending and gradual rollout for retrieval-dependent flags stays blocked

#### Scenario: Live pass names the artifact
- **WHEN** an operator runs the OSRM outage on a disposable stack and the named routing fallback is observed
- **THEN** the drill log marks that row passed, labels it live, and cites the evidence file

#### Scenario: A failed live drill stays a gap
- **WHEN** a live drill returns a 500, exceeds the generation ceiling, or does not show the named fallback
- **THEN** the log records fail with the artifact and does not mark the row passed

### Requirement: The close-out log states the cancel signal and the cache gap
The rewritten drill log MUST state that no explicit cancel route exists and that client abort is the cancel signal. It MUST state that per-flag on-then-off with an isolated planner cache proves flag logic only. After the planner cache key includes the itinerary-affecting flag fingerprint, the log MUST record that the shared-cache flag-mismatch gap is closed. Until that fingerprint is committed, the log MUST continue to state that a shared planner cache can serve a flag-on result after the flag is turned off and that gradual enablement of the affected flags stays held for that reason.

#### Scenario: Cancel row names client abort
- **WHEN** the drill log is updated for close-out
- **THEN** the cancel entry says client abort is the signal and does not claim an explicit cancel route

#### Scenario: Cache gap remains a hold
- **WHEN** the per-flag on-then-off live drill passes with an isolated cache and the fingerprint is not yet committed
- **THEN** the log still records the shared-cache rollback gap and the rollout checklist still holds the affected flags

#### Scenario: Cache gap is closed after the fingerprint
- **WHEN** the fingerprint is committed and documented
- **THEN** the drill log records the shared-cache flag-mismatch gap as closed and no longer cites that gap alone as the reason those flags stay held
