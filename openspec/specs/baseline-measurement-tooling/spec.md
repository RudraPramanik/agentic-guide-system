# baseline-measurement-tooling Specification

## Purpose

Provides one reproducible way to compute baseline and release-gate metrics from real evaluation rows and eval reports, and the rules that decide when a measured cell may replace an unmeasured one.

## Requirements

### Requirement: One committed command computes the measured metrics
The repository MUST provide a command that reads evaluation rows and eval reports for a selected window and emits the following metrics: p50 and p95 generation time, LLM calls per trip, tokens per trip, cost per trip, duplicate-stop rate, geographic coherence, schedule feasibility, invalid-trip rate, geo and routing fallback rates, and persistence failures. The command MUST be read-only against the database. Its output MUST be a machine-readable artifact that records the git sha, timestamp, model identifier, window, and partition, and MUST contain no secrets.

#### Scenario: Output records its provenance
- **WHEN** the command runs against a window
- **THEN** the artifact records git sha, timestamp, model, window, and partition and contains no secret values

#### Scenario: The command never writes to the database
- **WHEN** the command runs
- **THEN** no evaluation, trip, or run row is created, updated, or deleted

### Requirement: Measurements are partitioned and never pooled across configurations
Every metric MUST be computed within one partition defined by routing mode, flags in effect, and model. When the selected window spans more than one partition, the command MUST either report each partition separately or refuse, and MUST NOT pool them. Rows with no run context MUST be excluded and the excluded count MUST be reported.

#### Scenario: Mixed routing modes are not pooled
- **WHEN** a window contains rows under two routing modes
- **THEN** the output reports them as separate partitions or the command refuses

#### Scenario: Legacy rows are excluded and counted
- **WHEN** a window contains rows with no run context
- **THEN** those rows are excluded and the output reports how many were excluded

### Requirement: Percentiles require a minimum sample
A percentile MUST be reported only when the partition has at least the documented minimum number of measured observations. Below that, the metric MUST be reported as insufficient samples and its baseline cell MUST stay unmeasured. The minimum MUST be a named, documented value with the reason it was chosen.

#### Scenario: Too few samples leave p95 unmeasured
- **WHEN** a partition has fewer observations than the minimum
- **THEN** p95 is reported as insufficient samples and not as a number

### Requirement: Not applicable is distinct from zero
A fallback rate for a provider MUST be reported as not applicable when that provider was never attempted in the partition, for example the routing fallback rate when the routing mode never calls the routing provider. Not applicable MUST NOT be reported as a measured zero.

#### Scenario: Haversine routing has no OSRM fallback rate
- **WHEN** a partition ran with the routing mode that never calls OSRM
- **THEN** the OSRM fallback rate is reported as not applicable

### Requirement: Two agreeing runs are required to promote a cell
A baseline cell MAY move from unmeasured to measured only when at least two runs in the same partition agree on that metric within a tolerance. The tolerance MUST come from the tolerance file, and the tolerance for a metric MUST be derived from the observed spread across at least three runs of that partition. A metric without a derived tolerance MUST NOT be promoted and MUST NOT gate.

#### Scenario: Agreeing runs promote the cell
- **WHEN** two runs in one partition agree within the recorded tolerance
- **THEN** the cell is eligible for promotion with both run paths cited

#### Scenario: Disagreeing runs leave the cell unmeasured
- **WHEN** two runs disagree beyond the recorded tolerance
- **THEN** the cell stays unmeasured and the disagreement is reported

#### Scenario: No derived tolerance blocks promotion
- **WHEN** a metric has no tolerance derived from at least three runs
- **THEN** it is reported but cannot be promoted or used to gate

### Requirement: The command is deterministic
Given identical input rows and reports, the command MUST produce identical metric values.

#### Scenario: Repeat run over fixed input
- **WHEN** the command runs twice over the same stored rows
- **THEN** every metric value is identical
