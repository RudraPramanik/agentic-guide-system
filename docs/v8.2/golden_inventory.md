# Golden suite inventory (Slice 8 Phase 0)

Inventory date: 2026-11-19. Counts are from files on disk. No invented fills.

## Schema-v2 itinerary cases (`load_golden_cases`)

These are the only cases that count toward blueprint §11.2 total (≥ 24) and destination (≥ 3) minima for Slice 8 entry.

| Folder | Files | Non-quarantined | Destinations named |
|---|---|---|---|
| `evals/golden/darjeeling/` | 12 | 12 | Darjeeling |
| `evals/golden/manali/` | 16 | 16 | Manali |
| `evals/golden/goa/` | 12 | 12 | Goa |
| `evals/golden/kalimpong/` | 4 | 4 | Kalimpong (sparse-town) |

### Pre-expansion (before Slice 8 case add)

| Metric | Value |
|---|---|
| Non-quarantined schema-v2 cases | 12 |
| Distinct destinations | 1 (Darjeeling) |
| §11.2 S2 minimum met? | **no** (`SUITE_UNDERSIZED`) |

### Post-expansion (Slice 8 Phase 0)

| Metric | Value |
|---|---|
| Non-quarantined schema-v2 cases | 44 |
| Distinct destinations | 4 (Darjeeling, Goa, Kalimpong, Manali) |
| §11.2 S2 minimum met? | **yes** (no `SUITE_UNDERSIZED`) |
| Composition gaps | none |
| Toward v8.3 DoD (≥ 40) | **met on count** (40+); human review of new cases still required on merge |
| Live `destination_id` on new folders | omitted until catalog UUIDs verified — fixtures-only only |
| Darjeeling `--replay` set | unchanged (12 cases) so CI LLM fixtures stay valid |

### Post-expansion `case_type` counts (schema-v2 only)

| case_type | Count | §11.2 minimum | Gap |
|---|---|---|---|
| itinerary_preference | 12 | (not in composition table) | n/a |
| landmark_vs_city | 4 | 4 | 0 |
| ambiguous_name | 3 | 3 | 0 |
| map_pin_radius | 2 | 2 | 0 |
| neighborhood_or_address | 2 | 2 | 0 |
| sparse_data | 3 | 3 | 0 |
| multi_day | 5 | 4 | 0 |
| duplicate_prone | 3 | 3 | 0 |
| routing_failure | 2 | 2 | 0 |
| llm_unavailable | 2 | 2 | 0 |
| over_travel_budget | 2 | 2 | 0 |
| unknown_opening_hours | 2 | 2 | 0 |
| guide_suggestion | 2 | 2 | 0 |

Note: existing Darjeeling cases use `max_days: 3` but `case_type` is `itinerary_preference`, so they do **not** close the `multi_day` composition slot. New `multi_day` cases live under Manali/Goa.

## Separate suites (do **not** count toward schema-v2 §11.2 total)

| Suite | Path | Files | Schema |
|---|---|---|---|
| Location offline | `evals/golden/location/` | 5 | location suite (`kind`), not schema-v2 |
| Retrieval offline | `evals/golden/retrieval/` | 2 | retrieval suite, not schema-v2 |

These remain valuable gates via `--suite location` / `--suite retrieval`. They are not interchangeable with itinerary schema-v2 cases.

## CI / replay note

`python scripts/run_evals.py --destination darjeeling --replay` stays on the twelve Darjeeling cases and their recorded LLM fixtures. New destination folders are scored with `--fixtures-only` until live/replay recordings exist. Live `destination_id` values are omitted for new folders until catalog UUIDs are verified in a real DB — fixtures-only does not require them.
