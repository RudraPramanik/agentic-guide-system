## ADDED Requirements

### Requirement: Slice 8 entry meets §11.2 S2 case minima
Before any Slice 8 rollout stage may be marked passed for production enablement, the golden dataset MUST contain at least 24 non-quarantined cases and at least 3 distinct destinations. Cases MUST use schema version `2` and a `case_type` from the existing closed set. Agents MAY draft case files; a human MUST approve each new case before it counts toward the minimum. Quarantined cases MUST NOT count toward the 24.

#### Scenario: Below 24 non-quarantined cases fails the entry check
- **WHEN** a suite inventory runs and non-quarantined cases number 19
- **THEN** the inventory reports the S2 minimum unmet and does not count the suite as Slice 8 entry complete

#### Scenario: Human approval required for new cases
- **WHEN** an agent proposes a new Manali case file
- **THEN** it does not count toward the minimum until a human has approved the case and its assertions

### Requirement: Composition coverage is tracked against §11.2
The golden inventory MUST report counts per `case_type` against the blueprint composition minima (landmark vs city, ambiguous names, map pin + radius, neighborhood/address, sparse data, multi-day, duplicate-prone, routing failure, LLM unavailable, over-travel-budget, unknown opening hours, guide suggestion). A type below its minimum MUST be listed as a gap. Filling a gap with a quarantined case MUST NOT close the gap for gate purposes.

#### Scenario: Missing sparse_data is a listed gap
- **WHEN** the inventory finds zero non-quarantined `sparse_data` cases
- **THEN** the report lists `sparse_data` as below minimum
