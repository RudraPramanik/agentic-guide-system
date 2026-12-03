## Purpose

Derives a per-generation LLM cost from recorded token usage and operator-supplied prices, treating unknown prices as unknown rather than free, so cost baselines and spend controls rest on real inputs.

## ADDED Requirements

### Requirement: Token prices are operator-supplied and optional
Input-token and output-token prices MUST be read from settings. Each MUST default to unset. The source MUST NOT contain a default price, a provider price table, or an assumed currency. The unit of cost MUST be whatever unit the operator used for the configured prices, and the documentation MUST say so. A price set to zero MUST be accepted as a deliberate free-tier value and MUST be distinguishable from unset.

#### Scenario: Unset prices mean unknown cost
- **WHEN** either token price is unset
- **THEN** cost is unknown for every generation

#### Scenario: Deliberate zero price is honored
- **WHEN** both prices are explicitly configured as zero
- **THEN** cost is computed as zero and marked as priced

### Requirement: Cost per generation is derived from recorded usage
When both prices are set, the cost estimate of a generation MUST equal prompt tokens multiplied by the input price plus completion tokens multiplied by the output price, with prices expressed per million tokens. When the recorded usage lacks a prompt or completion count, the cost estimate MUST be unknown. An unknown cost MUST be stored as absent and MUST NOT be stored or aggregated as zero.

#### Scenario: Cost matches hand computation
- **WHEN** a generation used a known prompt and completion token count and both prices are set
- **THEN** its stored cost equals the hand-computed value

#### Scenario: Missing completion count yields unknown
- **WHEN** the recorded usage has no completion token count
- **THEN** the cost estimate is absent

### Requirement: Cost is stored with its price basis
Each stored cost estimate MUST carry the input and output prices used to compute it. A later change to the configured prices MUST NOT alter the stored cost or basis of earlier generations.

#### Scenario: Price change does not rewrite history
- **WHEN** prices are changed after a generation was recorded
- **THEN** that generation's stored cost and basis are unchanged

### Requirement: Mixed priced and unpriced history is reported honestly
Any aggregate over stored costs MUST report how many generations were priced and how many were not, and MUST NOT average over unpriced generations as if they cost zero.

#### Scenario: Aggregate excludes unpriced rows and says so
- **WHEN** an aggregate covers rows of which some have no cost
- **THEN** the aggregate uses only priced rows and reports both counts
