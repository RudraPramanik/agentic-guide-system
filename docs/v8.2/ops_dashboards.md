# Ops dashboards (Slice 8.1)

Definitions live in `src/evaluation/panels.py`; this table is checked against them by `tests/evaluation/test_panels.py`, so a panel cannot be added, renamed or re-sourced in one place only.

Every panel reads persisted `trip_evaluations` rows, not raw state. Fields marked `run_context.*` are the JSONB column written by the same builder that feeds the Langfuse parent trace metadata (`src/evaluation/run_context.py`), so the two cannot disagree. A panel computed over a partition where its source does not apply shows **not applicable**, never zero. A panel whose source is missing stays marked unavailable with no placeholder series.

Rows written before the `run_context` column existed have `run_context = NULL`. They keep their old values but are not trusted for run-context or duration panels.

| Panel | Source field | Applies to |
|---|---|---|
| Generate terminal outcome | `run_context.terminal_status` | rows with a run context |
| Flags in effect | `run_context.flags_in_effect` | rows with a run context |
| Routing mode | `run_context.routing_mode` | rows with a run context |
| Tokens per trip | `token_usage.total_tokens` | rows where the gateway made at least one call (call_count > 0) |
| Abort rate | `abort_triggered` | every row |
| p50 / p95 latency | `generation_time_ms` | rows with a run context (measured duration); others are excluded and the excluded count is shown |
| Cost per trip | `llm_cost_estimate (price basis in run_context.price_basis)` | priced rows whose usage was reported; unpriced rows are excluded and counted |
| Routing (OSRM) fallback rate | `used_osrm_fallback` | rows whose routing mode calls OSRM (osrm, hybrid); not applicable under haversine |
| Geo fallback rate | `used_geo_fallback` | every row |
| Validator findings by code | `run_context.validator_finding_codes` | rows that recorded at least one finding; otherwise not applicable |
| Soft fallback reasons | `run_context.soft_fallbacks` | rows that recorded at least one soft fallback; otherwise not applicable |
| Location ambiguity / search-area mismatch | `none persisted` | unavailable |
| Replan rate | `none aggregated (tool_trace export not built)` | unavailable |
| Duplicate-persist attempts | `no counter exists` | unavailable |

## Not from evaluation rows

- Duplicate stops (fixtures gate): eval report `metrics.duplicate_stop_count`, available on fixtures-only runs.
- Langfuse: filter parent traces by the same metadata keys when Langfuse keys are configured. Empty keys mean NoOp and no dashboard traffic.

## Cost

Cost per trip is computed at write time from operator-set prices (`LLM_PRICE_INPUT_PER_MILLION`, `LLM_PRICE_OUTPUT_PER_MILLION`, unit is operator-defined). With no prices, or when the provider reported no usage, the row stores NULL and the panel excludes it. A generation is never recorded as free because its cost is unknown. The price basis is stored with the row, so a later price change does not rewrite history.

## Panel check

```
python scripts/check_dashboards.py [--limit N]
```

Reads the newest rows read-only and fails (exit 1) when an available panel returns an empty series for rows that should populate it. Exit 2 means there were no rows: an empty database proves nothing and is not a pass. Run it after at least one real generation on a migrated database.
