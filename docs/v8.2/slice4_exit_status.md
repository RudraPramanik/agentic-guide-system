# Slice 4 exit gate status

Date: 2026-12-03.

**Claimed?** No.

Required: non-regression on §11.3 plus improvement on ≥ 2 of {duplicate rate, schedule feasibility, coherence} beyond a derived tolerance.

## 2026-12-03 off / on pair (same destination suite)

Partition notes: `ROUTING_BACKEND=hybrid`, `LOCATION_V2_ENABLED=true`, `MEDIA_ENRICH_ENABLED=true`, other V2 flags false except the travel-engine toggle under test. Model `nvidia_nim/nvidia/nemotron-3.5-lightning-30b-a3b`. No `--update-baseline`.

| Side | Flag | Report | pass_rate | duplicate_stop_count | schedule_feasibility | geographic_coherence_km |
|---|---|---|---|---|---|---|
| off | `TRAVEL_ENGINE_V2_ENABLED=false` | `evals/runs/20261202T203513Z-6fad596.json` | 1.00 | 0 | 1.0 | 13.110 |
| on | `TRAVEL_ENGINE_V2_ENABLED=true` (process env for record) | `evals/runs/20261202T204603Z-6fad596.json` | 1.00 | 0 | 1.0 | 13.953 |

`scripts/compare_flag_ab.py` result: `claimed=false`, `improved_count=0`. Coherence moved the wrong way; duplicates and feasibility unchanged. Tolerances used for the printout were operator-supplied for the compare only — they are **not** promoted into `evals/baselines/tolerances.json` or `measured_cells.json`.

Fewer than three runs per side: exit left **unclaimed**, so the three-run rule for a claim does not apply.

Therefore the Slice 4 exit gate stays **unclaimed**. `TRAVEL_ENGINE_V2_ENABLED` / `VALIDATOR_V2_ENFORCE` remain at safe defaults (off / shadow).
