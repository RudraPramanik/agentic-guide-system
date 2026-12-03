# Rollout checklist (Slice 8.2)

Stage order: `internal → shadow → limited beta → gradual`.

Hard holds:
- `REASONING_LAYER_ENABLED=false` (ADR-013) unless §11.9 is separately met.
- `SUITE_UNDERSIZED` or schema-v2 count &lt; 24 / destinations &lt; 3 → **refuse** production stage pass.
- Unmeasured §4 cells → related relative gates stay **blocked**, not passed. `evals/baselines/measured_cells.json` is still empty (no promotions). Gate checker: `scripts/check_rollout_gate.py` + `evals/rollout/flag_dependencies.json`.
- Failed or missing drills for a flag’s failure modes → no gradual for that flag.
- `MEDIA_ENRICH_ENABLED` held beyond internal (URL policy tests do not advance).

## Suite size gate

| Check | Value (update when re-inventorying) |
|---|---|
| Non-quarantined schema-v2 cases | 44 (`docs/v8.2/golden_inventory.md`) |
| Destinations | 4 |
| `SUITE_UNDERSIZED` | false |
| Darjeeling `--replay` ×2 | 2026-12-02 re-record then replay ×2, both exit 0, `pass_rate=1.00`, same 12/12 verdicts. Runs `20261202T182246Z-6fad596` and `20261202T182409Z-6fad596`. Record run `20261202T182110Z-6fad596`. No `--update-baseline`. Operator env had `LOCATION_V2_ENABLED=true`; other V2 flags in that run were false. Fixtures-only the same day: manali, goa, kalimpong `pass_rate=1.00` (baselines 1.0). |

## Flag enablement order

1. `LOCATION_V2_ENABLED`
2. `TRAVEL_ENGINE_V2_ENABLED` (shadow validator first)
3. `VALIDATOR_V2_ENFORCE` after soak
4. `READINESS_V2_ENABLED`
5. `CANONICAL_TRIP_V2_ENABLED` (FE already filters `stop_status`)
6. `LODGING_V1_ENABLED` / `MEDIA_ENRICH_ENABLED`

## Media one-time reset (`fix-place-media-accuracy`)

Rows written before ADR-016 amendment 7 can hold permanent misses (`[]`) from transient provider errors, and wrong photos from name search. Clear them once, before the flag is turned on anywhere:

1. Check the count first. Record it in the rollout log:
   `SELECT count(*) FROM places WHERE media IS NOT NULL;`
2. Clear the cache (additive column; no schema change):
   `UPDATE places SET media = NULL WHERE media IS NOT NULL;`
3. Check that the count is 0. The next trip read repopulates only the stops that are actually viewed.

Do not run this against production without the count from step 1 in the rollout record.

## Per-stage template

Copy for each flag + stage:

| Item | Result |
|---|---|
| Flag / stage | |
| Suite size OK | |
| §11.3 hard gates | |
| §11.4 measured bands | |
| Drill dependencies passed | |
| Evidence run paths | |
| Decision | advance / hold |

## Current stage board

| Flag | Stage | Notes |
|---|---|---|
| LOCATION_V2 | off | default false |
| TRAVEL_ENGINE_V2 | off | Slice 4 exit **unclaimed** |
| VALIDATOR_V2_ENFORCE | off | shadow only |
| READINESS_V2 | off | |
| CANONICAL_TRIP_V2 | off | |
| LODGING_V1 / MEDIA_ENRICH | off | `MEDIA_ENRICH_ENABLED` held beyond internal. URL tests in `tests/geo/test_media_url_policy.py` do not advance the flag. |
| REASONING_LAYER | off | ADR-013 hold |
| TRAVEL_ENGINE_V2, VALIDATOR_V2_ENFORCE, READINESS_V2, CANONICAL_TRIP_V2 | off | Shared-cache flag-mismatch gap **closed** (2026-12-03 fingerprint). Flags still off: unmeasured cells, Slice 4 exit unclaimed, other stage evidence. On→off drill `evals/drills/resilience-20261202T180105Z.json` + cache unit proof. Do not advance from this row alone. |
