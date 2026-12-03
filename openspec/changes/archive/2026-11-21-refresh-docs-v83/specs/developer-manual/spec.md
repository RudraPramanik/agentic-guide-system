## ADDED Requirements

### Requirement: Manual refresh after post-P7 / v8.3 catch-up
After `docs/context.md` records post-P7 / v8.3 work beyond the last manual marker (P7 + V6.1), the developer manual MUST be refreshed in this change. The index `docs/app/documentation.md` MUST set **Through step** to a marker covering post-P7 / v8.3 (e.g. **post-P7 / v8.3** or equivalent), bump **Last refreshed**, and update the snapshot so it no longer frames v8 modules already ✅ in context as absent. The snapshot MUST use flag-honest language: code that exists behind a default-false flag is described as available behind that flag, not as the production default path. Residual stubs and open gates MUST still match context (evaluation HTTP; `auth/dependencies.py`; deferred V6.2/V6.3; Slice 4 exit unclaimed; ADR-013 stay off; unfinished Slice 8 drills; flags default false). The maintenance refresh log MUST record a catch-up row for this through-step. Through step MUST NOT claim unclaimed exit gates or default-on flags when context says otherwise.

#### Scenario: Index reflects v8.3 catch-up
- **WHEN** a developer opens `docs/app/documentation.md` after this refresh with context showing post-P7 / v8.3
- **THEN** the header shows Through step covering post-P7 / v8.3 and the snapshot mentions flag-gated location / run tracking / engine V2 / canonical / reasoning / stays / media surfaces consistent with context, without claiming those flags are on by default

#### Scenario: Maintenance log records the catch-up
- **WHEN** the refresh is finished
- **THEN** `docs/manual/06-maintenance.md` includes a refresh-log row for the new through-step with trigger noting post-P7 / v8.3 catch-up

#### Scenario: Through-step does not overclaim gates
- **WHEN** context still lists Slice 4 exit unclaimed, ADR-013 stay off, or Slice 8 drills open
- **THEN** the manual does not claim those gates closed or those flags advanced

### Requirement: Module map and wiring include shipped v8.3 artifacts
The module map and imports/wiring pages MUST list as real (not stub) whatever `docs/context.md` marks implemented for v8.3, including at minimum when ✅: `src/location_intelligence/`; `src/planner/runs/`; travel_engine candidate normalizer / findings / V2 scoring-schedule paths; readiness V2 / opening-hours / ingestion report when ✅; canonical trip identity fields when ✅; `src/planner/reasoning/` (with ADR-013 stay-off called out); `src/geo/media/` + places/trips media and stays sibling routes when ✅; golden schema-v2 / offline judge / architecture tests as applicable. Stub callouts MUST remain only for packages still stubbed in context. Flag names and default-off behavior MUST be stated where HTTP is dark or wire fields are absent when the flag is off.

#### Scenario: Junior looks up location intelligence
- **WHEN** a developer opens the module map looking for location resolve / search-area after context marks Slice 3 ✅
- **THEN** they see `location_intelligence` and locations HTTP as real behind `LOCATION_V2_ENABLED` (default false; 404 when off), not as unbuilt

#### Scenario: Junior looks up stays and media
- **WHEN** a developer opens the module map looking for guidebook enrich after context marks Slice 9 ✅
- **THEN** they see lodging/media modules and sibling trip/place routes as real behind their flags (default false), and learn stays are not route stops

#### Scenario: Reasoning stays ship-gated
- **WHEN** a developer looks up `planner/reasoning/` while ADR-013 stay off
- **THEN** the manual marks the code real but ship-gate / flags off, without inventing a shipped multi-agent default

### Requirement: How-to-change recipes cover v8.3 flag paths and sibling APIs
Recipes MUST cover (when context marks them real): enabling/understanding kill-switch flags via `get_settings()` + `.env.example` only; polling `GET /api/v1/planner/runs/{run_id}` when run tracking is on; calling locations HTTP only when `LOCATION_V2_ENABLED` is on; reading stays/media sibling endpoints without treating lodging as stops or folding media into `PlaceOut`; running golden harness `--replay` / offline judge sample without presenting the judge as request-path; pointing at `docs/FE_guide.md` for wire DTOs. Recipes MUST NOT tell juniors to turn production flags on without reading Slice 8 / rollout docs, and MUST NOT invent evaluation HTTP.

#### Scenario: Flag and run-poll recipes exist
- **WHEN** a developer follows how-to-change after this refresh
- **THEN** they find recipes or sections for flag-gated paths and run status polling consistent with context / FE_guide

#### Scenario: Stays are not stops
- **WHEN** a developer reads stays/media guidance
- **THEN** they learn suggested stays are not route stops and media is a sibling read with required attribution

#### Scenario: No invented evaluation HTTP
- **WHEN** a developer reads how-to-change guidance after this refresh
- **THEN** they do not find evaluation list/detail HTTP presented as registered live routes

### Requirement: System architecture documentation covers post-P7 / v8.3
`docs/app/system.md` MUST remain the architecture deep reference and MUST stay factually consistent with the current `docs/context.md` checkpoint (today: post-P7 / v8.3). In addition to the P7/v7 baseline already required, it MUST describe: the flag-gated request flow (legacy generate default; V2 location / engine / validator / canonical / reasoning paths); post-save lodging and media enrich outside `POST /planner/generate`; new packages (`location_intelligence`, `planner/runs`, `planner/reasoning`, `geo/media`, findings/normalizer); HTTP surface summary including locations, runs, stays, and media when context lists them live; and build rollup that points to context for step-level progress. It MUST use flag-honest language (default false; exit gates unclaimed when context says so). It MUST NOT invent stub APIs, duplicate the full Progress table, pin package versions, or copy the v8 blueprint wholesale. Structural update of `system.md` is allowed when light-touch edits would leave material false claims. Link `docs/steps/wandr_blueprint_version8.md` as target plan and `docs/v8.2/` for ADRs/ops without treating either as as-built SSOT over context.

