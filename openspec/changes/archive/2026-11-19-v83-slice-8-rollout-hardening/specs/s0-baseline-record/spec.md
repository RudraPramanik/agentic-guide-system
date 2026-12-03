## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Slice 8 gates refuse invented baseline cells
Any Slice 8 cost cap, §4 relative latency or token gate, or flag-on checklist item that depends on a baseline cell MUST treat an unmeasured cell as blocking that item. Operators MUST NOT substitute a guessed number to unblock a stage.

#### Scenario: Unmeasured p95 blocks relative latency gate
- **WHEN** p95 latency is still unmeasured and a checklist asks whether p50 is within baseline × 1.10
- **THEN** that checklist item is marked blocked, not passed
