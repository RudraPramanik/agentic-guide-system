## Why

Slice 8 instrumentation and close-out already persist `generation_time_ms`, `run_context`, and `llm_cost_estimate`, and they already have live drill artifacts plus a green Darjeeling replay. The remaining Slice 8 gates still block on **unmeasured** cells in `docs/v8.2/baseline_metrics.md` (p50/p95 latency, LLM calls/trip, cost/trip, coherence, schedule feasibility, invalid-trip rate, persistence failures). Blueprint §11.4 and the rollout checklist refuse invented numbers. This change is the first of three sequential follow-ups (baseline → planner cache fingerprint → fallback model). It builds the measurement and gate tooling parked in `v83-slice-8-evidence-drills-cost-controls/deferred/`, at full fidelity, with no guessed sample sizes and no `--update-baseline` shortcuts.

## What Changes

- **Pure measurement core** under `src/evaluation/measurement/`: percentiles (nearest-rank), rates, applicability, partitioning, agreement, and tolerance derivation over evaluation row dicts. Hand-computed unit tests; no DB I/O in the core.
- **Read-only CLI** `scripts/measure_baseline.py`: window query, partition split or refuse, machine-readable artifact (git sha, timestamp, model, window, partition; no secrets). Never writes evaluation, trip, or run rows.
- **Promotion contract**: `evals/baselines/measured_cells.json` is the source of truth; two agreeing runs in one partition plus a tolerance derived from ≥3 runs promote a cell; `docs/v8.2/baseline_metrics.md` gets a generated block between markers with a drift test.
- **Eval report**: wire `geographic_coherence_km` and `schedule_feasibility` per case and aggregate (null when unscorable). Report-only until a derived tolerance exists; then they MAY gate under existing rules.
- **Operator measurement windows**: at least three live Darjeeling generates in one partition with unchanged flags and model. If p95 exceeds 45 s, stop and report (blueprint 18.9); do not raise the ceiling.
- **Rollout gate checker**: pure core + `scripts/check_rollout_gate.py` over eval reports, drill artifacts, measured cells, suite inventory, and reviewed `evals/rollout/flag_dependencies.json`. Advance or hold with reasons; never mutates settings or flags. Reasoning flag always holds (ADR-013).
- **Slice 4 comparison**: `compare_reports` + `scripts/compare_flag_ab.py` for travel-engine V2 off vs on. Improvement only beyond derived tolerance. Claim exit only when §11.3 holds and ≥2 of {duplicate rate, feasibility, coherence} improve; otherwise record unclaimed with numbers.
- **Cap derivation**: `scripts/derive_spend_cap.py` prints recommended daily cap = measured cost/trip × expected volume × headroom, all inputs explicit; refuses when cost is unmeasured, unpriced, or zero. Does not write settings and does not enable the cap.

## Capabilities

### New Capabilities

- `baseline-measurement-tooling`: One reproducible, partitioned, read-only command computes the measured metrics and the rules that promote a cell from unmeasured to measured.

### Modified Capabilities

- `s0-baseline-record`: Promoted cells must cite partition, observation count, agreeing run paths, tolerance, and date; latency only from real measured duration; not-applicable is not zero.
- `eval-regression-gate`: Eval reports carry coherence and feasibility aggregates; unscorable cases are null; metrics without derived tolerance do not change the gate exit.
- `rollout-stage-gates`: Stage advancement is decided by a gate check over recorded evidence; Slice 4 exit comparison uses the same suite flag-off and flag-on with tolerance-aware improvement.
- `security-cost-controls`: Add a documented spend-cap derivation that refuses unmeasured or unpriced cost and prints inputs; does not invent a default currency amount in source.

## Impact

- **Code:** `src/evaluation/measurement/` (new pure package), `scripts/measure_baseline.py`, `scripts/check_rollout_gate.py`, `scripts/compare_flag_ab.py`, `scripts/derive_spend_cap.py`, eval report assembly in the golden runner / metrics path, `evals/baselines/measured_cells.json`, `evals/rollout/flag_dependencies.json`, possibly `evals/baselines/tolerances.json` when an explicit promote/derive command writes proposed values for human commit. No change to `src/planner/cache.py` (cache follow-up). No fallback model.
- **Tests:** hand-computed measurement tests (19 vs 20 samples, mixed partitions, legacy exclusion, haversine → OSRM not applicable), CLI no-write and determinism, promotion refusal paths, gate hold reasons, Slice 4 compare cases, cap derivation refusals, doc-block drift.
- **Docs:** rewrite Still-unmeasured / measured sections of `docs/v8.2/baseline_metrics.md` from the generated block; update `docs/context.md` Next step; may note Slice 4 exit claimed or still unclaimed from operator evidence. Do not advance any V2 flag default.
- **API / SSE:** none.
- **Database:** read-only queries only. No migration.
- **Packages:** none planned.
- **Flags:** all defaults remain false. Cap stays default off. ADR-013 stay off. Cache gap remains open until the next change.

### AGENT.md constraints that apply

Router → Service → Repository (CLI may use repository/session for read-only selects; no router shortcuts); evaluation records every generation (this change only reads); `travel_engine/` stays pure (metric definitions already there are reused, no I/O added); all env via `get_settings()`; no invented prices or sample-size guesses without a named constant and reason; no hardcoded URLs.

### Scope split with neighbouring changes

| Owner | Change | What it takes |
|---|---|---|
| This change | Baseline aggregator | Measurement tooling, promotion, coherence/feasibility in reports, gate checker, Slice 4 comparison, cap derivation printout |
| Next sequential | Planner cache fingerprint | Four-flag cache key suffix + classification guard (parked as D4) |
| After that | Fallback model | Approved fallback LLM and fallback reason fields |

### Stub vs real

Real: evaluation persistence with run context and duration, golden harness, drill artifacts, off-by-default spend cap. Stub or absent: evaluation HTTP, cancel route, fallback model. This change adds none of those.

### Non-goals

- Fixing the planner cache key or advancing held flags.
- Adding a fallback LLM provider or rewriting ADR-014 beyond what measured evidence needs.
- Inventing cost, latency, or volume numbers to unblock gates.
- Raising `PLANNER_GENERATION_TIMEOUT_SECONDS` if p95 exceeds 45 s.
- Claiming Slice 4 exit without the comparison evidence above.
- Archiving `v83-slice-8-evidence-drills-cost-controls` (sibling cleanup is separate).
- Parent-vault `symptoms.md` / frontend copy for `generation_capacity_reached` (separate changes).
