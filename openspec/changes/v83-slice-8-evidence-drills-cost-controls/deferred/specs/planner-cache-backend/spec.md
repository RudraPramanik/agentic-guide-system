## ADDED Requirements

### Requirement: Cache entries are isolated by itinerary-affecting flag state
The planner cache key MUST include a fingerprint of the itinerary-affecting flags that are enabled for the request: the V2 location, travel-engine V2, validator enforce, readiness V2, and canonical trip flags. When none of those flags is enabled, the hashed material MUST be identical to the material used before this requirement, so existing cache entries stay valid. When one or more is enabled, the material MUST differ from the all-off material and MUST differ between different enabled sets. A result produced with a flag on MUST NOT be served to a request made with that flag off, and the reverse MUST also hold. The reasoning suffix behavior MUST NOT change.

The set of itinerary-affecting flags MUST be declared explicitly. A guard MUST fail when a boolean enable or enforce setting exists that is neither declared affecting nor declared non-affecting with a stated reason.

#### Scenario: All flags off keeps the legacy key
- **WHEN** every itinerary-affecting flag is false
- **THEN** the cache key equals the key computed before this requirement for the same request

#### Scenario: Flag-on result is not served after the flag is turned off
- **WHEN** a request was served and cached with a travel-engine V2 flag on and the same request is then made with that flag off
- **THEN** the second request misses the cache and runs the flag-off path

#### Scenario: Different flag sets do not share an entry
- **WHEN** two requests differ only in which itinerary-affecting flags are enabled
- **THEN** their cache keys differ

#### Scenario: Undeclared flag fails the guard
- **WHEN** a new boolean enable setting is added without being declared affecting or exempt
- **THEN** the guard test fails
