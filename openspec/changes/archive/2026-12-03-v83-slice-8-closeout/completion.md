## Subslice completion report
Slice / Subslice: v8.3 Slice 8 close-out (`v83-slice-8-closeout`)
Branch / commit: working tree on `6fad596` (artifacts record that sha; this note is uncommitted)
Flag(s) and default: no flag default changed. `REASONING_LAYER_ENABLED` stays false (ADR-013). `MEDIA_ENRICH_ENABLED` stays held beyond internal.

### Inspection
- Existing files/contracts inspected: `docs/context.md`, Slice 8 blueprint rows, `src/core/soft_fallbacks.py`, gateway call sites, `scripts/run_drills.py`, `scripts/run_evals.py`.
- Existing modules reused: resilience harness, eval runner, alembic, `wrap_untrusted`.
- Blueprint-vs-repo mismatches found: none new. Slice 4 exit stays unclaimed. Latency and cost cells stay unmeasured.

### Changes
- Files changed (all within allowed paths? yes/no): yes for this close-out (helper, call sites, tests, drill log, rollout checklist, context). No frontend. No new cancel route.
- New modules: `src/core/llm/hygiene.py`.
- Config/settings added: untrusted-text delimiter, instruction, truncation marker, `UNTRUSTED_TEXT_MAX_CHARS`.
- DB migrations (up/down tested?): no new revision. Disposable `wandr_drill`: `upgrade head`, `downgrade -1`, `upgrade head`, `current` all exit 0. Head `a7d3c9e1b254`.
- API/SSE changes (additive only?): no SSE event-name or GeoJSON contract change in this close-out.

### Validation
- Unit / integration / failure-path tests added: delimiter collision, truncation, control characters, one block; call-site registry; catalog injection; agent place-block order stability.
- Commands run + results:
  - `python -m pytest tests/ -q --tb=line` → exit 1. **4 failed, 1223 passed, 1 skipped** in 1508.46s. Failures: `test_empty_redis_url_selects_in_memory` (cache and rate limiter; Redis URL in the operator environment has no `redis://` scheme), `test_location_settings_defaults` (`LOCATION_V2_ENABLED` is true in that environment), `test_live_gemini_embed_optional` (live embed smoke; model id has no LiteLLM provider prefix). No snapshot, SSE event-name, or GeoJSON test is in the failure list.
  - `python -m pytest tests/architecture -q` → **17 passed**.
  - Resilience suite via `python scripts/run_drills.py` → **18 passed**, exit 0. Artifact `evals/drills/resilience-20261202T180105Z.json`. Earlier fails in the same session are recorded in `docs/v8.2/drill_log.md` and are not passes: missing derived database `wandr_drill_test`, then an LLM outage that saw only `llm_fallback` because a developer fallback chain answered. The harness now starts with `LLM_FALLBACK_MODELS` empty. The pass artifact is the re-run.
  - Darjeeling `--record` → exit 0, `pass_rate=1.00`, `evals/runs/20261202T182110Z-6fad596.json`.
  - Darjeeling `--replay` twice → both exit 0, `pass_rate=1.00`, same 12/12 verdicts (all passed, no reasons). `evals/runs/20261202T182246Z-6fad596.json` and `evals/runs/20261202T182409Z-6fad596.json`.
  - Fixtures-only: manali `20261202T175224Z`, goa `20261202T175233Z`, kalimpong `20261202T175244Z`, each `pass_rate=1.0`, matching stored baselines. No `--update-baseline`.
- Golden/replay gate result vs baseline: pass rate 1.00 vs baseline 1.0. No drop.
- Snapshot suite + architecture guardrails: architecture 17 passed. The full-suite failure list has no snapshot test.
- Flag-off differential identical to baseline?: not re-measured with every V2 flag forced false. The operator replay had `LOCATION_V2_ENABLED=true` and the other V2 flags in that run context false. Pass rate still matched the baseline. Per-flag on-then-off in the drill artifact proves flag logic only.

### Operations
- Timeouts / retries / fallbacks: unchanged product fallback chain. Drill baseline clears `LLM_FALLBACK_MODELS` so a closed primary is a real outage.
- Tracing/log fields added: none in this close-out.
- Latency / token / cost delta vs baseline: **not measured**. Do not treat the replay pass as a latency or cost gate.

### Risk
- Known limitations: planner cache key still omits `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, and `CANONICAL_TRIP_V2_ENABLED`. Those flags stay off. Agent place text is sorted by name so a Qdrant tie does not change the replay hash; scheduling order is unchanged.
- Rollback procedure (tested?): revert the helper, call sites, and the replay fixtures recorded for the new prompts together. Flag defaults do not change.
- Follow-ups (separate changes): baseline aggregator, planner cache fingerprint, fallback model. Parent vault: `symptoms.md` row for `generation_capacity_reached`, and the frontend copy for that error.

- [x] Complete  [ ] Tests passing  [x] Docs + context.md updated  [ ] Ready for integration

Tests passing stays open because `python -m pytest tests/ -q` exited 1 on the four operator-environment failures above. Ready for integration stays open until those are explained or fixed outside this change, and until a PR exists. This note does not archive either OpenSpec change.
