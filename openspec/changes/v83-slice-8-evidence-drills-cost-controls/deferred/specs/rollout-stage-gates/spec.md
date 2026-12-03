## ADDED Requirements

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
