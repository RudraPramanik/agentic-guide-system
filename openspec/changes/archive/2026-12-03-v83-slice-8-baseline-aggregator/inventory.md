# Baseline aggregator inventory (task 1.2)

Recorded 2026-12-03. Wiring stays additive.

## Pure metric entry points (already exist)

| Metric | Module | Notes |
|---|---|---|
| `geographic_coherence_km(coords)` | `src/evaluation/metrics/__init__.py` | Returns `None` when fewer than 2 points |
| `schedule_feasibility(days, active_cap, travel_cap)` | same | Returns 1.0 on empty days |
| `duplicate_stop_count(place_ids)` | same | Already on eval report cases and aggregate |
| `check_geo_coherence` | `src/travel_engine/trip_validator.py` | Validator warnings; not the eval report metric |
| Finding severity registry | `src/travel_engine/findings.py` (`Severity.CRITICAL`, `_RULES`) | Use for invalid-trip rate |

## Current eval report shape (`scripts/run_evals.py`)

Top-level: `destination`, `timestamp`, `git_sha`, `case_set_hash`, `pass_rate`, `cases`, `quarantined_cases`, `judge`, `metrics`, `suite_inventory`, optional `suite_undersized_marker`.

Per case today: `id`, `passed`, `reasons`, `mode`, `quarantined`, `duplicate_stop_count`.

`metrics` today: only `duplicate_stop_count` (sum over non-quarantined).

**Not yet on the report:** `geographic_coherence_km`, `schedule_feasibility` (per case or aggregate).

## Confirmation

This change does not edit `src/planner/cache.py` and does not add a fallback model.
