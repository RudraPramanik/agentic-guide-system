## Purpose

P6.4 planner result cache — swappable `CacheBackend` (InMemory / Redis), MVP cache key, and cache-hit replay that still persists a new Trip via `save_from_state`.

## Requirements

### Requirement: CacheBackend Protocol with in-memory and Redis implementations
The system MUST provide a `CacheBackend` Protocol in `src/core/cache/` with:
- `async def get(self, key: str) -> str | None`
- `async def set(self, key: str, value: str, ttl_seconds: int) -> None`

The system MUST implement `InMemoryCacheBackend` and `RedisCacheBackend`. `get_cache_backend()` MUST return Redis when `get_settings().REDIS_URL` is non-empty, otherwise InMemory. Redis clients MUST use explicit connect and socket/read timeouts. Errors on `get` MUST be logged and treated as a miss (`None`). Errors on `set` MUST be logged and treated as a no-op. Backends MUST NOT raise to callers in a way that surfaces as HTTP 500 for planner generate.

Routers and domain modules under `src/planner/` and `src/trips/` MUST NOT import the `redis` package; only `src/core/` backend modules may.

#### Scenario: Empty REDIS_URL selects in-memory cache
- **WHEN** `REDIS_URL` is empty
- **THEN** `get_cache_backend()` returns an in-memory backend

#### Scenario: REDIS_URL selects Redis cache
- **WHEN** `REDIS_URL` is a non-empty URL
- **THEN** `get_cache_backend()` returns a Redis-backed `CacheBackend`

#### Scenario: Cache get error is a miss
- **WHEN** the cache backend raises during `get`
- **THEN** the caller receives `None` (miss) and a warning is logged

#### Scenario: Cache set error is ignored
- **WHEN** the cache backend raises during `set`
- **THEN** the operation is swallowed after logging and generation is unaffected

### Requirement: Planner MVP cache key and TravelState subset
Planner cache helpers MUST compute the locked MVP key:

`sha256(f"{destination_id}:{sha256(normalized_raw_input)}:{days_or_0}:{round(base_lat,3)}:{round(base_lng,3)}")`

where `normalized_raw_input` is `PlanRequest.raw_input` with strip + collapsed internal whitespace, and `days_or_0` is `PlanRequest.days` if set else `0`. TTL MUST come from `PLANNER_CACHE_TTL_SECONDS`.

When `REASONING_LAYER_ENABLED` is false, the hashed material MUST be that formula, plus the location suffix this helper already appends when the suffix is non-empty. No reasoning suffix is added. When `REASONING_LAYER_ENABLED` is true, the hashed material MUST add `:reasoning-v1` after that same base, so a reasoned trip does not share a cache entry with a flag-off trip. Shadow sampling MUST NOT add this suffix, because the saved and cached itinerary is the control itinerary.

Cached values MUST be a JSON-serializable subset of final `TravelState` sufficient for SSE display and `TripService.save_from_state`, including at least `schedule` (with `leg_polyline`/`day_polyline`), `itinerary`, preference fields (`interests`, `budget`, `include_offbeat`, `include_trekking`, `days`), `destination_id`, and completion flags (`plan_complete`, `abort_triggered`). Preference-semantic keys (`interests`/`budget` after parse) MUST NOT be used as the primary key in P6. The cache subset MUST NOT be required to store reasoning trace entries.

#### Scenario: Key includes rounded base coords and normalized raw_input
- **WHEN** two PlanRequests differ only by whitespace in `raw_input` or base coords within the same 0.001° rounding bucket, and `REASONING_LAYER_ENABLED` is false
- **THEN** they resolve to the same cache key

#### Scenario: Different days produce different keys
- **WHEN** two otherwise identical requests differ in `days` (including None vs a set value), and `REASONING_LAYER_ENABLED` is false
- **THEN** they resolve to different cache keys

#### Scenario: Flag off matches the key without a reasoning suffix
- **WHEN** `REASONING_LAYER_ENABLED` is false and no location suffix is present
- **THEN** the cache key equals the hash of the locked MVP formula with no `:reasoning-v1` segment

#### Scenario: Flag on does not reuse the flag-off entry
- **WHEN** the same destination, text, days, and base are cached once with `REASONING_LAYER_ENABLED` false and once with it true
- **THEN** the two cache keys differ

### Requirement: Cache hit skips tool loop but still persists a new trip
`maybe_get_cached_state` MUST return the deserialized state subset on hit, or `None` on miss/backend error. `_replay_cached(cached_state, on_event)` MUST emit SSE progress toward a terminal `itinerary_done` **without** emitting `tool_started` / `tool_done`, and MUST return a final-state dict shaped for `save_from_state`.

On a successful **fresh** generation (`plan_complete` and not `abort_triggered` with usable schedule), the system MUST best-effort `CacheBackend.set` the cacheable subset with the MVP key and TTL. Cache-hit requests MUST still run the router's existing `save_from_state` path and MUST produce a **new** `trip_id` (not reuse a prior trip id from the cache blob).

#### Scenario: Second identical generate uses cache and still saves
- **WHEN** two generate requests share the same MVP cache key within TTL after a successful fresh generation was cached
- **THEN** the second stream skips `tool_started`/`tool_done`, yields `itinerary_done` with a `trip_id`, and that `trip_id` differs from the first response's `trip_id`

#### Scenario: Redis unavailable still generates fresh
- **WHEN** Redis is configured but get/set raise
- **THEN** generate proceeds as a cache miss / without failing the request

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
