## ADDED Requirements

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
The rewritten drill log MUST state that no explicit cancel route exists and that client abort is the cancel signal. It MUST state that per-flag on-then-off with an isolated planner cache proves flag logic only, and that a shared planner cache can still serve a flag-on result after the flag is turned off. Gradual enablement of the flags affected by that cache gap MUST stay held until a later change fixes the cache key.

#### Scenario: Cancel row names client abort
- **WHEN** the drill log is updated for close-out
- **THEN** the cancel entry says client abort is the signal and does not claim an explicit cancel route

#### Scenario: Cache gap remains a hold
- **WHEN** the per-flag on-then-off live drill passes with an isolated cache
- **THEN** the log still records the shared-cache rollback gap and the rollout checklist still holds the affected flags
