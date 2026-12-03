## ADDED Requirements

### Requirement: A documented command derives a recommended daily spend cap
The repository MUST provide a documented derivation that computes a recommended daily spend cap as measured cost per trip multiplied by the expected daily trip volume multiplied by a headroom factor, with all three inputs supplied explicitly. The derivation MUST refuse to produce a value when cost per trip is unmeasured, unpriced, or zero, and MUST print its inputs and their sources with the result. The derivation MUST NOT write settings, MUST NOT enable the spend cap, and MUST NOT place a currency amount in source as a default.

#### Scenario: Unmeasured cost refuses a recommendation
- **WHEN** cost per trip is still unmeasured
- **THEN** the derivation prints a refusal naming that input and produces no recommended cap

#### Scenario: Unpriced cost refuses a recommendation
- **WHEN** token prices are unset so cost per trip is null
- **THEN** the derivation refuses and prints that prices are missing

#### Scenario: Explicit inputs produce a printed recommendation
- **WHEN** measured cost, expected volume, and headroom are all supplied
- **THEN** the derivation prints the product and cites each input source without changing settings
