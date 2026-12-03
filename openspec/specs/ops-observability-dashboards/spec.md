# ops-observability-dashboards Specification

## Purpose

Requires operator-visible dashboards and queries for Slice 8.1 metrics, populated only from real Langfuse traces and evaluation or run persistence — never from invented sample series.

## Requirements

### Requirement: Dashboard metrics come from persisted signals
The Slice 8.1 dashboard set MUST cover location resolution and ambiguity rate, search-area mismatch, duplicate rate, validator findings by code, replan rate, abort rate, generate p50 and p95 latency, tokens and cost per trip, geo and LLM fallback rates, and duplicate-persist attempts. Each panel MUST name its source field (trace metadata, `TripEvaluation`, or planner run row). A panel whose source field is absent MUST be marked unavailable until instrumentation lands; it MUST NOT be filled with placeholder series.

#### Scenario: Missing source stays unavailable
- **WHEN** duplicate-persist attempts are not yet recorded on runs or evaluations
- **THEN** that panel is labeled unavailable and does not show fabricated counts

#### Scenario: Present finding codes populate the findings panel
- **WHEN** evaluation rows include validator finding codes and tracing is active
- **THEN** the findings-by-code panel shows those codes from the persisted rows

### Requirement: Trace metadata carries rollout identity when tracing is active
When Langfuse keys are configured, each generation parent trace MUST include `run_id` when a run exists, the flags in effect for that request, location strategy when location V2 ran, routing mode, validator finding codes (possibly empty), model and provider identity with fallback reason when a fallback occurred, token totals, retry count, and terminal status. When keys are empty, behavior MUST remain the NoOp path with no network calls.

#### Scenario: Active trace includes terminal status and flags
- **WHEN** a generate completes with tracing keys set and run tracking on
- **THEN** the parent trace metadata includes terminal status and the flags that were in effect

#### Scenario: Empty keys stay NoOp
- **WHEN** Langfuse keys are empty
- **THEN** no dashboard-oriented network call is made and generate completes as today
