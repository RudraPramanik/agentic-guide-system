# Slice 8 measurement procedure (Phase 0 / task 2.1)

Purpose: define how to fill currently **unmeasured** cells in `baseline_metrics.md` without inventing numbers. Until two agreeing runs exist for a metric, that cell stays unmeasured and blocks any Slice 8 gate that depends on it.

## Environment to record on every run

| Field | How to capture |
|---|---|
| git sha | `git rev-parse --short HEAD` |
| date (UTC) | run report `timestamp` |
| `LLM_MODEL` | value from `get_settings()` / `.env` (do not paste secrets) |
| routing backend | `ROUTING_BACKEND` |
| V2 flags | `LOCATION_V2_ENABLED`, `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`, lodging/media flags — all should be **false** for the control baseline |
| host class | `local` / `ci` / `prod-like` |

## Commands

### A. Fixtures-only (deterministic; no LLM)

```text
python scripts/run_evals.py --destination darjeeling --fixtures-only
python scripts/run_evals.py --destination manali --fixtures-only
python scripts/run_evals.py --destination goa --fixtures-only
python scripts/run_evals.py --destination kalimpong --fixtures-only
```

Use for: gate pass rate, duplicate_stop_count from report metrics when present. Does **not** measure live latency, tokens, or cost.

### B. Replay (LLM fixtures; no provider)

```text
python scripts/run_evals.py --destination darjeeling --replay
```

Use for: CI regression. Requires a complete `evals/replay/` set for the active model and prompt path. A `replay_miss` is a hard fail — do not paper over with `--update-baseline`.

Status 2026-11-19 (updated): after `python scripts/run_evals.py --destination darjeeling --record`, replay ×2 exited 0 with `pass_rate=1.00` (`evals/runs/20261118T202936Z-6fad596.json`, `evals/runs/20261118T203119Z-6fad596.json`).

### C. Live generate (measurement only; not PR gate)

```text
python scripts/run_evals.py --destination darjeeling
```

Requires `LLM_API_KEY`, seeded Darjeeling destination, Qdrant/Postgres up. Run **twice** without changing flags or model. Compare reports before writing any baseline cell.

## Metric → source mapping

| Metric | Source field / derivation | Notes |
|---|---|---|
| p50 / p95 latency | `TripEvaluation.generation_time_ms` across the run set | Unmeasured until live/replay reports expose it in aggregate |
| LLM calls per trip | count of LLM generations in `tool_trace` / gateway usage | Prefer evaluation row + trace |
| Tokens per trip | `TripEvaluation.token_usage.total_tokens` | Zero is only valid if the row was written with zero calls |
| Cost per trip | tokens × configured $/token from settings/docs — **only if** a documented price table exists; else unmeasured | Never invent a price |
| Duplicate rate | `metrics.duplicate_stop_count` / trips | From eval report |
| Coherence / feasibility | existing pure metrics when wired into the report | Leave unmeasured if not in report |
| Geo / LLM fallback rates | `used_geo_fallback` / fallback flags on evaluation | Count true / N |
| Invalid-trip rate | published trips with critical findings / N | Hard gate target is 0 |
| Persistence failures | failed evaluation or trip writes / N | From logs/runs, not guessed |

## Agreement rule

A cell may move from unmeasured → measured only when:

1. Two run artifacts are named in `baseline_metrics.md`, and
2. The metric agrees within the tolerance documented in `evals/baselines/tolerances.json` when present, or within an explicitly written procedure tolerance in this file, and
3. No secret values are committed.

Otherwise leave **unmeasured**.
