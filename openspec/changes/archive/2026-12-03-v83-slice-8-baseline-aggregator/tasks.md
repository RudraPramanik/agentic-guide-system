## 1. Preflight

- [x] 1.1 Re-read `docs/context.md`, `AGENT.md`, `docs/v8.2/baseline_metrics.md`, `docs/v8.2/measurement_procedure.md`, blueprint §4 / §11.3–§11.4 / §18.9, and the parked text under `openspec/changes/v83-slice-8-evidence-drills-cost-controls/deferred/`. Confirm this change does not edit `src/planner/cache.py` or add a fallback model.
- [x] 1.2 Inventory the existing pure coherence and schedule-feasibility metric entry points and the current eval report shape. Record which fields are already present so wiring stays additive.

## 2. Measurement core

- [x] 2.1 Add `src/evaluation/measurement/` with pure functions for nearest-rank percentiles, rates, applicability, partition key, agreement, and tolerance derivation over row dicts. Document the sample floor of 20 with the nearest-rank reason next to the named constant.
- [x] 2.2 Unit-test: 19 vs 20 observations for p95; mixed partitions refuse or split; legacy rows without run context excluded and counted; haversine partition marks OSRM fallback not applicable; agreement within / beyond tolerance; derive-tolerance refuses fewer than three runs.
- [x] 2.3 Invalid-trip rate maps finding codes through the existing severity registry. Persistence failures count from run-tracking rows when present; otherwise report unmeasured. Tests for each path.

## 3. Measure CLI and promotion

- [x] 3.1 Add `scripts/measure_baseline.py`: read-only window query, call the pure core, write a machine-readable artifact with git sha, timestamp, model, window, partition. Test: no DB writes; identical inputs → identical metrics.
- [x] 3.2 Add `evals/baselines/measured_cells.json` schema (empty or unmeasured placeholders). Add a promote path that requires two agreeing run artifacts and a derived tolerance; refuse otherwise. Do not invent cells.
- [x] 3.3 Add `--derive-tolerance` (or sibling command) over ≥3 run artifacts of one partition: print proposed tolerances, write nothing. Refuse with fewer than three.
- [x] 3.4 Generate the marked block in `docs/v8.2/baseline_metrics.md` from `measured_cells.json`. Add a drift test that fails when the block and JSON disagree.

## 4. Eval report metrics

- [x] 4.1 Wire `geographic_coherence_km` and `schedule_feasibility` into the eval run report (per case and aggregate). Unscorable cases use null, never zero.
- [x] 4.2 Confirm gate exit is unchanged when those metrics lack a derived tolerance. Add a test that a coherence change without tolerance does not flip the exit code.
- [x] 4.3 Run Darjeeling `--fixtures-only` (and at least one other destination) and confirm the new fields appear without a pass-rate drop. Do not `--update-baseline`.

## 5. Operator measurement windows

- [x] 5.1 **[operator]** Choose one partition (routing mode, flags, model) and run at least three live `python scripts/run_evals.py --destination darjeeling` windows with unchanged settings. Prefer instrumentation-era rows with real `generation_time_ms`. If p95 exceeds 45 s, stop and report; do not raise the ceiling.
- [x] 5.2 **[operator]** Run `measure_baseline.py` on those windows. Derive tolerances. Promote only cells that meet the two-run agreement rule. Rewrite the Still-unmeasured section from the generated block. Leave the rest unmeasured.
- [x] 5.3 **[operator]** Configure token prices only if product supplies them; otherwise leave cost unmeasured and leave the spend cap off. Never invent a $/token table.

## 6. Cap derivation

- [x] 6.1 Add `scripts/derive_spend_cap.py`: recommended cap = measured cost/trip × expected volume × headroom, all inputs explicit. Refuse when cost is unmeasured, unpriced, or zero. Print inputs and sources. Never write settings.
- [x] 6.2 Tests for each refusal path and for correct arithmetic on hand-built inputs.

## 7. Rollout gate checker

- [x] 7.1 Add reviewed `evals/rollout/flag_dependencies.json` declaring per flag and stage the required drills and measured cells. Schema test; every named drill and cell must exist or be explicitly marked pending.
- [x] 7.2 Pure gate core + `scripts/check_rollout_gate.py`: hold on failed hard gate, undersized suite, unmeasured dependent cell, missing/failed drill, or reasoning flag. Tests per hold reason and a no-mutation property. Never edit settings or flags.

## 8. Slice 4 comparison

- [x] 8.1 Add pure `compare_reports(off, on, tolerances)` and `scripts/compare_flag_ab.py`. Tests: inside-tolerance not improved; two-of-three improved claims; one-of-three leaves unclaimed.
- [x] 8.2 **[operator]** Record and replay with `TRAVEL_ENGINE_V2_ENABLED` off and on (same partition), at least three runs per side when claiming improvement. Update `docs/v8.2/slice4_exit_status.md` to claimed only if §11.3 holds and ≥2 of {duplicate rate, feasibility, coherence} improved beyond tolerance; otherwise leave unclaimed with numbers. Do not `--update-baseline` to hide a drop.

## 9. Close-out

- [x] 9.1 Run `python -m pytest tests/evaluation tests/architecture -q` and the new measurement / gate / compare / derive suites. Paste results.
- [x] 9.2 Update `docs/context.md` (Last updated, Next step naming planner-cache then fallback-model as the remaining sequence, Progress for 8.1–8.5 / baseline row, measured vs still-unmeasured facts only).
- [x] 9.3 Update rollout checklist cells that now have measured evidence; do not advance any flag. Keep ADR-013 and MEDIA_ENRICH holds.
- [x] 9.4 `openspec validate v83-slice-8-baseline-aggregator --type change --strict`. Do not archive in this task. Do not start the cache or fallback proposes here.
