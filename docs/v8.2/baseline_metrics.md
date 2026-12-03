# Slice 0.3 baseline metrics

Read date: 2026-11-17. Source command: `python scripts/run_evals.py --destination darjeeling --fixtures-only`. The runner was not edited.

## 1. Retired live report

Copied from `evals/baselines/darjeeling.json` before any `--update-baseline` run.

| Field | Value |
|---|---|
| git sha | `3b58df2` |
| timestamp | `20260826T142922Z` |
| pass rate | 0.6666666666666666 (8 of 12 cases) |
| mode | `generate` on every case |
| case-set hash | `75f7af9c24c2` |

The on-disk copy of that run remains `evals/runs/20260826T142922Z-3b58df2.json`. This file is not the v8.3 baseline.

## 2. Fixtures-only pair

The two reports below were compared on `pass_rate` and on each case `id`, `passed`, `reasons`, and `mode`. Timestamps differ. Those stable fields match.

| Run | Path |
|---|---|
| First | `evals/runs/20261116T220232Z-dfcb8f0.json` |
| Second | `evals/runs/20261116T220235Z-dfcb8f0.json` |
| Freeze (`--update-baseline`) | `evals/runs/20261116T220307Z-dfcb8f0.json` |

| Field | Value |
|---|---|
| matched | yes |
| pass rate | 1.0 (12 of 12 cases) |
| mode | `fixture` on every case |
| git sha | `dfcb8f0` |
| designated baseline | `evals/baselines/darjeeling.json` (stable fields equal the pair) |

Failed case ids: none. This pass rate is a fixtures-only score. It is not a live generate result and it is not a latency or cost figure.

## 3. Measured in Slice 8 Phase 0

Procedure: `docs/v8.2/measurement_procedure.md`.

### 3a. Fixtures-only / suite size

| Metric | Value | Evidence |
|---|---|---|
| Schema-v2 non-quarantined case count | 44 | `docs/v8.2/golden_inventory.md` |
| Distinct destinations | 4 | Darjeeling, Goa, Kalimpong, Manali |
| Duplicate stop count (fixtures-only) | 0 | `evals/runs/20261118T194329Z-6fad596.json` (+ manali/goa/kalimpong fixtures runs same day) |
| Fixtures-only pass rate (darjeeling) | 1.0 | `evals/runs/20261118T194329Z-6fad596.json` |
| Darjeeling `--replay` ×2 | exit 0, `pass_rate=1.00` | `evals/runs/20261118T202936Z-6fad596.json`, `evals/runs/20261118T203119Z-6fad596.json` (after `--record`) |

### 3b. Live record window (tokens / fallbacks)

Source: `trip_evaluations` for Darjeeling id `458854b1-…` created within 4 hours of 2026-11-19 record (`n=50`). Command: `python scripts/run_evals.py --destination darjeeling --record` then DB read via measurement helper. Model: `nvidia_nim/nvidia/nemotron-3.5-lightning-30b-a3b`.

| Metric | Value | Notes |
|---|---|---|
| Tokens per trip (median) | 10820 | total_tokens |
| Tokens per trip (mean) | 11598.4 | |
| Tokens per trip (min–max) | 8857–14149 | |
| Geo fallback rate | 0 / 50 | `used_geo_fallback` |
| OSRM fallback rate | 0 / 50 | `used_osrm_fallback` |
| Abort rate | 0 / 50 | `abort_triggered` |
| Validation passed | 50 / 50 | |

<!-- measured-cells:start -->

| Metric | Status | Value | Observations | Tolerance | Evidence |
|---|---|---|---|---|---|
| _(none)_ | unmeasured | — | — | — | — |

<!-- measured-cells:end -->

## 4. Still unmeasured

No stand-in number is recorded. These cells **block** the named Slice 8 gates. `evals/baselines/measured_cells.json` has no promoted cells.

### 4a. Live window stop (2026-12-03) — latency ceiling

Partition: `routing_mode=hybrid`, flags `LOCATION_V2_ENABLED` + `MEDIA_ENRICH_ENABLED`, model `nvidia_nim/nvidia/nemotron-3.5-lightning-30b-a3b`. Command: `python scripts/run_evals.py --destination darjeeling` (live, not replay). Report `evals/runs/20261202T203513Z-6fad596.json` (`pass_rate=1.00`). Measure artifact `evals/runs/measure-live-window1.json` (`n=12`, percentiles `insufficient_samples` under floor 20).

Observed `generation_time_ms` (ms): min 30357, max 52752; **5 of 12 trips already > 45000**. Further live windows were **stopped** per procedure (do not raise the 45 s ceiling). p50/p95 stay unmeasured — not promoted.

| Metric | Status | Blocks |
|---|---|---|
| Invalid-trip rate | report aggregate on measure artifact is 0.0 for this n=12 window; **not promoted** (needs two agreeing runs + derived tolerance) | broader §11.3 claims |
| Coherence | on live report (~13.1 km) but **not promoted** into measured cells | Slice 4 exit claim |
| Schedule feasibility | on live report (1.0) but **not promoted** | Slice 4 exit claim |
| p50 latency | unmeasured (n&lt;20; window stopped on ceiling evidence) | relative stage gates |
| p95 latency | unmeasured (same; raw samples already breach 45 s) | relative stage gates; **do not raise ceiling** |
| LLM calls per trip | ~8.42 on measure artifact; **not promoted** | |
| Cost per trip | unmeasured / unpriced (`llm_unpriced_models` includes the active model; no $/token table) | spend cap stays off |
| Persistence failures | unmeasured (run tracking not required for this window) | |
