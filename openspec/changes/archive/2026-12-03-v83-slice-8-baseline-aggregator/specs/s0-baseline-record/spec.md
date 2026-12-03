## ADDED Requirements

### Requirement: A measured cell records its partition and agreement evidence
Each baseline cell promoted from unmeasured to measured MUST record the partition it was measured in (routing mode, flags in effect, model, host class), the number of observations, both agreeing run artifact paths, the tolerance used, and the measurement date. A value that is not applicable in its partition MUST be recorded as not applicable and MUST NOT be recorded as zero. Rows with no run context MUST NOT contribute to any measured cell.

#### Scenario: Promoted cell lists partition and evidence
- **WHEN** a cell is promoted to measured
- **THEN** the doc records partition, observation count, both run paths, tolerance, and date for that cell

#### Scenario: Not applicable is not written as zero
- **WHEN** a metric is not applicable in the measured partition
- **THEN** the doc records not applicable for that cell and no numeric value

#### Scenario: Legacy rows never feed a cell
- **WHEN** a window includes rows written before run context existed
- **THEN** those rows are excluded and the doc notes how many were excluded

### Requirement: Latency cells depend on real recorded duration
The p50 and p95 latency cells MUST be promoted only from evaluation rows whose duration was measured by the generation timing capture. A cell sourced from rows where duration is zero or unrecorded MUST stay unmeasured.

#### Scenario: Zero-duration rows cannot promote latency
- **WHEN** every row in a window has no measured duration
- **THEN** p50 and p95 stay unmeasured

### Requirement: Measured cells are the source of truth for the metrics doc
`evals/baselines/measured_cells.json` MUST be the machine-readable source of truth for promoted cells. `docs/v8.2/baseline_metrics.md` MUST contain a generated block between explicit markers that matches that file. A test MUST fail when the doc block drifts from the JSON. A promotion command MUST refuse to invent a cell without two agreeing runs and a derived tolerance.

#### Scenario: Doc block matches the JSON
- **WHEN** the measured-cells file lists a promoted p50 value
- **THEN** the marked block in the metrics doc shows the same value and evidence

#### Scenario: Drift fails the test
- **WHEN** the marked block is edited by hand out of sync with the JSON
- **THEN** the drift test fails
