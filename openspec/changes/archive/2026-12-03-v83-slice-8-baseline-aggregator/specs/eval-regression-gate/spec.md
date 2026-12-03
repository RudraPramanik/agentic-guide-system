## ADDED Requirements

### Requirement: The eval report aggregates coherence and feasibility
Each eval run report MUST include per-case and aggregate geographic coherence and schedule feasibility, computed with the existing pure metric definitions. A case with too few stops to score coherence MUST report no value for it. A missing value MUST be null and MUST NOT be written as zero. These metrics MUST be report-only until a tolerance derived from measured variance exists for them, after which they MAY gate under the existing tolerance rules.

#### Scenario: Report carries both metrics
- **WHEN** a run completes over a suite
- **THEN** the report contains coherence and feasibility per case and in aggregate

#### Scenario: Single-stop day has no coherence value
- **WHEN** a case has fewer than two stops in every day
- **THEN** its coherence value is null in the report

#### Scenario: Metrics without a tolerance do not gate
- **WHEN** no derived tolerance exists for coherence
- **THEN** a change in coherence does not change the gate exit code
