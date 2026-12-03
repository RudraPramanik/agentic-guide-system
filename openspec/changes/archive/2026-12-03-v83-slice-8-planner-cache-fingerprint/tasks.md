## 1. Preflight

- [x] 1.1 Re-read `docs/context.md`, `AGENT.md`, `src/planner/cache.py`, router get/set call sites, `tests/planner/test_planner_cache.py`, parked D4 under `openspec/changes/v83-slice-8-evidence-drills-cost-controls/deferred/`, and `evals/rollout/flag_dependencies.json`. Confirm this change does not add a fallback model or change flag defaults.
- [x] 1.2 Snapshot the current all-off cache key for a fixed PlanRequest fixture so the empty-fingerprint equality test has a concrete expected digest.

## 2. Fingerprint core

- [x] 2.1 Declare the affecting flag tuple and exemption map (with reasons) next to the cache helpers. Implement fingerprint builder: empty when all affecting flags are false; stable sorted encoding when any are true.
- [x] 2.2 Extend `build_planner_cache_key` / `maybe_get_cached_state` / `maybe_set_cached_state` with an optional fingerprint suffix (same pattern as location/reasoning). Do not fold location or reasoning into it.
- [x] 2.3 Wire the router generate path to pass the fingerprint from `get_settings()` alongside existing suffixes.

## 3. Tests

- [x] 3.1 Unit tests: all-off key byte-identical to pre-change snapshot; each affecting flag on alone differs from all-off and from other single-flag keys; combined sets differ; location/reasoning suffixes unchanged when fingerprint empty.
- [x] 3.2 Integration-style test: cache set with travel-engine on is a miss for the same request with travel-engine off (shared backend).
- [x] 3.3 Guard test: every Settings bool ending in `_ENABLED` or `_ENFORCE` is in affecting, covered-by-suffix, or exemption; fails if a new field is unclassified.

## 4. Operator / docs close-out

- [x] 4.1 Update `docs/v8.2/drill_log.md` and `docs/v8.2/rollout_checklist.md`: shared-cache flag-mismatch gap closed; do not advance any flag; keep ADR-013 and MEDIA_ENRICH holds; note other gates (cells, drills) still apply.
- [x] 4.2 Update `evals/rollout/flag_dependencies.json`: `planner_cache_fingerprint` status `exists`; remove `:pending` from required drills that named it.
- [x] 4.3 Optionally re-run the flag on→off resilience drill (or cite existing artifact + new unit proof) and record that shared-cache cross-serve is covered by the key test.

## 5. Close-out

- [x] 5.1 Run `python -m pytest tests/planner/test_planner_cache.py tests/architecture -q` and any new guard tests. Paste results.
- [x] 5.2 Update `docs/context.md` (Last updated, Next step → fallback model, Progress / Implemented notes for the fingerprint).
- [x] 5.3 `openspec validate v83-slice-8-planner-cache-fingerprint --type change --strict`. Do not archive here. Do not start the fallback-model propose in this change.
