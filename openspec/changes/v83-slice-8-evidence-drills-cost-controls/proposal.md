## Why

Blueprint v8.3 Slice 8 (`docs/steps/wandr_blueprint_version8.md` §9 rows 8.1–8.5) is the gate before any V2 flag moves off `false`. The archived `v83-slice-8-rollout-hardening` change wrote the checklists, ADR-017, and the security review, but left the gate unmet. Reading the code shows why: several "unmeasured" cells are not measurement gaps, they are instrumentation bugs. Nothing can be measured honestly until the instrumentation is fixed, so this change fixes it first.

- `TripEvaluation.generation_time_ms` is read from state in `EvaluationService.record_generation`, but nothing in `src/` ever writes that key. Every row stores `0`, so p50/p95 can never be measured.
- `_generation_trace_metadata` reads `run_id`, `location_strategy`, `llm_provider` and `llm_fallback_reason` from state. None of them is ever written, so the 8.1 dashboard panels built on them would be empty.
- A client disconnect cancels the generate task. `PlannerService.generate` handles `TimeoutError` and `GraphRecursionError` but not `CancelledError`, so a cancelled generation skips `record_evaluation`. That contradicts `AGENT.md` ("evaluation records every generation, even on partial failures") and understates both abort rate and spend.
- Evaluation rows store neither flag state nor routing mode, so a measurement window cannot later be partitioned. A reported "OSRM fallback 0/50" under `ROUTING_BACKEND=haversine` means "never attempted", not "measured zero".
- Five drills are still pending (Qdrant, OSRM, Nominatim, LLM live, SSE reconnect), plus per-flag on→off and cancel. The two open security items (prompt delimitation, media URL safety) and the daily spend cap are also unresolved.
- The planner cache key omits four itinerary-affecting flags, so a flag-on result can be served after the flag is turned off. The owner deferred the fix to a later spec. This change records the gap and holds the affected flags instead of fixing it.

Closing Slice 8 with documents alone would repeat the gap. This change fixes the recording, adds reproducible drills, closes the security items, and adds an off-by-default spend control. Baselines, the rollout gate checker, the cache fix, and the fallback model are owned by later changes.

## What Changes

- **Instrumentation fixes (additive, flag-free):** capture wall-clock generate time on every terminal path; record an evaluation row when a generation is cancelled; persist real run context (run id, flags in effect, routing mode, location strategy, validator finding codes, LLM provider, soft-fallback reasons, cost estimate) in one additive JSONB column on `trip_evaluations`; feed trace metadata from the same real fields. Fields with no real source are removed from the requirement instead of faked, and stay nullable so a later fallback model can use them.
- **Cost accounting:** optional operator-supplied token prices in settings (empty means unknown), a pure per-trip cost function, and the cost estimate stored with its price basis. Unpriced means `null`, never `0`.
- **Dashboards (8.1):** panels read the persisted run context, declare their source field and applicability, and a check fails on an empty series from real data.
- **Drills (8.3):** a deterministic fault-injection suite in CI for Qdrant, OSRM, Nominatim and LLM outage, SSE disconnect with idempotent reconnect, cancel, and per-flag on→off with the planner cache isolated. Plus an operator runner that executes the same scenarios against a disposable stack, without touching `.env`, and writes evidence artifacts the drill log cites. The planner cache rollback gap is recorded in the drill log and the rollout checklist, with a hold on the affected flags.
- **Security (8.4):** untrusted-text delimitation at every LLM call site that carries retrieved or provider text; scheme and host validation for media URLs with a free-providers-only allowlist; a startup posture check that flags process-local rate-limit and cache state in production (non-fatal by default, strict mode opt-in).
- **Daily LLM spend cap (8.4):** admission control before a fresh generation spends tokens. Default off. It activates only when the operator sets prices and a cap value; this change computes no cap amount.
- **Rollout record (8.2):** `rollout_checklist.md` is updated from the evidence this change produces. No flag default changes. Advancing a flag is an operator action recorded on the stage board.

## Capabilities

### New Capabilities

- `generation-evaluation-completeness`: Every generation, including cancelled and timed-out ones, records wall-clock time and a persisted run context in its evaluation row.
- `llm-cost-accounting`: Operator-supplied token prices, a pure derived cost per trip, and unknown-is-not-zero semantics.
- `daily-spend-cap`: Admission control against an operator-configured daily LLM spend cap, with a named terminal error and default-off behavior.
- `prompt-untrusted-text-hygiene`: Retrieved and provider text is delimited and sanitized before it reaches any LLM prompt.

### Modified Capabilities

