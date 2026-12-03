## Purpose

Guarantees that every planner generation, including timed-out, aborted, and cancelled ones, leaves one evaluation row with a measured duration and a persisted run context, so latency, abort rate, spend, and rollout partitioning are computed from real data instead of defaults.

## ADDED Requirements

### Requirement: Generation duration is measured on every terminal path
Each planner generation MUST record its wall-clock duration, in whole milliseconds, from the start of generation to the moment its terminal outcome is known. The measurement MUST use a monotonic clock. It MUST be recorded for success, clarification, generation timeout, recursion abort, controlled abort, and cancellation. The stored value MUST be the measured duration. A default of zero MUST NOT stand in for a value that was never measured.

#### Scenario: Successful generation stores its measured duration
- **WHEN** a generation completes successfully after a controlled elapsed time
- **THEN** its evaluation row stores that elapsed time in milliseconds

#### Scenario: Timeout stores the time spent up to the ceiling
- **WHEN** a generation is ended by the generation timeout
- **THEN** its evaluation row stores a duration that is not less than the configured timeout minus the clock resolution and is not zero

#### Scenario: Clarification stores its duration
- **WHEN** a generation ends with a clarification request
- **THEN** its evaluation row stores the measured duration of that turn

### Requirement: A cancelled generation still records an evaluation
When a client disconnect or other cancellation ends a generation, the system MUST still write exactly one evaluation row for it. That row MUST mark the run as aborted, MUST carry the token usage accumulated up to cancellation, and MUST carry the measured duration. The write MUST complete even though the generation task was cancelled, MUST be bounded by an explicit timeout, and MUST NOT mask the cancellation. A failure to write MUST be logged and MUST NOT raise to the caller. A cancelled generation MUST NOT persist a trip.

#### Scenario: Disconnect writes one aborted row
- **WHEN** the client disconnects while the planner graph is running
- **THEN** exactly one evaluation row exists for that generation with the aborted marker set and a non-zero duration

#### Scenario: Partial token usage is preserved
- **WHEN** a generation is cancelled after at least one LLM call completed
- **THEN** the evaluation row's token usage equals the usage accumulated before cancellation

#### Scenario: Evaluation write failure does not mask cancellation
- **WHEN** the evaluation write fails during cancellation cleanup
- **THEN** the failure is logged, the cancellation still propagates, and no trip is saved

### Requirement: Run context is persisted with the evaluation
Each evaluation row MUST persist a run context object recording the facts needed to partition measurements. It MUST contain the flags in effect for that generation, the routing mode, and the terminal status. It MUST contain the run id when run tracking is on, the location strategy when the V2 location path ran, the validator finding codes (possibly an empty list), the LLM provider derived from the configured model route, and the soft-fallback reasons that occurred. It MUST contain the cost estimate and its price basis when token prices are configured. An optional value with no real source MUST be omitted. A fabricated default MUST NOT replace an absent value. Evaluation rows written before this change MUST remain readable and MUST be recognizable as having no run context.

#### Scenario: Flag-off generation records its flags and routing
- **WHEN** a generation completes with every V2 flag false
- **THEN** its run context lists each flag as false and records the routing mode in effect

#### Scenario: Location strategy recorded only when the path ran
- **WHEN** a generation runs with the V2 location path on
- **THEN** its run context records the search-area strategy that was used
- **AND** a generation with that path off has no location strategy in its run context

#### Scenario: Unpriced generation omits cost
- **WHEN** no token prices are configured
- **THEN** the run context contains no cost estimate rather than a zero

#### Scenario: Legacy rows are distinguishable
- **WHEN** an evaluation row was written before this change
- **THEN** it has no run context and measurement tooling can exclude it

### Requirement: The schema change is additive and reversible
Adding the run context MUST be an additive, backward-compatible migration. Upgrading, downgrading by one revision, and upgrading again on a disposable database MUST succeed, and existing evaluation rows MUST be unchanged by it.

#### Scenario: Migration round trip on a disposable database
- **WHEN** the migration is applied, rolled back one revision, and applied again
- **THEN** every step succeeds and pre-existing evaluation rows keep their values
