## MODIFIED Requirements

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
