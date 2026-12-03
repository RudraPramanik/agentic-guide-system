## ADDED Requirements

### Requirement: Spend from fallback models is priced per model or left unpriced
Cost estimates for a generation SHALL use the prices of the model that answered. A fallback model with no configured prices SHALL produce no cost estimate for that generation, and the spend cap SHALL exclude that generation from its sum and count it as unpriced. Unpriced spend SHALL NOT be treated as zero in logs or reports, and SHALL NOT be priced with the primary model's rates.

#### Scenario: Fallback without prices is excluded from the cap sum
- **WHEN** a generation is answered by a fallback model with no configured prices
- **THEN** its evaluation row has no cost estimate and the spend cap logs it in the unpriced count for that UTC day

#### Scenario: Fallback with prices counts toward the cap
- **WHEN** a generation is answered by a fallback model with its own configured prices
- **THEN** its cost estimate is computed from those prices and included in the spend sum
