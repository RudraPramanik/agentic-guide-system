# Deferred from `v83-slice-8-evidence-drills-cost-controls`

This folder is **not part of the change**. It is not validated and not archived as specs. It holds drafted planning text that the owner moved to later changes, so the next proposal can start from it instead of from nothing.

## Where each part goes

| Parked item | Goes to | Why deferred |
|---|---|---|
| `specs/baseline-measurement-tooling`, `specs/s0-baseline-record` | Baseline change (next spec) | Owner decision: baseline setup is its own spec |
| `specs/eval-regression-gate` (coherence and feasibility in the eval report) | Baseline change | Needs tolerances derived from measured runs |
| `specs/rollout-stage-gates` (gate checker, Slice 4 comparison) | Baseline change | Reads measured cells and tolerances |
| Cap derivation (`scripts/derive_spend_cap.py`) | Baseline change | Needs a measured cost per trip |
| `specs/planner-cache-backend` (flag fingerprint in the cache key) | Cache change (later spec) | Owner decision: discuss the cache design first |

Task numbers below (3.x, 4.x, 6.x, 7.x) refer to the earlier draft of `tasks.md`, before it was renumbered.

## Owner answers that shaped this change

1. **Fallback model:** one will be added soon, in its own change. Run-context and trace fields stay nullable and additive so it can fill them. This change builds none of it.
2. **Cancel route:** possible, but a last resort. Considered only if drill evidence shows client abort is insufficient.
3. **Strict production posture:** non-fatal by default, strict mode is an opt-in setting.
4. **Live sample size:** decided from product goal and scope in the baseline change. This change fixes no number.
5. **Media:** free providers only now. A referral or affiliate provider is a separate change and is not activated.

## Open design points for the cache change

- The planner cache key (`src/planner/cache.py`) does not include `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED` or `CANONICAL_TRIP_V2_ENABLED` (the key already has an optional `location_suffix` for the V2 location anchor and a `reasoning_suffix` for the reasoning layer, so those two are covered; the four named flags are not). A flag-on result can be served after the flag is turned off, for up to `PLANNER_CACHE_TTL_SECONDS`.
- Until that change lands, the drill log and rollout checklist carry the gap and a hold (see the `resilience-drill-log` spec in this change).

---

## D4 (parked). The planner cache key gains an itinerary-affecting flag fingerprint

`build_planner_cache_key` gains a third optional suffix, derived from a declared tuple of itinerary-affecting flags (`TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`; the location and reasoning flags already have their own suffixes and the cache change decides whether to fold them in). The suffix is empty when all are false, so legacy key material is byte-identical and existing entries stay valid. The reasoning suffix keeps its current form.

A guardrail test enumerates every boolean `*_ENABLED` / `*_ENFORCE` field on `Settings` and fails when a flag is neither in the affecting tuple nor in an explicit, reasoned exemption list (for example lodging and media, which run after save). A new flag therefore cannot silently skip the decision.

Alternatives considered:
- *Flush the cache on flag change.* Rejected: flags are env at process start, there is no change event, and multi-process Redis state makes a flush racy.
- *Shorten the TTL.* Rejected: it narrows the leak and keeps it.

Parked tasks:
- 4.1 Add the fingerprint to `build_planner_cache_key` and to the get/set call sites; empty when all flags are off. Tests: legacy key byte-identical with all off; differing sets give differing keys; flag-on entry is a miss for a flag-off request.
- 4.2 Guard test enumerating boolean `*_ENABLED` and `*_ENFORCE` settings against the declared affecting list and the reasoned exemption list. Fails on an unclassified flag.

## D5 (parked). Measurement is a pure aggregator behind a thin CLI

`src/evaluation/measurement/` holds pure functions over row dicts (percentile, rates, applicability, partitioning, agreement, tolerance derivation). `scripts/measure_baseline.py` does the read-only DB query, calls the pure core, and writes the artifact. Pure core means hand-computed unit tests.

