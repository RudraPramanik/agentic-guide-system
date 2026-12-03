## ADDED Requirements

### Requirement: Panels read the persisted run context and declare applicability
Each Slice 8.1 panel that depends on flag state, routing mode, location strategy, provider, fallback reason, or cost MUST read the persisted run context of evaluation rows. Each panel MUST declare its source field and its applicability condition. A panel computed over a partition where its source is not applicable MUST show not applicable and not zero. Latency panels MUST use only rows with a measured duration.

#### Scenario: Latency panel ignores unmeasured rows
- **WHEN** some evaluation rows have no run context and therefore no trusted duration
- **THEN** the p50 and p95 panels exclude them and show how many were excluded

#### Scenario: Routing fallback panel is not applicable under haversine
- **WHEN** the selected partition ran with the routing mode that never calls OSRM
- **THEN** the routing fallback panel shows not applicable

### Requirement: A populated panel is proven against a real generation
For every panel not marked unavailable, the dashboard definition MUST be checked against at least one real generation's persisted data, and a panel that returns an empty series from real data MUST fail that check. Panels whose source remains absent, including duplicate-persist attempts until a real counter exists, MUST stay marked unavailable.

#### Scenario: Empty series from real data fails the check
- **WHEN** a non-unavailable panel returns no data for a real generation that should populate it
- **THEN** the dashboard check fails

#### Scenario: Missing counter stays unavailable
- **WHEN** duplicate-persist attempts have no recorded source
- **THEN** that panel remains unavailable and shows no series
