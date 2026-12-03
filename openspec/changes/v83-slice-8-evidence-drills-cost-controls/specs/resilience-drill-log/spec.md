## ADDED Requirements

### Requirement: Drills run in two forms and both are required before gradual
Each required drill MUST exist as an automated, deterministic fault-injection test that runs in CI, and as a live operator drill against a disposable stack. The automated pass is required before limited beta for the dependent flags. Both the automated pass and a recorded live pass are required before gradual for the dependent flags. The log MUST label a simulated pass and a live pass distinctly.

#### Scenario: Automated pass alone does not reach gradual
- **WHEN** a drill has a passing automated test and no recorded live pass
- **THEN** gradual enablement of the dependent flags is refused

### Requirement: Faults are injected without changing shared configuration
A drill MUST inject a dependency failure by directing the configured endpoint for that dependency at an unreachable address for the drill process only. A drill MUST NOT edit the operator's environment file or any shared configuration. After the drill, the process MUST be discarded or restored with no residual setting change.

#### Scenario: Operator environment file is untouched
- **WHEN** a live drill runs
- **THEN** the operator environment file is byte-identical before and after

### Requirement: Each outage drill asserts the named fallback and a terminal outcome
For Qdrant, OSRM, Nominatim, and LLM outages, a drill MUST assert all of: the response is not a 500, the named fallback for that dependency is observed in the response, log, or evaluation row, the run (when run tracking is on) reaches a terminal status, and an evaluation row exists for the generation. A drill that exceeds the generation ceiling without a terminal outcome MUST be recorded as fail.

#### Scenario: OSRM outage uses the routing fallback
- **WHEN** OSRM is unreachable during a generation that uses a routing mode that calls it
- **THEN** the generation completes without a 500, the routing fallback is recorded on the evaluation row, and the run is terminal

#### Scenario: LLM outage ends in a terminal named outcome
- **WHEN** the LLM provider is unreachable during generation
- **THEN** the generation ends within the ceiling with a terminal outcome, not a 500, and an evaluation row exists

### Requirement: Per-flag on-then-off restores baseline behavior with the planner cache isolated
For each V2 flag, a drill MUST run the same suite with the flag on and then with it off in the same environment, with the planner cache isolated so that no entry from the flag-on run can be served, and the flag-off result MUST be identical to the flag-off baseline. The drill MUST also show that no cached settings or compiled planner graph state from the flag-on run alters the flag-off result. The drill log MUST label this result as proving flag logic only, not full rollback.

#### Scenario: Flag off after on matches baseline
- **WHEN** a flag is enabled for one run and then disabled for the next with the planner cache isolated
- **THEN** the second run's stable fields are identical to the flag-off baseline

#### Scenario: Settings and graph singleton do not leak
- **WHEN** a flag-on run is followed by a flag-off run in the same process after the settings cache is cleared
- **THEN** the flag-off run uses the flag-off behavior and not state kept from the flag-on run

### Requirement: The planner cache rollback gap is recorded until it is fixed
The planner cache key does not currently include the itinerary-affecting flags, so a result produced with a flag on can be served after that flag is turned off, for as long as the cache entry lives. Until a later change fixes the key, the drill log and the rollout checklist MUST each state this gap, state that the kill-switch is not a complete rollback through the planner cache, and hold advancement of the affected flags beyond internal use. The gap MUST NOT be described as resolved, and the drill MUST NOT be described as proving full rollback.

#### Scenario: The gap is stated in both documents
- **WHEN** an operator reads the drill log and the rollout checklist
- **THEN** both state the planner cache rollback gap, name the affected flags, and show the hold

#### Scenario: A drill pass does not claim full rollback
- **WHEN** the per-flag on-then-off drill passes with the cache isolated
- **THEN** its log entry says the result covers flag logic and that the planner cache gap remains open

### Requirement: Disconnect and reconnect never duplicate a trip
With run tracking on, a client disconnect during generation MUST leave the run in a terminal status with a recorded disconnect reason, and MUST NOT save a trip. A reconnect using the same idempotency key MUST NOT create a second trip. When the generation finished before the disconnect was handled, the reconnect MUST return the existing trip.

#### Scenario: Disconnect ends in a terminal cancelled run
- **WHEN** the client disconnects mid-generation with run tracking on
- **THEN** the run is terminal with failure code `client_disconnect` and no trip is saved

#### Scenario: Reconnect with the same key creates no duplicate
- **WHEN** the client reconnects with the same idempotency key after a completed generation
- **THEN** the existing trip is returned and the number of trips for that key stays one

### Requirement: Cancel is the client abort until an explicit route exists
The drill log MUST record that no explicit cancel route exists and that client abort is the cancel signal. An explicit cancel route is a last resort: it MUST be considered only when drill evidence shows client abort is insufficient, and this change MUST NOT add one. The cancel drill MUST pass only when, after disconnect, no further LLM usage is accumulated beyond the call already in flight.

#### Scenario: No spend after abort
- **WHEN** the client aborts mid-generation
- **THEN** recorded token usage stops growing after the call in flight completes

#### Scenario: No cancel route is added
- **WHEN** this change is implemented
- **THEN** no new cancel endpoint exists and the drill log names client abort as the cancel signal

### Requirement: Drill evidence is a cited artifact
Each drill run MUST write a machine-readable evidence artifact recording drill id, date, git sha, operator, environment class, form (simulated or live), assertions with observed values, and outcome. The drill log entry MUST cite that artifact path. A log entry without a cited artifact MUST NOT be marked pass.

#### Scenario: Entry without artifact is not a pass
- **WHEN** a drill log entry claims pass and cites no artifact
- **THEN** it is treated as not passed
