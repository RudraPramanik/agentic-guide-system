## ADDED Requirements

### Requirement: Cache entries are isolated by itinerary-affecting flag state
The planner cache key MUST include a fingerprint of the itinerary-affecting flags that are enabled for the request among at least: travel-engine V2, validator enforce, readiness V2, and canonical trip V2. When none of those fingerprint flags is enabled, the hashed material for that fingerprint MUST be empty so the key equals the pre-fingerprint key for the same request, location suffix, and reasoning suffix — existing cache entries stay valid. When one or more fingerprint flags is enabled, the material MUST differ from the all-off material and MUST differ between different enabled sets. A result produced with a fingerprint flag on MUST NOT be served to a request made with that flag off, and the reverse MUST also hold. The existing location suffix and reasoning suffix behavior MUST NOT change: location V2 and the reasoning layer keep their current suffixes and MUST NOT be folded into the new fingerprint.

The set of itinerary-affecting flags in the fingerprint MUST be declared explicitly. Every boolean settings field whose name ends in `_ENABLED` or `_ENFORCE` MUST be either in that affecting set, covered by an existing dedicated suffix (location or reasoning), or listed on an explicit non-affecting exemption list with a stated reason. A guard MUST fail when such a setting is undeclared.

#### Scenario: All fingerprint flags off keeps the legacy key
- **WHEN** every flag in the fingerprint set is false
- **THEN** the cache key equals the key computed before this requirement for the same request, location suffix, and reasoning suffix

#### Scenario: Flag-on result is not served after the flag is turned off
- **WHEN** a request was served and cached with travel-engine V2 on and the same request is then made with that flag off
- **THEN** the second request misses the cache and runs the flag-off path

#### Scenario: Different flag sets do not share an entry
- **WHEN** two requests differ only in which fingerprint flags are enabled
- **THEN** their cache keys differ

#### Scenario: Undeclared flag fails the guard
- **WHEN** a new boolean enable or enforce setting is added without being declared affecting, covered by a dedicated suffix, or exempt
- **THEN** the guard test fails

#### Scenario: Location and reasoning suffixes stay separate
- **WHEN** location V2 or the reasoning layer is enabled and all fingerprint flags are false
- **THEN** the key still uses only the existing location and/or reasoning suffixes and adds no fingerprint segment
