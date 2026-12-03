## Purpose

Defines staged production enablement of v8.3 feature flags, with each stage advancing only on measured §11 gate evidence and never on assumed readiness.

## ADDED Requirements

### Requirement: Rollout stages are ordered and evidence-gated
Flag enablement for location, travel-engine, validator enforce, readiness, canonical trip, lodging, and media MUST follow the stage order `internal → shadow → limited beta → gradual`. A stage MUST NOT advance unless a signed checklist records that every §11.3 hard gate passed on the expanded non-quarantined golden suite and every §11.4 band that has a measured baseline also passed. A failed gate MUST leave the flag at the previous stage (or off). `REASONING_LAYER_ENABLED` MUST remain false unless a separate ADR updates ADR-013 after §11.9 is met.

#### Scenario: Failed hard gate blocks advancement
- **WHEN** a limited-beta candidate run publishes a trip with a critical deterministic finding
- **THEN** the checklist records fail, the flag is not advanced to gradual, and the prior stage (or off) remains in effect

#### Scenario: Reasoning flag stays off without §11.9
- **WHEN** other V2 flags reach limited beta and ADR-013 still says stay off
- **THEN** `REASONING_LAYER_ENABLED` remains false in settings and in the rollout checklist

### Requirement: Undersized golden suite cannot greenlight a stage
A rollout stage checklist MUST record the current non-quarantined golden case count and distinct destination count. When case count is below 24 or destination count is below 3, the checklist MUST mark the suite undersized and MUST NOT treat the stage as passed for production enablement.

#### Scenario: Seventeen cases cannot pass limited beta
- **WHEN** the suite has fewer than 24 non-quarantined cases or fewer than 3 destinations
- **THEN** the stage checklist is marked undersized and production flag-on for that stage is refused

### Requirement: Slice 4 exit claim requires measured improvement
The Slice 4 exit gate MAY be claimed only when a named comparison report shows non-regression on all §11.3 gates and improvement on at least two of {duplicate rate, schedule feasibility, coherence} against the measured baseline. If any of those metrics remains unmeasured, or improvement is absent, the exit gate MUST stay unclaimed and the checklist MUST say so explicitly.

#### Scenario: Unmeasured coherence leaves exit unclaimed
- **WHEN** duplicate rate and feasibility improve but coherence is still marked unmeasured
- **THEN** the Slice 4 exit gate is recorded as not claimed
