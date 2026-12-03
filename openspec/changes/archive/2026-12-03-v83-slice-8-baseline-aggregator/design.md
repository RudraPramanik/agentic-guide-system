## Context

See `proposal.md` for why. Instrumentation already writes `generation_time_ms`, `run_context`, and `llm_cost_estimate`. Close-out produced drill artifact `evals/drills/resilience-20261202T180105Z.json` and Darjeeling replay ×2 at `pass_rate=1.00`. `docs/v8.2/baseline_metrics.md` still marks latency, calls, cost, coherence, feasibility, invalid-trip, and persistence as unmeasured. Drafted behavior for this change already lives in `openspec/changes/v83-slice-8-evidence-drills-cost-controls/deferred/` (D5 measurement, D11 gate checker, D12 Slice 4 compare, cap derivation). Cache fingerprint (D4) and fallback model stay out.

Existing pure metrics for coherence and feasibility live under evaluation / travel_engine scorers used by the golden harness. The eval report already carries some aggregates; those two are not yet wired. `evals/baselines/tolerances.json` already gates only measured bands.

## Goals / Non-Goals

**Goals:**

- Pure, testable aggregation over row dicts and reports.
- One read-only measure CLI and promotion path that cannot invent cells.
- Coherence and feasibility visible on every eval report without changing gate exit until tolerances exist.
- A gate checker that reads declared dependencies and recorded evidence only.
- Slice 4 off/on comparison that can claim or refuse exit with numbers.
- Cap recommendation printout that never enables the cap.

**Non-Goals:**

- Changing planner cache keys or flag defaults.
- Shipping a fallback LLM.
- Raising the generate ceiling.
- Writing currency defaults into `config.py`.

## Decisions

### 1. Pure core under `src/evaluation/measurement/`, thin CLIs outside

Percentile (nearest-rank), rates, applicability, partition key, agreement, and tolerance derivation are pure functions over dicts and lists. `scripts/measure_baseline.py`, `check_rollout_gate.py`, `compare_flag_ab.py`, and `derive_spend_cap.py` own I/O. Hand-computed unit tests cover the core without a database.

Alternative: put aggregation inside `scripts/run_evals.py`. Rejected. The runner already owns scoring and baseline freeze; measurement windows are DB windows, not golden cases alone.

### 2. Partition key and sample floor

Partition = `(routing_mode, sorted enabled flags, model)`. Mixed partitions are split or refused, never pooled. Rows without `run_context` are excluded and counted. Percentile minimum is **20** observations: under nearest-rank, p95 equals the max for any `n < 20`. The constant is named and that reason is documented next to it. Live window size above the floor is an operator choice recorded in the artifact, not a hardcoded product volume in source.

### 3. Not applicable vs zero

OSRM (and similar) fallback rates are **not applicable** when the partition never calls that provider (e.g. `ROUTING_BACKEND=haversine`). Writing `0/50` for that case is forbidden. Invalid-trip rate maps finding codes through the existing severity registry. Persistence failures count from planner run rows when run tracking was on for the partition; otherwise the cell stays unmeasured.

### 4. Promotion via JSON + generated doc block

`evals/baselines/measured_cells.json` is the source of truth. Promote only with two agreeing runs and a tolerance derived from ≥3 runs of the same partition (max pairwise relative spread). `--derive-tolerance` prints proposed values and writes nothing; a human commits. `baseline_metrics.md` carries a generated block between markers; a test fails on drift.

Alternative: edit the markdown by hand after each window. Rejected. Drift is how unmeasured cells get fake numbers.

### 5. Coherence and feasibility on the report first

Wire existing pure metric definitions into the eval run report (per case and aggregate). Null when unscorable. Gate exit unchanged until a derived tolerance exists for that metric, then existing tolerance-band rules apply.

### 6. Gate checker reads reviewed dependency data

`evals/rollout/flag_dependencies.json` declares, per flag and stage, required drills and required measured cells. `check_rollout_gate.py` reports advance/hold with reasons. It never edits settings, flags, or docs. Reasoning flag always holds while ADR-013 says stay off. Report evidence git sha as information; hold only on missing/failed evidence. Planner cache gap remains a documented hold until the next change; the checker may note it but this change does not invent a "cache fixed" signal.

### 7. Slice 4 comparison reuses the eval runner

Same non-quarantined suite, flag off and on, same partition. Flag-on path: record then replay in-process so the provider is not required for the second side if fixtures exist. Pure `compare_reports(off, on, tolerances)` decides improvement beyond tolerance. Claim exit only when §11.3 holds and ≥2 of {duplicate rate, feasibility, coherence} improve; otherwise write "exit not claimed" with numbers into the Slice 4 status doc.

### 8. Cap derivation is print-only

`derive_spend_cap.py` = measured cost/trip × expected volume × headroom. All three inputs explicit CLI/args. Refuse when cost unmeasured, unpriced, or zero. Never writes `.env` or settings. Expected volume and headroom are product inputs for that run, not constants in source.

## Risks / Trade-offs

- [Live window has `generation_time_ms` still zero on old rows] → Exclude zeros for latency promotion; require instrumentation-era rows with real duration.
- [p95 > 45 s on the live window] → Stop; report; do not raise the ceiling (blueprint 18.9).
- [Operator cannot get ≥20 rows in one partition] → Cell stays unmeasured; gate checker holds; no invented pad.
- [Cost prices unset] → Cost cell and cap derivation refuse; spend cap stays off.
- [Slice 4 on/off needs separate replay fixtures] → Operator records both sides; do not `--update-baseline` to hide a drop.
- [Sibling evidence change still open] → This change does not archive it; leftover inventory boxes are out of scope.

## Migration Plan

No schema migration. Deploy is additive scripts and report fields. Rollback: remove scripts and revert report wiring; `measured_cells.json` stays or is deleted with the commit. Cap remains off either way. Flag defaults unchanged.

## Open Questions

None that change the specs or task breakdown. Exact live window length above the 20-observation floor is chosen at operator apply time and recorded in the artifact.
