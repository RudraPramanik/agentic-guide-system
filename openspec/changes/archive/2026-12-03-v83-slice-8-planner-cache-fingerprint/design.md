## Context

See `proposal.md` for why. Today `build_planner_cache_key` hashes destination, normalized raw input, days, rounded base coords, optional `location_suffix`, and optional `reasoning_suffix`. It does not see `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, or `CANONICAL_TRIP_V2_ENABLED`. Router get/set already pass location and reasoning suffixes. Parked D4 text lives under the evidence change’s `deferred/` folder. Resilience tests already prove on→off with an **isolated** cache; that does not close the shared-cache gap.

## Goals / Non-Goals

**Goals:**
- Third optional suffix: fingerprint of the four itinerary-affecting V2 flags.
- Empty fingerprint when all four are false → legacy keys unchanged.
- Guardrail so new `*_ENABLED` / `*_ENFORCE` settings cannot skip classification.
- Docs + `flag_dependencies.json` stop citing the gap as pending.

**Non-Goals:**
- Flushing Redis on flag change; shortening TTL; adding a fallback model; changing flag defaults; folding location/reasoning into the fingerprint; changing idempotency keys in `planner/runs/identity.py` unless a test proves they must match cache semantics (prefer leave identity keys alone — they are not the shared itinerary cache).

## Decisions

### 1. Third suffix, not a rewrite of the MVP material

Append a fingerprint segment after location/reasoning when non-empty, same pattern as those suffixes. Empty string when all fingerprint flags are false.

Alternative: rebuild the whole key schema with a version bump (`wandr:planner:v2:`). Rejected — forces a cold cache for all-off traffic that is already correct.

### 2. Affecting set = the four held flags only

`TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`. Stable, sorted names in the fingerprint string so key order does not depend on dict iteration.

`LOCATION_V2_ENABLED` and `REASONING_LAYER_ENABLED` stay on existing suffixes (already isolate those paths).

### 3. Explicit exemption list for other booleans

Initial exemptions (reason in code comment + guard fixture):
- `LOCATION_V2_ENABLED` — dedicated `location_suffix`
- `REASONING_LAYER_ENABLED` — dedicated `reasoning_suffix`
- `LODGING_V1_ENABLED` / `MEDIA_ENRICH_ENABLED` — post-save / sibling reads, not generate itinerary shape in the cached subset
- `RUN_TRACKING_ENABLED` — run rows only
- `EVALUATION_JUDGE_ENABLED` — offline judge
- `DAILY_SPEND_CAP_ENABLED` — spend gate, not itinerary
- `SEARCH_SPARSE_ENABLED` — retrieval infrastructure; default true today, so putting it in the fingerprint would rewrite every live key without a staged rollout story

Any new matching Settings field must join affecting or exemptions or the guard fails.

### 4. Wire through router get/set only for planner generate cache

Compute fingerprint from `get_settings()` at the same place location/reasoning suffixes are chosen; pass into `maybe_get_cached_state` / `maybe_set_cached_state` / `build_planner_cache_key`. Do not invent a second cache.

Alternative: read flags inside `build_planner_cache_key` via `get_settings()`. Acceptable if tests inject settings; prefer an explicit argument for purity and easier unit tests (mirror location/reasoning).

### 5. Docs and dependency data as close-out, not a separate change

Update drill log + rollout checklist wording; set `planner_cache_fingerprint` to `exists` and remove `:pending` from required drills. Do not advance any flag.

## Risks / Trade-offs

- [Flag-on entries written before deploy remain under old keys] → After deploy, flag-on traffic uses new keys (miss → regenerate). Flag-off keeps hitting legacy keys. Acceptable; TTL ages out orphans.
- [Process env flags differ across workers] → Same as today; fingerprint makes mismatch visible as separate keys rather than silent cross-serve.
- [Exempting `SEARCH_SPARSE_ENABLED`] → Sparse toggle can change candidates; documented exemption. Revisit if product stages sparse as a rollout flag.
- [Identity / idempotency keys omit fingerprint] → Generate cache is the gap named by drills; leave identity unless a failing test forces alignment.

## Migration Plan

Deploy code with empty fingerprint for all-off (no key churn). Flag-on environments automatically miss old shared entries. Rollback: revert the suffix; all-off keys still match. No DB migration.

## Open Questions

None that block specs or tasks. Exact fingerprint string encoding (`flags:A,B` vs sorted joined names) is an apply-time detail as long as empty-when-all-off and set-distinctness hold.
