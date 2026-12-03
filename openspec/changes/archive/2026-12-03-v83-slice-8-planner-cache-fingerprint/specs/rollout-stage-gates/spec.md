## ADDED Requirements

### Requirement: Flag dependencies stop pending the cache fingerprint after it ships
Reviewed rollout dependency data MUST name the planner-cache fingerprint as an existing dependency once the cache key isolates the itinerary-affecting flags. It MUST NOT keep that dependency marked pending after the fingerprint is committed. Other holds (unmeasured cells, failed drills, ADR-013, media enrich policy) MUST remain independent of this clearance.

#### Scenario: Pending marker is removed
- **WHEN** the fingerprint change is applied and dependency data is updated
- **THEN** no required drill or cell for the four previously held V2 flags is listed as `planner_cache_fingerprint:pending`

#### Scenario: Other holds still apply
- **WHEN** the fingerprint pending marker is cleared and a required measured cell is still unmeasured
- **THEN** the gate check still reports hold for that unmeasured cell
