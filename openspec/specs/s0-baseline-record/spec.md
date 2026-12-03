## Purpose

Freezes a repeatable Darjeeling golden-suite baseline from the existing fixtures-only runner, and labels every Slice 0 metric the runner cannot emit as unmeasured.

## Requirements

### Requirement: Fixtures-only runs are the Slice 0 baseline
The Slice 0 Darjeeling baseline MUST be produced by two invocations of the existing eval runner in fixtures-only mode. The two reports MUST agree on pass rate, and on each case id, passed flag, reasons, and mode. Timestamps and run filenames MUST be ignored in that comparison. The runner source MUST stay unchanged.

#### Scenario: Two fixtures-only runs agree
- **WHEN** the existing eval runner is invoked twice for Darjeeling in fixtures-only mode and the stable fields match
- **THEN** the designated Darjeeling baseline file is replaced with that report, and the report mode is fixture rather than a live generate

#### Scenario: Two fixtures-only runs disagree
- **WHEN** the two fixtures-only reports differ on pass rate or on any case id, passed flag, reasons, or mode
- **THEN** the designated baseline file is left unchanged and the metrics doc records the disagreeing case ids

#### Scenario: Live generate is not the baseline
- **WHEN** the Slice 0 baseline is frozen
- **THEN** it is not a copy of the retired live report at git sha `3b58df2`, and no live planner generate is required

### Requirement: Unmeasured metrics stay unlabeled as numbers
`docs/v8.2/baseline_metrics.md` MUST list the measured fixtures-only pass rate and MUST mark each of the following as unmeasured until a named measurement exists: invalid-trip rate, duplicate rate, coherence, schedule feasibility, p50 latency, p95 latency, LLM calls per trip, tokens per trip, cost per trip, OSRM or geo fallback rate, and persistence failures. The doc MUST also record the retired live report's git sha, timestamp, and pass rate. It MUST NOT invent a value for an unmeasured metric. When a Slice 8 measurement run produces a reproducible value for one of those metrics, the doc MUST replace that row's unmeasured label with the measured value, the command used, the run artifact path, and the measurement date. A single unreproducible live sample MUST NOT be promoted to the baseline cell.

#### Scenario: Metrics doc after a matching pair
- **WHEN** the two fixtures-only runs agree and the baseline file is replaced
- **THEN** the metrics doc shows the measured pass rate, the retired live report identity, and every metric still lacking a named measurement as unmeasured with no numeric substitute

#### Scenario: A missing fixture field is not treated as zero
- **WHEN** a golden fixture has no latency, token, cost, or schedule field
- **THEN** the metrics doc marks the related metric unmeasured and does not write zero

#### Scenario: Measured cost replaces unmeasured after reproducible runs
- **WHEN** two named generate or replay measurement runs agree on cost per trip within the documented tolerance
- **THEN** the metrics doc records that cost with the commands and run paths, and removes the unmeasured label for that cell only

### Requirement: Slice 8 gates refuse invented baseline cells
Any Slice 8 cost cap, §4 relative latency or token gate, or flag-on checklist item that depends on a baseline cell MUST treat an unmeasured cell as blocking that item. Operators MUST NOT substitute a guessed number to unblock a stage.

#### Scenario: Unmeasured p95 blocks relative latency gate
- **WHEN** p95 latency is still unmeasured and a checklist asks whether p50 is within baseline × 1.10
- **THEN** that checklist item is marked blocked, not passed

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
