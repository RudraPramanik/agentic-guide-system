## Purpose

Stops fresh generations from spending LLM tokens once the day's recorded spend reaches an operator-configured cap, without blocking free paths and without ever treating unknown cost as zero.

## ADDED Requirements

### Requirement: The spend cap is off unless fully configured
Enforcement MUST default to off. It MUST be active only when the enable setting is true, a cap value is set, and both token prices are set. When enforcement is enabled but the cap or either price is missing, the system MUST treat enforcement as inactive, MUST log a configuration fault at startup, and MUST NOT silently proceed as if a cap were active. The source MUST NOT contain a cap amount.

#### Scenario: Default configuration does not enforce
- **WHEN** the enable setting is left at its default
- **THEN** no generation is refused for spend reasons

#### Scenario: Enabled without prices is a configuration fault
- **WHEN** the enable setting is true and token prices are unset
- **THEN** enforcement is inactive and a configuration fault is logged at startup

### Requirement: Spend today is computed from stored cost estimates
Spend for the current day MUST be the sum of stored cost estimates of evaluation rows created since the start of the current UTC day. Rows with no cost estimate MUST be excluded from the sum, and their count MUST be surfaced in logs. Unknown cost MUST NOT be added as zero without being reported.

#### Scenario: Sum covers only today's rows
- **WHEN** rows exist from yesterday and today
- **THEN** only today's stored cost estimates are summed

#### Scenario: Unpriced rows are reported not hidden
- **WHEN** some of today's rows have no cost estimate
- **THEN** they are excluded from the sum and their count is logged

### Requirement: A fresh generation is refused at the cap
Before a fresh generation starts, when enforcement is active and the day's spend is at or above the cap, the system MUST NOT start the generation and MUST NOT make any LLM call for it. The generate stream MUST end with a terminal error event whose code is `generation_capacity_reached` and which carries the number of seconds until the next UTC day starts. When run tracking is on, the run MUST be finished as failed with that failure code. Existing event names and existing error codes MUST be unchanged.

#### Scenario: At the cap the stream ends with the named error
- **WHEN** enforcement is active and spend today is at or above the cap
- **THEN** a fresh generate request ends with the terminal error `generation_capacity_reached` and no LLM call is made

#### Scenario: Run is finished as failed
- **WHEN** run tracking is on and the cap refuses a request
- **THEN** the run reaches a terminal failed status with failure code `generation_capacity_reached`

### Requirement: Free paths are never blocked by the cap
A request served from the planner cache, and a request that resolves to an existing run through its idempotency key, MUST NOT be refused by the cap, because neither spends LLM tokens.

#### Scenario: Cache hit passes at the cap
- **WHEN** spend is at or above the cap and the request is served from the planner cache
- **THEN** the request completes normally

#### Scenario: Idempotent replay passes at the cap
- **WHEN** spend is at or above the cap and a request repeats an existing run's idempotency key
- **THEN** the existing run's outcome is returned and the request is not refused

### Requirement: A failing spend lookup fails open
When the spend lookup fails, the generation MUST proceed, a warning MUST be logged, and the failure MUST NOT surface as an error to the client. Production rate limits remain the bound on spend during such an outage.

#### Scenario: Database error does not block generation
- **WHEN** the spend lookup raises while enforcement is active
- **THEN** the generation proceeds and a warning is logged

### Requirement: The cap is a soft admission bound
The documentation MUST state that concurrent requests admitted before the spend row is written can overshoot the cap by at most the generations in flight, and that the cap is not a hard ceiling.

#### Scenario: Overshoot is documented
- **WHEN** an operator reads the spend cap documentation
- **THEN** it states the overshoot bound and that the cap is not a hard ceiling

### Requirement: The cap value is an explicit operator input in this change
The cap value MUST be set only by the operator through settings. This change MUST NOT compute, recommend, or default a cap amount. Deriving a recommended cap from measured cost per trip is owned by the later baseline change.

#### Scenario: No cap is computed here
- **WHEN** this change is implemented
- **THEN** no code path produces a cap amount and the cap is active only when the operator sets it