#### Scenario: Reader gets a current v8.3 architecture picture
- **WHEN** a developer or agent opens `docs/app/system.md` after this refresh with context showing post-P7 / v8.3
- **THEN** they see location / runs / engine V2 / canonical / reasoning / post-save stays-media in the architecture overview, with flags default-off honesty, and do not see a P7-only end state presented as complete product default

#### Scenario: Post-save enrich is outside generate
- **WHEN** a reader checks how lodging/media relate to generate
- **THEN** `system.md` states those paths run after the trip exists and not inside the generate SSE ceiling

#### Scenario: Stubs and open gates stay explicit
- **WHEN** a reader looks for evaluation HTTP, ADR-013, Slice 4 exit, or Slice 8 drills
- **THEN** `system.md` marks them consistent with context and does not invent public APIs or closed gates

### Requirement: LLD pattern catalog includes shipped v8.3 patterns
`docs/app/lld.md` MUST add (or clearly mark present) pattern entries for v8.3 behaviors that are real in context: feature-flag dual path (legacy vs V2 with kill-switch); structured `ValidationFinding` / severity (shadow vs enforce); planner run status ownership; sibling media/stays HTTP (not folded into primary place/trip DTOs); offline judge / replay harness separation from the request path. Corrections for older rows that contradict post-P7 / v8.3 context MUST be fixed. Full rewrite of historical step 0.x design essays is NOT required. `lld.md` MUST NOT claim reasoning is the default shipped planner path while ADR-013 stay off.

#### Scenario: Flag dual-path pattern is documented
- **WHEN** a reader checks the pattern catalog after this refresh
- **THEN** they find flag dual-path / kill-switch guidance consistent with context

#### Scenario: Findings and run tracking patterns are present
- **WHEN** a reader looks for validation findings or run status patterns
- **THEN** `lld.md` describes them as present patterns without inventing request-path judge override of critical findings

#### Scenario: Reasoning not oversold
- **WHEN** a reader checks reasoning/critic pattern notes while ADR-013 stay off
- **THEN** the catalog frames them as flag-gated / ship-gated, not as the default architecture

## MODIFIED Requirements

### Requirement: Session entry does not treat finished step prompts as current work
`docs/context.md` MUST remain the session checkpoint and MUST still link to the developer manual (`docs/app/documentation.md` → `docs/manual/`). Its opening read order MUST name `AGENT.md`, `docs/app/system.md`, `docs/blueprint_final.md` for P0–P7, `docs/v2_blueprint.md` for post-P7/v7, and `docs/steps/wandr_blueprint_version8.md` for the v8.3 target plan. It MUST include a short map that labels `docs/steps/step*.md` as history. It MUST NOT instruct the reader to open a `docs/steps/step*.md` file as the current build step, and MUST NOT treat the v8 blueprint as as-built truth over context. The manual index `docs/app/documentation.md` MUST describe `docs/steps/` historical build prompts separately from the v8.3 target blueprint, and MUST keep `docs/context.md` as the place for what is done and what is next.

#### Scenario: Agent starts a session
- **WHEN** a reader follows the opening of `docs/context.md`
- **THEN** they are sent to the checkpoint, guardrails, architecture, the two shipped blueprints, and the v8.3 target plan, and the step prompts are labeled history

#### Scenario: Junior opens the manual index
- **WHEN** a reader opens the “what this manual does not replace” table in `docs/app/documentation.md`
- **THEN** finished `docs/steps/step*.md` prompts are historical, the v8.3 blueprint is named as target plan (not as-built), and `docs/context.md` remains the place for what is done and what is next

### Requirement: Architecture and notes docs light-touch after catch-up
`docs/app/lld.md` MAY receive additive v8.3 pattern entries per **LLD pattern catalog includes shipped v8.3 patterns**; older contradictory claims MUST be corrected. Stale planning notes in `docs/next_version.md` that claim `token_usage` is absent from `TravelState` MUST be corrected or clearly marked historical if still present. `docs/app/system.md` accuracy for the current checkpoint is governed by **System architecture documentation covers post-P7 / v8.3**. `docs/context.md` MUST not overstate Langfuse wrapping or flag enablement if code/gates have not landed those claims.

#### Scenario: context and notes match shipped observability
- **WHEN** a reader checks context / next_version notes after this change completes
- **THEN** they are not told that `token_usage` is missing from `TravelState`, and Langfuse generate lifecycle claims match the code

#### Scenario: lld status framing matches context
- **WHEN** a reader checks pattern-catalog / architecture notes in `lld.md` after the catch-up
- **THEN** those rows do not contradict post-P7 / v8.3 ✅ rows in context; evaluation HTTP may still be noted as stub; reasoning remains ship-gated while ADR-013 stay off

#### Scenario: system/lld status framing matches context
- **WHEN** a reader checks planner/trips/observability summaries after the catch-up
- **THEN** those rows do not contradict post-P7 / v8.3 ✅ rows in context; evaluation HTTP may still be noted as stub; flags default false and open gates remain explicit

#### Scenario: system.md follows the current-architecture rule
- **WHEN** a reader checks `docs/app/system.md` after this change
- **THEN** it satisfies **System architecture documentation covers post-P7 / v8.3** rather than stopping at a P7 + V6.1-only picture
