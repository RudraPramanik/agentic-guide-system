# Resilience drill log (Slice 8.3)

Pass = named fallback **observed**. Code inspection alone is not a pass. A simulated CI pass with no operator artifact does not mark a live row passed. Gradual rollout is blocked while a required live row is pending or failed.

No explicit cancel route exists. Client abort is the cancel signal.

Planner cache fingerprint (2026-12-03): `build_planner_cache_key` includes a flag fingerprint for `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, and `CANONICAL_TRIP_V2_ENABLED`. All-off keys stay byte-identical to the pre-fingerprint material. The shared-cache flag-mismatch gap is **closed**. Those four flags remain off for other reasons (unmeasured cells, Slice 4 unclaimed, drills). An on-then-off drill with an isolated cache still proves flag logic; shared-cache cross-serve is covered by `tests/planner/test_planner_cache.py`.

Operator runs go through `scripts/run_drills.py`. That runner labels the artifact `form: live`. The suite is fault injection (closed local port, or a stand-in for `litellm.acompletion` on the disconnect drills). It is not a killed production Qdrant, OSRM, or Nominatim process. The catalog below uses that runner definition of live.

## Catalog

| Drill | Required before | Status | Date | Operator | Outcome |
|---|---|---|---|---|---|
| Flag rollback: all V2 flags default off (legacy generate) | gradual for any V2 flag | **pass** | 2026-11-19 | apply agent | Darjeeling `--replay` ×2 exit 0 with all V2 flags at settings defaults (`false`). Runs `20261118T202936Z-6fad596`, `20261118T203119Z-6fad596`. Historical. A 2026-12-02 re-record is a separate replay task. |
| Flag rollback: individual V2 enable then disable | gradual per flag | **pass** (live, flag logic only) | 2026-12-02 | niloy | `evals/drills/resilience-20261202T180105Z.json` (`form: live`, outcome pass). Assertions `test_flag_on_then_off_returns_the_flag_off_baseline_plan` for `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`. Isolated cache. Shared-cache cross-serve closed separately by the 2026-12-03 fingerprint (unit proof). |
| Alembic upgrade → downgrade → upgrade (disposable DB) | migration-dependent stage | **pass** (live) | 2026-12-02 | niloy | Database `wandr_drill`. `upgrade head`, `downgrade -1`, `upgrade head`, `current` all exit 0. Head `a7d3c9e1b254`. `.env` not read or written by the runner. |
| Qdrant unavailable | gradual retrieval-dependent | **pass** (live) | 2026-12-02 | niloy | Same artifact. `test_qdrant_outage_falls_back_to_the_geo_search` passed (`geo_fallback`, run degraded). Closed local port; embedding stand-in. |
| OSRM unavailable | gradual hybrid/osrm routing | **pass** (live) | 2026-12-02 | niloy | Same artifact. `test_osrm_outage_uses_the_routing_fallback` passed (`osrm_fallback`, `used_osrm_fallback`). Closed local port. |
| Nominatim unavailable | gradual location V2 | **pass** (live) | 2026-12-02 | niloy | Same artifact. Known destination served from the database; unknown query 404 `nominatim_geocode_failed`; generation for a known destination not blocked; unconfirmable anchor 422. |
| LLM unavailable | gradual generate | **pass** (live) | 2026-12-02 | niloy | Same artifact. `test_llm_outage_ends_terminal_with_named_soft_fallbacks` passed (`preferences_defaults`, `agent_default_tool`, cost null). Fallback chain cleared for the drill so a developer `.env` cannot answer the outage. |
| SSE disconnect + reconnect via run status | gradual generate | **pass** (live) | 2026-12-02 | niloy | Same artifact. Disconnect writes one cancelled row, `failure_code=client_disconnect`, no trip. Reconnect with the same key creates no second trip. Completed-run reconnect returns the existing trip. `RUN_TRACKING_ENABLED` on for that process only. |
| Client-abort cancel | gradual generate | **pass** (live) | 2026-12-02 | niloy | Same artifact. `test_cancel_stops_provider_spend_after_the_call_in_flight`: token usage stays at the one call that finished (`call_count` 1). No cancel route. |

## Procedure — SSE disconnect (API drill passed 2026-12-02)

The passing drill is the resilience suite, not a browser session. It hits the real router with `RUN_TRACKING_ENABLED=true` on the drill process, aborts while the second provider call is in flight, and reads the run row. Observed: `status=cancelled`, `failure_code=client_disconnect`, `trip_id` null, recorded tokens stop at the finished call. No LangGraph resume and no cancel route.

A compose-page DevTools cut was not repeated in this session. The catalog row cites the API artifact above.

## Entries

### 2026-12-03 — Planner cache fingerprint

- Change: `v83-slice-8-planner-cache-fingerprint`. Flag fingerprint on the generate cache key for the four V2 itinerary flags; empty when all off.
- Proof: `tests/planner/test_planner_cache.py` (legacy all-off snapshot; travel-engine on entry misses flag-off get) + `tests/architecture/test_planner_cache_flag_guard.py`.
- Existing live on→off artifact `evals/drills/resilience-20261202T180105Z.json` still stands for flag logic. Shared-cache gap recorded closed. No flags advanced.

### 2026-12-02 — Operator suite, pass

- Command: `python scripts/run_drills.py --database-url <disposable wandr_drill> --operator niloy`. `ENVIRONMENT` was not `production`. `.env` digest unchanged (`env_file_unchanged: true`).
- Pytest: 18 passed in 186.37s. Exit 0.
- Artifact: `evals/drills/resilience-20261202T180105Z.json`. Git sha `6fad596717610e231a041758dc3abedae8c0283c`.
- Result: **pass** for the catalog rows that name this file.

### 2026-12-02 — Operator suite, fail (superseded)

- Artifact: `evals/drills/resilience-20261202T175539Z.json`. Outcome fail. 17 passed, 1 failed.
- `test_llm_outage_ends_terminal_with_named_soft_fallbacks` saw only `llm_fallback`. A fallback model from the developer environment answered after the primary base was closed, so `preferences_defaults` was absent.
- Not a pass. The drill baseline now sets `LLM_FALLBACK_MODELS` to an empty list. The pass artifact above is the re-run.

### 2026-12-02 — Operator suite, fail (setup)

- Artifact: `evals/drills/resilience-20261202T175309Z.json`. Outcome fail.
- Pytest derived database `wandr_drill_test` did not exist (`InvalidCatalogNameError`). Not a named-fallback miss and not a pass. The re-run created that database first.

### 2026-12-02 — Alembic disposable DB

- Database name `wandr_drill` (disposable suffix). Not production.
- `python -m alembic upgrade head` exit 0; `downgrade -1` exit 0; `upgrade head` exit 0; `current` exit 0.
- Observed head: `a7d3c9e1b254`.
- Result: **pass**

### 2026-11-19 — Alembic disposable DB

- Procedure: point `DATABASE_URL` at `wandr_test`; `python -m alembic downgrade -1`; `python -m alembic upgrade head`; `python -m alembic current`.
- Observed: downgrade `e1b4f5a67c83 → d0a3e4f56b72`, upgrade back to the head of that day.
- Result: **pass** (historical; head has since moved)

### 2026-11-19 — Legacy path (flags off) via replay

- Procedure: `python scripts/run_evals.py --destination darjeeling --replay` twice after `--record`.
- Observed: both exit 0, `pass_rate=1.00`, no V2 flags enabled.
- Result: **pass** for default-off legacy generate on that date. The 2026-12-02 re-record is tracked on the replay task, not on this row.
