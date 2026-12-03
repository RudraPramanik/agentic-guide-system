## Why

`build_planner_cache_key` omits `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, and `CANONICAL_TRIP_V2_ENABLED`. A flag-on itinerary can be served after the flag is turned off for up to `PLANNER_CACHE_TTL_SECONDS`. Rollout holds those four flags for that reason. The parked D4 text and drill log already name the gap; baseline aggregator left `planner_cache_fingerprint:pending` in the gate dependencies. Closing the key gap is the next Slice 8 change before a fallback model.

## What Changes

- Add an itinerary-affecting **flag fingerprint** suffix to the planner cache key (and get/set call sites). Empty when every flag in the declared affecting set is false, so all-off material stays **byte-identical** to today's keys and existing entries remain valid.
- Keep the existing `location_suffix` and `reasoning_suffix` behavior unchanged (do not fold them into the new fingerprint).
- Add a guardrail test that every Settings boolean matching `*_ENABLED` / `*_ENFORCE` is either in the affecting set or on an explicit exemption list with a stated reason.
- Update operator docs / drill-log wording and clear the `planner_cache_fingerprint:pending` hold in rollout dependency data once the key is fixed.
- **Non-goals:** no fallback LLM; no TTL change; no cache flush-on-flag-change; no flag default flips; no frontend changes; no raise of the generate ceiling.

## Capabilities

### New Capabilities

_(none)_

### Modified Capabilities

- `planner-cache-backend`: require the cache key to isolate itinerary-affecting flag state; all-off keys stay legacy-identical; guard against undeclared enable/enforce settings.
- `resilience-drill-log`: after the fix, the close-out log MUST record that the shared-cache flag gap is closed (and what still holds for gradual rollout).
- `rollout-stage-gates`: stage evidence MAY treat the planner-cache fingerprint as a required drill/cell that is no longer pending once this change lands.

## Impact

- Code: `src/planner/cache.py`, call sites in `src/planner/router.py` (and any other get/set that builds the same key), tests under `tests/planner/`, architecture/guard tests for Settings classification.
- Data/docs: `docs/v8.2/drill_log.md`, `docs/v8.2/rollout_checklist.md`, `docs/context.md`, `evals/rollout/flag_dependencies.json` (drop `:pending` on `planner_cache_fingerprint`).
- Runtime: Redis/in-memory cache entries written under all-off keys remain usable; flag-on traffic uses new keys. No API contract change for clients.
- AGENT.md: still Router → Service → Repository; settings only via `get_settings()`; no new packages expected.
