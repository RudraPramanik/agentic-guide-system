# Slice 8 close-out inventory (task 1.2)

Recorded 2026-12-02 from the code, for the PR description. No soft-fallback code was added or removed (task 1.3): every mapped reason has an emitter, and the emitters below are the ones `build_run_context` is supposed to record.

## Warning codes that are soft fallbacks

| Emitter | Code on `TravelState["warnings"]` | Run-context reason |
|---|---|---|
| `parse_preferences` | `preferences_defaults_used` | `preferences_defaults` |
| `write_narrative` | `narrative_template_used` | `narrative_template` |
| agent node | `agent_no_tool_call_default_used` | `agent_default_tool` |

## State flags that are soft fallbacks

| Emitter | Flag | Run-context reason |
|---|---|---|
| `search_places` | `used_geo_fallback` | `geo_fallback` |
| `build_route` | `used_osrm_fallback` | `osrm_fallback` |
| `PlannerService` from the gateway ledger | `llm_fallback_used` | `llm_fallback` |

## Emitted, and deliberately not a soft-fallback reason

These are real warnings. They are not itinerary degradations of the kind `src/core/soft_fallbacks.py` records, so they stay out of `soft_fallbacks`.

- `record_evaluation`: `evaluation_write_failed`
- orchestration stuck-detector: `phase_stuck_forced_search`, `phase_stuck_discover_no_pois`, `phase_stuck_auto_advance`, `phase_stuck_forced_schedule`, `phase_stuck_plan_no_schedule`, `phase_stuck_replan_accept_partial`, `phase_stuck_replan_abort`, `phase_stuck_wrap_up_force_complete`
- agent node: `agent_forced_tool`, `agent_nudged`

## `token_usage` keys

`merge_token_usage` writes `prompt_tokens`, `completion_tokens`, `total_tokens`, and `call_count`. `call_count` is already present. Nothing to add.