Rules to carry:
- Percentile method: nearest-rank.
- Minimum sample: 20 observations for any reported percentile. Under nearest-rank, p95 equals the maximum for any `n` below 20. The constant is named and carries that reason. (Run size above the minimum is decided from product goal and scope.)
- Partition key: `(routing_mode, sorted enabled flags, model)`. A window with more than one partition is split or refused, never pooled. This change already persists all three in `run_context`.
- Not applicable: provider fallback rates are not applicable when the partition never calls that provider (OSRM under `haversine`). This corrects the earlier "OSRM fallback 0/50" reading.
- Invalid-trip rate: finding codes mapped to severity through the existing finding registry.
- Persistence failures: counted from run rows in a run-tracking partition, otherwise unmeasured. A failed evaluation write leaves no row.
- Tolerance: derived from at least three runs of one partition as the maximum pairwise relative spread, written only by an explicit command and committed by a human.

Measured cells live in `evals/baselines/measured_cells.json` (source of truth). `docs/v8.2/baseline_metrics.md` gets a generated block between markers, and a test asserts the doc block matches the JSON.

Parked tasks:
- 3.1 Pure core with hand-computed tests (19 vs 20 observations, mixed partitions, legacy rows excluded and counted, haversine gives not applicable for OSRM fallback).
- 3.2 Wire `geographic_coherence_km` and `schedule_feasibility` into the eval report (per case and aggregate; null when not scorable). Keep gate exit semantics unchanged.
- 3.3 `scripts/measure_baseline.py`: read-only window query, artifact with git sha, timestamp, model, window, partition. Test no writes and deterministic output.
- 3.4 Invalid-trip rate and persistence failures as described above.
- 3.5 `measured_cells.json`, a promote command that requires two agreeing runs and a derived tolerance, generated doc block and a drift test.
- 3.6 `--derive-tolerance` over at least three runs; prints proposed values, writes nothing; refuses with fewer than three.
- 3.8 **[operator]** Measurement windows for one partition: at least three live runs of `python scripts/run_evals.py --destination darjeeling` with unchanged flags and model. If p95 exceeds 45 s, stop and report (blueprint 18.9); do not change the ceiling.
- 3.9 Rewrite the "Still unmeasured" section of `docs/v8.2/baseline_metrics.md` from the generated block.

## D11 (parked). Gate checker reads declared dependencies and recorded evidence

`scripts/check_rollout_gate.py` wraps a pure core. Inputs: the eval report paths, the drills directory, `measured_cells.json`, the suite inventory, and `evals/rollout/flag_dependencies.json`. That reviewed data file declares, per flag and stage, the required drills, required cells, and whether a live drill is required. Output is advance or hold with each reason. It never edits settings, flags, or docs. It reports the evidence git sha and commit distance as information, and holds only on missing or failed evidence. Once the cache change lands, it should also hold on an open planner cache gap.

Parked tasks:
- 7.1 Reviewed `flag_dependencies.json` with a schema test and a test that every named drill and cell exists.
- 7.2 Pure gate core and CLI: hold on failed hard gate, undersized suite, unmeasured dependent cell, missing or failed drill, or the reasoning flag. Tests per hold reason and for the no-mutation property.

## D12 (parked). Slice 4 comparison reuses the eval runner

Flag-on versus flag-off runs the same suite twice through `run_evals.py`, with the flag set only in that process's environment (record then replay for the flag-on path). A pure `compare_reports` applies the tolerance rules. A metric counts as improved only beyond its derived tolerance; no derived tolerance means not improved.

Parked tasks:
- 7.3 `compare_reports(off, on, tolerances)` and `scripts/compare_flag_ab.py`. Tests for inside-tolerance, two-improved, one-improved.
- 7.4 **[operator]** Record and replay with `TRAVEL_ENGINE_V2_ENABLED` off and on, at least three runs per side. Claim the Slice 4 exit only if all 11.3 gates hold and two of three metrics improved; otherwise record "exit not claimed" with numbers.

## Cap derivation (parked)

- 6.4 `scripts/derive_spend_cap.py`: cost per trip x expected volume x headroom with all inputs explicit; refuses when cost is unmeasured, unpriced, or zero; prints inputs and sources. Tests for each refusal and the arithmetic. Expected volume and headroom are product inputs, not constants.

Parked requirement text (from `daily-spend-cap`): "The repository MUST provide a documented derivation that computes a recommended cap as measured cost per trip multiplied by the expected daily trip volume multiplied by a headroom factor, with all three inputs supplied explicitly. The derivation MUST refuse to produce a value when cost per trip is unmeasured or unpriced, and MUST print its inputs and their sources with the result."
