## Why

Blueprint v8.3 Slice 8 (`docs/steps/wandr_blueprint_version8.md` §9 rows 8.1–8.5, §11.3–§11.4, §14, §15, §18) is still the gate before any V2 flag leaves `false`. `v83-slice-8-evidence-drills-cost-controls` already landed the instrumentation, cost accounting, simulated drills, media URL checks, and the off-by-default spend cap, and then stopped. What remains is the part that actually closes the gate: untrusted-text hygiene at every real LLM call site, live drill evidence in `docs/v8.2/drill_log.md`, a Darjeeling `--replay` that exits 0 on the active model, and a rollout record that cites that evidence without advancing a flag.

`docs/context.md` (2026-11-19) still names this as the next step. Closing it with a shorter checklist would leave gradual enablement blocked and would leave the open §15 items (prompt delimitation, media hold) unmarked.

## What Changes

- **Prompt hygiene (8.4), full call-site set:** one helper in `src/core/llm/` (fixed delimiter, control-character removal, delimiter neutralization, settings-driven length with a visible truncation marker, one fixed instruction sentence). Apply it at every gateway call site that carries retrieved or provider text: agent messages, narrative, place enrichment, experience reasoner, critic, and the offline judge. `parse_preferences` stays out of scope because that text is the user's own request. An architecture guard fails when a new gateway call site is undeclared. One end-to-end test shows an injected venue is not scheduled.
- **Replay re-record (operator):** `python scripts/run_evals.py --destination darjeeling --replay` currently exits 1 with `replay_miss` on a clean HEAD (fixture identity `877275a2136a2600309c160dde5172cbaa310fe26601c05364e173a8ca61f711`). Re-record that destination against the active model, then `--replay` twice. Run the other destination suites fixtures-only. A pass-rate drop blocks the task. `--update-baseline` is forbidden as a way to hide that drop.
- **Live drills (8.3):** run the existing `scripts/run_drills.py` scenarios on a disposable stack (migration up/down/up, Qdrant, OSRM, Nominatim, LLM, SSE reconnect, cancel, each flag on-then-off with the cache isolated). Commit the evidence JSON. Rewrite `docs/v8.2/drill_log.md` so every catalog row cites an artifact, is labelled simulated or live, states that client abort is the cancel signal, and states the planner-cache rollback gap. A failed live drill is a filed gap, not a pass.
- **Security review close:** mark prompt and media items met in `docs/v8.2/security_review_slice8.md` only with the covering test citations. Keep every other item open with an owner. Hold `MEDIA_ENRICH_ENABLED` beyond internal until the media item is met.
- **Rollout record:** update `docs/v8.2/rollout_checklist.md` from the evidence above. Do not advance any flag. Leave Slice 4 exit unclaimed. Leave ADR-017 keep-both unchanged.
- **Close-out:** full pytest, architecture, resilience, and Darjeeling `--replay` ×2. Fill the blueprint §19 completion report from pasted results. Update `docs/context.md` with verified facts only, and name the follow-up changes (baseline, planner cache, fallback model). Note the parent-vault follow-ups (`generation_capacity_reached` in `symptoms.md`, frontend copy) as separate changes.

No new HTTP path, SSE event name, or DTO. No flag default change.

## Capabilities

### New Capabilities

- `prompt-untrusted-text-hygiene`: Retrieved and provider text is delimited, sanitized, and bounded before it reaches any LLM prompt; every gateway call site declares that handling.

### Modified Capabilities

- `resilience-drill-log`: A catalog row is a live pass only when the drill log cites a live artifact that observed the named fallback. A simulated CI pass does not rewrite that row to pass, and gradual rollout stays blocked while a required live row is pending or failed.
- `eval-golden-harness`: Slice 8 close-out requires a live Darjeeling `--record` followed by two identical `--replay` runs. A pass-rate drop blocks close-out. `--update-baseline` must not be used to absorb that drop.
- `security-cost-controls`: The prompt-delimitation and media-URL review items are marked met only with this change's test citations. `MEDIA_ENRICH_ENABLED` stays off beyond an internal stage until the media item is met.

## Impact

- **Code:** `src/core/llm/` (hygiene helper only; no provider SDK import), call sites in `src/planner/graph/`, `src/planner/reasoning/`, `src/places/service.py`, `src/evaluation/judge/`, `src/config.py`, `.env.example`. `src/planner/cache.py` is not changed. `travel_engine/` stays pure.
- **Tests:** per-site delimiting tests, architecture call-site registry, injected-venue end-to-end, existing resilience suite stays the simulated form.
- **Operator artifacts:** `evals/drills/` evidence JSON, re-recorded fixtures under `evals/replay/`, drill log entries. These need a live key and a disposable stack; they are not optional documentation.
- **Docs:** `docs/v8.2/drill_log.md`, `docs/v8.2/security_review_slice8.md`, `docs/v8.2/rollout_checklist.md`, `docs/v8.2/slice4_exit_status.md` (exit stays unclaimed), `docs/context.md`. ADR-017 and `baseline_metrics.md` are not rewritten into measured cells.
- **API:** none.
- **Flags:** all defaults remain `false`. `REASONING_LAYER_ENABLED` stays off (ADR-013). No flag is advanced on the rollout board.
- **Packages:** none.

### AGENT.md constraints that apply

Router → Service → Repository only. LLM only through `src/core/llm/client.py`. Geo only through `src/geo/`. `travel_engine/` has no I/O, timing, or cost code. External calls keep timeout, tenacity, and a named fallback. All env through `get_settings()`. Evaluation records every generation. Do not invent endpoints. Do not claim a gate closed when `docs/context.md` says it is open.

### Blueprint mismatches (carried, not re-decided)

1. There is still no approved fallback model. This change does not add one. Soft-fallback reasons stay limited to what the instrumentation change already records.
2. p50/p95 gates in blueprint §4 stay unenforced here. Duration is now stamped; measuring it is the baseline change.
3. The daily cap stays the explicit operator setting already implemented. This change does not derive a dollar amount.
4. The planner cache can still serve a flag-on result after the flag is off. This change records the hold. It does not change the cache key.

### Stub vs real

Real and already in tree: evaluation persistence, run tracking (flag default false), drill runner, media URL validator, spend-cap admission (default off), golden `--replay`. Absent and staying absent: evaluation HTTP, an explicit cancel route, an LLM fallback model. Client abort remains the cancel signal.

## Non-goals

- Redoing instrumentation, cost columns, simulated drill tests, media URL validation, or the spend-cap router branch. Those tasks in `v83-slice-8-evidence-drills-cost-controls` are already checked.
- Measurement aggregator, measured cells, tolerances, the rollout gate checker, Slice 4 flag-on comparison, and cap derivation (`deferred/` in the instrumentation change). Those are the following change, because they need the live evidence this close-out produces.
- Planner cache key fingerprint.
- A fallback LLM model, an explicit cancel route, a referral media provider.
- Advancing any V2, lodging, media, or reasoning flag. Deleting a legacy path.
- Guidebook UI, map satellite toggle, PDF export, or frontend copy for `generation_capacity_reached` (parent/FE siblings after this merges).
- Claiming Slice 4 exit, §11.9, or the v8.3 definition of done.
