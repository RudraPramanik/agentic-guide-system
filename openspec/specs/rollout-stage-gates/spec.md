# rollout-stage-gates Specification

## Purpose

Defines staged production enablement of v8.3 feature flags, with each stage advancing only on measured §11 gate evidence and never on assumed readiness.

## Requirements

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

### Requirement: Stage advancement is decided by a gate check over recorded evidence
The repository MUST provide a gate check that, for a named flag and target stage, reads the eval reports, the drill evidence artifacts, the baseline cells, and the suite size, and reports advance or hold with the reasons. The check MUST report hold when any of these is true: a §11.3 hard gate failed, the suite is undersized, a baseline cell the stage depends on is unmeasured, a drill required for that flag and stage is missing or failed, or the flag is the reasoning flag. The check MUST NOT modify settings or flags. Which drills each flag depends on MUST be declared in reviewed data, not inferred.

#### Scenario: Missing drill holds the stage
- **WHEN** a flag's required outage drill has no passing artifact for the target stage
- **THEN** the check reports hold and names the missing drill

#### Scenario: Unmeasured dependent cell holds the stage
- **WHEN** a stage depends on p50 latency and that cell is unmeasured
- **THEN** the check reports hold and marks that item blocked, not passed

#### Scenario: Reasoning flag always holds
- **WHEN** the check is run for the reasoning flag at any stage
- **THEN** it reports hold while ADR-013 says stay off

#### Scenario: The check changes nothing
- **WHEN** the check reports advance
- **THEN** no setting or flag value in the repository or environment has changed

### Requirement: The Slice 4 comparison uses the same suite with the flag off and on
The Slice 4 exit comparison MUST run the same non-quarantined suite with the travel-engine V2 flag off and on in the same partition, and MUST report each §11.3 gate and the duplicate rate, schedule feasibility, and coherence for both. A metric MUST count as improved only when it moves in the better direction by more than its derived tolerance. A metric with no derived tolerance MUST NOT count as improved. The exit gate MUST be recorded as claimed only when all §11.3 gates hold and at least two of the three metrics improved.

#### Scenario: Improvement inside tolerance does not count
- **WHEN** coherence changes by less than its derived tolerance
- **THEN** coherence is not counted as improved

#### Scenario: Two improved metrics and clean gates claim the exit
- **WHEN** all §11.3 gates hold and two of the three metrics improved beyond tolerance
- **THEN** the exit gate is recorded as claimed with the report path

#### Scenario: One improved metric leaves the exit unclaimed
- **WHEN** only one of the three metrics improved beyond tolerance
- **THEN** the exit gate is recorded as not claimed with the numbers

### Requirement: Flag dependencies stop pending the cache fingerprint after it ships
Reviewed rollout dependency data MUST name the planner-cache fingerprint as an existing dependency once the cache key isolates the itinerary-affecting flags. It MUST NOT keep that dependency marked pending after the fingerprint is committed. Other holds (unmeasured cells, failed drills, ADR-013, media enrich policy) MUST remain independent of this clearance.

#### Scenario: Pending marker is removed
- **WHEN** the fingerprint change is applied and dependency data is updated
- **THEN** no required drill or cell for the four previously held V2 flags is listed as `planner_cache_fingerprint:pending`

#### Scenario: Other holds still apply
- **WHEN** the fingerprint pending marker is cleared and a required measured cell is still unmeasured
- **THEN** the gate check still reports hold for that unmeasured cell
