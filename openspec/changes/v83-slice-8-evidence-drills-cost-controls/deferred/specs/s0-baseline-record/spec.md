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
