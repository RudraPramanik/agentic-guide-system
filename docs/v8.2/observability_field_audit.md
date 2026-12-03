# Observability field audit (Slice 8.1 / task 3.1)

Audit date: 2026-11-19. Code paths only — no invented series.

## Parent generation trace (`start_generation_trace` / `end_generation_trace`)

Source: `src/planner/service.py` (start ~296, end ~372), facade `src/core/observability/tracing.py`.

| Field (blueprint §14 / 8.1) | Present today? | Where |
|---|---|---|
| `destination_id` | yes | start + end metadata |
| `session_id` | partial | end metadata; also Langfuse `session_id` arg on start |
| `user_id` | yes (when authed) | start `user_id` arg |
| `run_id` | **no** | gap |
| flags in effect | **no** | gap |
| location strategy | **no** | gap |
| routing mode | **no** | gap |
| validator finding codes | **no** on parent metadata | findings appear in structlog `validator_v2_findings` only |
| model / provider | partial | LLM generation observations when keys set; not on parent metadata |
| fallback reason | **no** on parent | gap |
| prompt / rubric versions | **no** | gap |
| token totals | partial | evaluation row + generation observations; not parent metadata |
| retry count | partial | `TripEvaluation.llm_retry_count` |
| terminal status / outcome | partial | `end_generation_trace(outcome=...)` via `_trace_outcome` |

## `TripEvaluation` persistence

Source: `src/evaluation/models.py`, `record_evaluation`.

| Field | Present? |
|---|---|
| token_usage | yes |
| llm_model | yes |
| llm_retry_count | yes |
| tool_trace | yes |
| validation_passed / warnings | yes |
| used_geo_fallback / used_osrm_fallback | yes |
| abort_triggered | yes |
| generation_time_ms | yes |
| readiness_score | yes |
| run_id | **no** column |
| flags in effect | **no** column |

## Planner runs

When `RUN_TRACKING_ENABLED`, runs carry lifecycle status. Duplicate-persist attempts are not yet a first-class counter on the evaluation report — panel must stay **unavailable** until instrumented.

## Dashboard implication

| 8.1 panel | Status |
|---|---|
| tokens / cost proxies | available from evaluation when keys/rows exist; cost stays unavailable until price×tokens measured |
| abort rate | derivable from `abort_triggered` / run terminal status |
| validator findings by code | **unavailable** on traces until parent metadata or eval JSON stores codes |
| location ambiguity / search-area mismatch | **unavailable** until location strategy fields land |
| duplicate rate | fixtures-only metric present on eval report; live panel pending |
| duplicate-persist attempts | **unavailable** |
| p50/p95 | **unavailable** until aggregate job over `generation_time_ms` |
| replan rate | **unavailable** until counted from tool_trace names |

## 3.2 / 3.5 status (2026-11-19)

- Code: `_generation_trace_metadata` on `end_generation_trace` in `src/planner/service.py`.
- Unit: `tests/planner/test_tracing_failsoft.py` asserts flags/terminal/session fields; NoOp path still completes.
- Live: Darjeeling `--record` / `--replay` generate path runs with Langfuse keys configured in the operator env; parent traces receive the new metadata when the SDK is active. Panel population in the Langfuse UI is operator-verified against keys `flags_in_effect`, `routing_mode`, `terminal_status`.