- `llm-observability-tracing`: Operator metadata must come from real persisted state. The fallback-reason requirement is narrowed to soft fallbacks that exist today.
- `ops-observability-dashboards`: Panels read the persisted run context and carry applicability; unavailable stays unavailable.
- `resilience-drill-log`: Drills are reproducible (automated suite plus operator runner), evidence is a cited artifact, per-flag on→off runs with the cache isolated, and the planner cache gap is recorded until fixed.
- `security-cost-controls`: Replaces the derived-cap requirement with an explicit-setting contract; adds the production posture check and closes the two open review items.
- `place-media`: Stored and returned media URLs must pass scheme and host validation or be dropped, and only free providers are active.

## Impact

- **Code:** `src/planner/service.py` (timing, cancel path, run context), `src/planner/router.py` (pass `run_id`, cap check, additive error code), `src/evaluation/{models,service,repository}.py` plus one additive Alembic migration, `src/core/llm/` (price and cost helper, untrusted-text helper; no new import of any provider SDK), `src/geo/media/` and `src/places/` (URL validation), `src/core/observability/` (posture check), `src/config.py`, `.env.example`, `scripts/` (drill runner only). `src/planner/cache.py` is not changed.
- **Tests:** a new `tests/resilience/` fault-injection suite, per-site prompt hygiene tests, migration up/down tests, cap-math and posture tests, architecture guardrails stay green.
- **Docs:** `docs/v8.2/` (drill log, rollout checklist, security review, ops dashboards), `docs/FE_guide.md` (additive error code), `docs/context.md`. `baseline_metrics.md` and ADR-017 are not changed.
- **API / SSE:** additive only (G8). One new terminal SSE `error` code, `generation_capacity_reached`, emitted only when the cap is enabled and exceeded. No path, event name, or existing DTO changes. A frontend sibling change is needed before ops enables the cap, not before this change merges.
- **Database:** one additive, nullable-default JSONB column and one nullable numeric column on `trip_evaluations`, plus a `created_at` index; migration up/down/up drilled on a disposable DB.
- **Packages:** none planned.
- **Flags:** all defaults remain `false`. Cap enforcement defaults off. `REASONING_LAYER_ENABLED` stays off (ADR-013).

### AGENT.md constraints that apply

Router → Service → Repository only; LLM only through `src/core/llm/client.py`; geo only through `src/geo/`; `travel_engine/` stays pure (no timing or cost code inside it); every external call keeps explicit timeouts, tenacity retry, and a named fallback; all env through `get_settings()`; no hardcoded strings, numbers or URLs outside `config.py` / `travel_rules.py`; evaluation records every generation; SSE stays wrapped in `asyncio.wait_for` at the configured ceiling.

### Scope split with neighbouring changes

| Owner | Change | What it takes |
|---|---|---|
| Next spec | Baseline | Measurement aggregator, measured cells, tolerances, coherence and feasibility in the eval report, rollout gate checker, Slice 4 comparison, cap derivation, live sample size. |
| Later spec | Planner cache | The cache key flag fingerprint and the guard that classifies every flag. |
| Soon | Fallback model | An approved fallback model and its fallback reason. |

Drafted text for the first two is parked in `deferred/README.md`.

### Stub vs real

Real: planner runs and idempotency, run-status GET, evaluation persistence, tracing facade, golden harness and replay, rate limiting (Redis and in-memory). Stub or absent: evaluation HTTP, an explicit cancel route (client abort is the cancel signal today; a route is a last resort), any LLM fallback model. This change adds neither a cancel route nor a fallback model.

### Blueprint vs repo mismatches (flagged per `AGENT.md`)

1. Blueprint §14 and the existing tracing spec require "model/provider/fallback". There is no approved fallback model yet (automatic provider redundancy is deferred in §16, and the owner plans one soon). This change narrows "fallback reason" to the soft fallbacks that exist (default preferences, template narrative) and derives provider from the configured model route.
2. Blueprint §4 gates p50 against "baseline × 1.10", but p95 and p50 were never recorded. Recording starts working here; the baseline change measures and gates.
3. The security-cost spec said the cap default is "computed from measured value × headroom". A runtime-computed cap would hide a hardcoded assumption (expected volume). This change makes the cap an explicit operator setting; the baseline change adds a documented derivation.
4. The kill-switch rule assumes flag off means flag-off output. The planner cache can serve a flag-on result, so this holds only with the cache isolated. The cache change fixes it; until then the gap is recorded and the flags held.

## Non-goals

- Shipping the reasoning layer or changing ADR-013.
- Advancing any V2 flag, or deleting any legacy path (ADR-017 stays keep-both).
- An explicit cancel endpoint, a fallback LLM model, a referral or affiliate media provider, or any provider redundancy.
- Measurement tooling, baselines, tolerances, the rollout gate checker, the Slice 4 comparison, and a computed cap (baseline change).
- A planner cache key change (cache change).
- A Grafana or Prometheus stack. Langfuse plus evaluation rows are the dashboard sources.
- Booking, live prices, FE product work, or the map satellite toggle.
- Backfilling `run_context` for historical evaluation rows.
- Claiming the Slice 4 exit, §11.9, or the v8.3 definition of done without measured proof.
