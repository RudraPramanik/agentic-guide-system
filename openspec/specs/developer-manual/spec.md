## Purpose

Junior-oriented developer manual (`docs/app/documentation.md` → `docs/manual/`) covering layers, module map, wiring, change recipes, and refresh cadence.

## Requirements

### Requirement: Developer manual entry index
The project SHALL provide a junior-oriented developer manual whose entry point is `docs/app/documentation.md`. The index MUST state purpose (developer orientation, not traveler product docs), last-refreshed date, “through step” marker, recommended read order, and a table of contents linking to pages under `docs/manual/`.

#### Scenario: Junior opens the index
- **WHEN** a developer opens `docs/app/documentation.md`
- **THEN** they see what the manual is for, how far it covers (step id), and links to orientation, layers, module map, imports/wiring, how-to-change, and maintenance pages

### Requirement: Layer and AI boundary explanation
The manual MUST explain the backend layering (Router → Service → Repository; `geo/` gateways; `core/llm` as sole LLM entry; deterministic vs LLM responsibilities) and why those boundaries exist, linking to `AGENT.md` for hard rules without copying them wholesale.

#### Scenario: Junior asks where LLM calls go
- **WHEN** a developer reads the layers page looking for AI/LLM usage
- **THEN** they learn that LLM calls go only through `src/core/llm/client.py` and that place IDs / coordinates / times must not come from free-form LLM output

### Requirement: Module map with real vs stub
The manual MUST include a module/package map keyed to the repository layout, listing key files and responsibilities for implemented modules through the current “through step” marker, and MUST mark stub-only packages so juniors do not assume public APIs exist. After the P6 catch-up refresh, the through-step marker MUST be at least P6.5 when context records P6 complete, and MUST treat geo gateways, destinations/places HTTP, readiness (including live `search_available`), P3 search/enrich/index, CORS, full `travel_engine/*`, planner routing provider, full P5 tools + orchestration + graph + PlannerService SSE bridge + P5 verification artifacts, and full P6 trips HTTP + planner SSE generate + cache backends + polylines + P6 verification artifacts as real (when ✅ in context). Stub callouts MUST match `docs/context.md` (P7 trip edit/replan HTTP; evaluation HTTP; `auth/dependencies.py`; any still-deferred clarification evaluation).

#### Scenario: Stub packages are explicit
- **WHEN** a developer looks up P7 trip edit/replan or evaluation HTTP while those remain unbuilt
- **THEN** the manual states they are not implemented / not registered without inventing public APIs

#### Scenario: Real geo modules are listed
- **WHEN** the “through step” is at least P2.2
- **THEN** `src/geo/geocoder.py` and `src/geo/overpass.py` appear as real gateways with their public entry points (`geocode`, `fetch_pois`)

#### Scenario: P2 verification modules are listed as real
- **WHEN** the “through step” is at least P2.10
- **THEN** `src/geo/osrm.py`, destinations/places routers and readiness, P2 pytest packages, and `scripts/test_p2_smoke.py` appear as real

#### Scenario: P3 and P4 modules are listed as real
- **WHEN** the “through step” is at least P4.10
- **THEN** `src/search/*`, enrich/index scripts, `src/travel_engine/*`, `OsrmRoutingProvider`, and `scripts/test_p4_smoke.py` appear as real

#### Scenario: P5 planner modules are listed as real
- **WHEN** the “through step” is at least P5.14 (and context marks those steps ✅)
- **THEN** planner tools/orchestration/graph nodes/builder, evaluation generation persist, PlannerService bridge, tool-loop tests, and `scripts/test_agent.py` appear as real

#### Scenario: P6 persistence and SSE modules are listed as real
- **WHEN** the “through step” is at least P6.5 (and context marks those steps ✅)
- **THEN** trips HTTP CRUD/GeoJSON/claim, `POST /api/v1/planner/generate`, cache backends, rate-limiter Redis/InMemory selection, route polylines, and `scripts/test_p6_smoke.py` appear as real

### Requirement: Manual refresh after P2 phase completion
After P2.9 and P2.10 are recorded complete in `docs/context.md`, the developer manual MUST be refreshed in the same docs-sync change (or immediately after). The index `docs/app/documentation.md` MUST set **Through step** to at least **P2.10**, bump **Last refreshed**, and update the snapshot so it no longer claims P2 pytest or `scripts/test_p2_smoke.py` are unbuilt. The maintenance refresh log MUST record a phase-complete row for P2.

#### Scenario: Index reflects P2 complete
- **WHEN** a developer opens `docs/app/documentation.md` after this refresh
- **THEN** the header shows Through step ≥ P2.10 and the snapshot lists P2 pytest packages and the P2 smoke script as present, with next product work described as P3+ (not “build 2.9/2.10”)

#### Scenario: Maintenance log records the phase end
- **WHEN** the refresh is finished
- **THEN** `docs/manual/06-maintenance.md` includes a refresh-log row for Through step P2.10 (or equivalent) with trigger “P2 phase complete”

### Requirement: Manual refresh after P3 and P4 phase completion

After P3 and P4 are recorded complete in `docs/context.md` (next step P5.1), the developer manual MUST be refreshed before P5 implementation begins (or in the same docs-sync change that closes the gap). The index `docs/app/documentation.md` MUST set **Through step** to at least **P4.10**, bump **Last refreshed**, and update the snapshot so it no longer claims `search/`, `travel_engine/`, P3 enrich/index, CORS, `OsrmRoutingProvider`, or `scripts/test_p4_smoke.py` are unbuilt. The maintenance refresh log MUST record a phase-complete (or deferred catch-up) row covering through P4.10.

#### Scenario: Index reflects P4 complete

- **WHEN** a developer opens `docs/app/documentation.md` after this refresh
- **THEN** the header shows Through step ≥ P4.10 and the snapshot lists P3 search/enrich/index and P4 travel_engine + verification artifacts as present, with next product work described as P5.1 (not “build P3/P4”)

#### Scenario: Maintenance log records the catch-up

- **WHEN** the refresh is finished
- **THEN** `docs/manual/06-maintenance.md` includes a refresh-log row for Through step P4.10 (or equivalent) with trigger noting P3+P4 phase catch-up (or P4 phase complete)

### Requirement: Manual refresh after P5 phase completion

After P5 is recorded complete in `docs/context.md` (Progress 5.1–5.14 ✅, next step P6.1), the developer manual MUST be refreshed in the same docs-sync change (or immediately after). The index `docs/app/documentation.md` MUST set **Through step** to at least **P5.14**, bump **Last refreshed**, and update the snapshot so it no longer claims planner LangGraph nodes, tool bodies, orchestration, compiled graph, evaluation generation persist, `PlannerService` SSE bridge, `tests/planner/test_tool_loop.py`, or `scripts/test_agent.py` are unbuilt (when those rows are ✅ in context). The maintenance refresh log MUST record a phase-complete (or deferred catch-up) row covering through P5.14. If context has not yet marked 5.12–5.14 ✅, Through step MUST NOT exceed the highest validated P5 step in context.

#### Scenario: Index reflects P5 complete

- **WHEN** a developer opens `docs/app/documentation.md` after this refresh with context showing P5.14 done
- **THEN** the header shows Through step ≥ P5.14 and the snapshot lists P5 planner graph/tools/service bridge + verification artifacts as present, with next product work described as P6.1 (not “build P5”)

#### Scenario: Maintenance log records the catch-up

- **WHEN** the refresh is finished for P5.14
- **THEN** `docs/manual/06-maintenance.md` includes a refresh-log row for Through step P5.14 (or equivalent) with trigger noting P5 phase complete (or P5 catch-up)

#### Scenario: Through-step does not overshoot context

- **WHEN** `docs/context.md` still lists Next as P5.12 (or any incomplete P5 step)
- **THEN** the manual Through step stays ≤ the highest ✅ P5 step and does not claim unfinished service/smoke modules as shipped

### Requirement: Module map and wiring include P2 verification artifacts
The module map and imports/wiring pages MUST list as real (not stub): `tests/geo/`, `tests/destinations/`, `tests/places/`, `tests/scripts/`, `scripts/test_p2_smoke.py`, and the seed pipeline helper `seed_destination_into` alongside existing `seed_places` / `seed_destination`. Stub callouts MUST remain only for packages still stubbed in `docs/context.md` (planner, search, travel_engine, trips/evaluation except models, `auth/dependencies.py`).

#### Scenario: Junior looks up P2 tests
- **WHEN** a developer opens the module map looking for P2 tests
- **THEN** they see the geo/destinations/places/scripts test packages and the P2 smoke script marked as real, not “lands in 2.9–2.10”

### Requirement: Module map and wiring include P3 and P4 artifacts

The module map and imports/wiring pages MUST list as real (not stub): `src/search/*` (client, embeddings, places_index), place enrich path + `enriched_tags`, `scripts/enrich_places.py` / `scripts/index_places.py`, CORS middleware + `CORS_ALLOWED_ORIGINS`, all `src/travel_engine/*` modules through `trip_validator`, `src/planner/routing_provider.py`, `src/planner/tools/schemas.py` (`ToolResult`), `src/planner/tools/registry.py` (`execute_tool` envelope), `tests/travel_engine/` / `tests/planner/` / `tests/search/` as applicable, and `scripts/test_p4_smoke.py`. Stub callouts MUST remain only for packages still stubbed in `docs/context.md` (planner LangGraph / tool bodies, trips/evaluation except models, `auth/dependencies.py`).

#### Scenario: Junior looks up travel_engine

- **WHEN** a developer opens the module map looking for `travel_engine/`
- **THEN** they see the P4 pure-Python modules marked as real with no I/O claim, not as “stubs (later)”

#### Scenario: Junior looks up planner package

- **WHEN** a developer opens the module map looking for `planner/`
- **THEN** they see routing provider + tools envelope as real, and LangGraph / tool bodies explicitly stubbed pending P5

### Requirement: Module map and wiring include P5 planner artifacts

The module map and imports/wiring pages MUST list as real (not stub) whatever `docs/context.md` marks implemented for P5, including at minimum when ✅: `AgentPhase` / `PHASE_TOOLS` / 12-tool registry + phase-gated `execute_tool`, tool bodies, `apply_tool_result` / `maybe_transition_phase` / stuck-detector orchestration, `TravelState`, `build_agent_messages`, graph nodes (`parse_preferences`, `agent`, `tool_executor`, `write_narrative`, `record_evaluation`), `build_planner_graph` / `get_compiled_graph`, evaluation repository/service for generation persist, and (when ✅) `PlannerService.generate` SSE bridge, `tests/planner/test_tool_loop.py`, `scripts/test_agent.py`. Stub callouts MUST remain only for packages still stubbed in `docs/context.md` (trips CRUD HTTP, planner HTTP `/planner/generate`, `auth/dependencies.py`, and any deferred clarification-path evaluation note).

#### Scenario: Junior looks up planner graph

- **WHEN** a developer opens the module map looking for `planner/graph/`
- **THEN** they see state, messages, nodes, and builder marked as real (when context says so), not as “stubs (later)”

#### Scenario: Junior looks up PlannerService

- **WHEN** a developer opens the module map looking for `planner/service.py` after context marks 5.12 ✅
- **THEN** they see the SSE bridge / `generate` path as real, and FastAPI `/planner/generate` still called out as not registered (P6)

### Requirement: How-to-change recipes stay formula-true on readiness
Recipes that mention destination readiness after seed MUST distinguish Overpass/seed volume (`place_count >= 50`) from unenriched limited-band scoring (`place_count >= 100` preferred; `>= 88` minimum for score ≥ 0.35). They MUST NOT imply that `place_count >= 50` alone yields `tier=limited`.

#### Scenario: Seed recipe mentions readiness band
- **WHEN** a developer follows the seed / readiness recipe
- **THEN** they are told volume ≥50 is not sufficient for limited-band claims and to use a larger radius (e.g. `--radius 50`) when they need ~100+ places for `tier=limited`

### Requirement: How-to-change recipes cover P3/P4 verification paths

Recipes MUST mention running `python scripts/test_p4_smoke.py` and `python -m pytest tests/` (including travel_engine / planner / search packages) where appropriate. Readiness recipes MUST note that `search_available` reflects live Qdrant availability (`is_qdrant_available`) after P3.6, while preserving the existing formula-true place_count floors for sparse vs limited-band scoring.

#### Scenario: Smoke recipe after P4

- **WHEN** a developer follows verification recipes after the refresh
- **THEN** they are directed to the P4 smoke script and pytest packages consistent with `docs/context.md`, not only P2 smoke

#### Scenario: Readiness search_available is live

- **WHEN** a developer reads readiness language in the manual
- **THEN** they learn `search_available` is the live Qdrant flag, not permanently False as in the P2-era snapshot

### Requirement: How-to-change recipes cover P5 verification paths

Recipes MUST mention running `python scripts/test_agent.py` (when context marks 5.14 ✅) and `python -m pytest tests/planner` (including tool-loop tests) where appropriate. Recipes MUST NOT tell juniors to call `POST /api/v1/planner/generate` as a live endpoint until context lists it under Live endpoints.

#### Scenario: Smoke recipe after P5

- **WHEN** a developer follows verification recipes after the P5 refresh
- **THEN** they are directed to the agent smoke script and planner pytest packages consistent with `docs/context.md`, not only P4 smoke

#### Scenario: No invented planner HTTP

- **WHEN** a developer reads how-to-change or live-endpoint guidance after P5
- **THEN** they do not find `/api/v1/planner/generate` presented as a registered live route

### Requirement: Architecture docs light-touch after P5

`docs/app/system.md` and `docs/app/lld.md` MUST NOT retain factual claims that contradict post-P5 `docs/context.md` (e.g. “planner LangGraph / tool bodies still in P5”, pattern catalog cells still implying phase-gated tool loop is unbuilt). Corrections MUST be minimal status/framing fixes — not architecture rewrites. Residual stubs (trips HTTP, planner HTTP) MAY remain called out as future work.

#### Scenario: system.md planner row matches reality

- **WHEN** a reader checks the `src/planner/` summary in `system.md` after P5 is complete in context
- **THEN** the row no longer claims LangGraph / tool bodies are only future P5 work; SSE HTTP may still be noted as P6

#### Scenario: lld.md pattern table marks shipped P5 patterns

- **WHEN** a reader checks the pattern catalog in `lld.md` for Tool Registry / Phase-Gated Tool Loop / Bookend Nodes after P5 complete
- **THEN** those rows are framed as shipped (or present), not as upcoming P5-only work

### Requirement: Manual refresh after P6 phase completion

After P6 is recorded complete in `docs/context.md` (Progress 6.0–6.5 ✅, next step P7.1), the developer manual MUST be refreshed in the same docs-sync change (or immediately after). The index `docs/app/documentation.md` MUST set **Through step** to at least **P6.5**, bump **Last refreshed**, and update the snapshot so it no longer claims trips HTTP CRUD/GeoJSON/claim, `POST /api/v1/planner/generate`, route polylines, Redis/InMemory rate limiter + planner cache backends, or `scripts/test_p6_smoke.py` are unbuilt (when those rows are ✅ in context). The refresh MUST also clear any residual “next = P5.12 / planner HTTP later” framing left from the P5.11 marker. The maintenance refresh log MUST record a phase-complete (or deferred catch-up) row covering through P6.5. If context has not yet marked all P6 steps ✅, Through step MUST NOT exceed the highest validated P6 (or residual P5) step in context.

#### Scenario: Index reflects P6 complete

- **WHEN** a developer opens `docs/app/documentation.md` after this refresh with context showing P6.5 done
- **THEN** the header shows Through step ≥ P6.5 and the snapshot lists planner SSE generate, trips HTTP + GeoJSON/claim, cache backends, and P6 verification artifacts as present, with next product work described as P7.1 (not “build P6”)

#### Scenario: Maintenance log records the catch-up

- **WHEN** the refresh is finished for P6.5
- **THEN** `docs/manual/06-maintenance.md` includes a refresh-log row for Through step P6.5 (or equivalent) with trigger noting P6 phase complete (or P5+P6 catch-up)

#### Scenario: Through-step does not overshoot context

- **WHEN** `docs/context.md` still lists an incomplete P6 step as Next
- **THEN** the manual Through step stays ≤ the highest ✅ step and does not claim unfinished modules as shipped

### Requirement: Module map and wiring include P6 artifacts

The module map and imports/wiring pages MUST list as real (not stub) whatever `docs/context.md` marks implemented for P6, including at minimum when ✅: `route_polyline` / schedule polylines, `trips` exceptions/schemas/repo/service (`save_from_state`, ownership, claim), trips HTTP CRUD + GeoJSON + claim router, planner schemas + SSE `/generate` (floor 409, terminal buffer → persist, proxy headers), `CacheBackend` + `InMemoryCacheBackend` / `RedisCacheBackend` + `get_cache_backend()`, Redis/InMemory rate limiter selection on `REDIS_URL`, planner MVP cache helpers, `tests/trips/` / cache/rate-limit/SSE tests as applicable, and `scripts/test_p6_smoke.py`. Residual P5 gaps still marked stub in the manual (PlannerService bridge, tool-loop tests, agent smoke) MUST be marked real when context says ✅. Stub callouts MUST remain only for packages still stubbed in `docs/context.md` (P7 trip edit/replan HTTP, evaluation HTTP, `auth/dependencies.py`, and any deferred clarification-path evaluation note).

#### Scenario: Junior looks up trips HTTP

- **WHEN** a developer opens the module map looking for `trips/router.py` after context marks 6.3 ✅
- **THEN** they see list/get/delete/geojson/claim as real with ownership/auth notes, not as “HTTP stubs”

#### Scenario: Junior looks up planner generate

- **WHEN** a developer opens the module map looking for `planner/router.py` after context marks 6.2 ✅
- **THEN** they see `POST /api/v1/planner/generate` SSE as real (registered), not as “lands in P6”

#### Scenario: Junior looks up cache backends

- **WHEN** a developer opens the module map looking for `core/cache/backends.py` after context marks 6.4 ✅
- **THEN** they see `CacheBackend` + Redis/InMemory implementations and rate-limiter backend selection as real

### Requirement: How-to-change recipes cover P6 verification and SSE paths

Recipes MUST mention running `python scripts/test_p6_smoke.py` (when context marks 6.5 ✅) and relevant pytest packages (`tests/trips`, cache backends, rate limiter, planner SSE) where appropriate. Recipes that mention planner generate MUST note: reverse-proxy buffering off for the SSE path, frontend `fetch()` + manual SSE parsing (not `EventSource`), optional `wandr_session` cookie, and that empty `REDIS_URL` keeps rate limit + planner cache in-memory (not shared across workers). Recipes MUST NOT present P7 edit/replan endpoints as live.

#### Scenario: Smoke recipe after P6

- **WHEN** a developer follows verification recipes after the P6 refresh
- **THEN** they are directed to the P6 smoke script and trips/planner/cache pytest packages consistent with `docs/context.md`

#### Scenario: SSE client guidance is present

- **WHEN** a developer reads how-to-change guidance for calling planner generate
- **THEN** they learn to use POST `fetch()` (not `EventSource`) and that proxies must disable response buffering for that path

#### Scenario: No invented P7 edit routes

- **WHEN** a developer reads how-to-change or live-endpoint guidance after P6
- **THEN** they do not find trip edit/replan HTTP presented as registered live routes

### Requirement: Architecture docs light-touch after P6

`docs/app/system.md` and `docs/app/lld.md` MUST NOT retain factual claims that contradict post-P6 `docs/context.md` (e.g. trips “HTTP CRUD later”, planner “HTTP generate P6” as future-only, Cache-Aside “planner cache later”). Corrections MUST be minimal status/framing fixes — not architecture rewrites. Residual stubs (P7 edit/replan, evaluation HTTP) MAY remain called out as future work.

#### Scenario: system.md trips and planner rows match reality

- **WHEN** a reader checks the `src/trips/` and `src/planner/` summaries in `system.md` after P6 is complete in context
- **THEN** the rows no longer claim trips HTTP or planner generate are only future work; P7 edit/replan may still be noted as next

#### Scenario: lld.md pattern table marks shipped P6 patterns

- **WHEN** a reader checks the pattern catalog in `lld.md` for Cache-Aside / rate-limiter backend Strategy after P6 complete
- **THEN** planner cache and Redis/InMemory selection are framed as shipped (or present), not as upcoming-only work

### Requirement: Import and wiring map
The manual MUST document primary import/call relationships among implemented packages (e.g. `main` → routers/middleware; auth router → service → repository; geo modules → `get_settings` + schemas), using tables and/or diagrams so a junior can see which file connects to which.

#### Scenario: Auth wiring is traceable
- **WHEN** a developer wants to follow a `/api/v1/auth/*` request
- **THEN** the manual points them from `src/auth/router.py` → `AuthService` → `UserRepository` → DB session dependency

### Requirement: How-to-change recipes
The manual MUST include practical “I want to…” recipes for common changes (add an env setting, add a domain endpoint following Router→Service→Repository, call external geo APIs, add an Alembic migration, run validation scripts/tests), each naming the first files to open.

#### Scenario: Adding a setting
- **WHEN** a developer needs a new configuration value
- **THEN** the recipe directs them to `src/config.py` + `.env.example` and forbids direct `os.environ.get()` in feature code

### Requirement: Update cadence and maintenance hooks
The developer manual MUST be refreshed when a full build phase completes **or** after every 4–5 validated steps since the index “through step” marker, whichever comes first. `docs/context.md` MUST link to the manual. Project Cursor rules MUST mention this cadence so agents do not rewrite the manual on every single step. Each validated step still updates `docs/context.md` as today.

#### Scenario: Cadence after five steps
- **WHEN** five validated steps land since the manual’s last “through step” and no full phase boundary occurred
- **THEN** the completing agent (or developer) updates the manual pages and bumps the index “Last refreshed” / “through step” fields

#### Scenario: Context still updated every step
- **WHEN** any single build step is validated
- **THEN** `docs/context.md` is updated even if the developer manual is not refreshed that step

### Requirement: Manual refresh after P7 and post-P7/v7 catch-up
After P7 is recorded complete in `docs/context.md` and post-P7/v7 work through at least V6.1 is marked ✅ (CI, observability/token usage, golden harness, hybrid search as shipped in context), the developer manual MUST be refreshed in this change (or immediately after). The index `docs/app/documentation.md` MUST set **Through step** to a marker that covers P7 complete plus the highest validated v7 step in context (e.g. **P7 + V6.1** or equivalent wording), bump **Last refreshed**, and update the snapshot so it no longer claims P7 trip edit/replan HTTP, P7 smoke, or shipped v7 modules (token usage / Langfuse facade, `scripts/run_evals.py`, hybrid/`places_v2` when ✅) are unbuilt. Residual stubs MUST still match context (evaluation HTTP; `auth/dependencies.py`; deferred V6.2/V6.3 if still deferred). The maintenance refresh log MUST record a catch-up row for this through-step.

#### Scenario: Index reflects P7 and v7 catch-up
- **WHEN** a developer opens `docs/app/documentation.md` after this refresh with context showing P7 and V0–V6.1 done
- **THEN** the header shows Through step covering P7 + V6.1 (or equivalent) and the snapshot no longer frames P7 edit HTTP or shipped v7 observability/harness/hybrid as future-only

#### Scenario: Maintenance log records the catch-up
- **WHEN** the refresh is finished
- **THEN** `docs/manual/06-maintenance.md` includes a refresh-log row for the new through-step with trigger noting P7 + post-P7/v7 catch-up

#### Scenario: Through-step does not overshoot context
- **WHEN** `docs/context.md` still lists a deferred v7 item (e.g. V6.2/V6.3) as not done
- **THEN** the manual does not claim those deferred modules as shipped

### Requirement: Module map and wiring include P7 and shipped v7 artifacts
The module map and imports/wiring pages MUST list as real (not stub) whatever `docs/context.md` marks implemented for P7 and post-P7/v7, including at minimum when ✅: trip day-edit HTTP + `rate_limit_trip_edit`, TripEditEvent UoW edit path, evaluation `mark_trip_edited` flag polish, `scripts/test_p7_smoke.py`, `LLMUsage` / `TravelState.token_usage`, Langfuse tracing facade + generate lifecycle, `src/evaluation/scorers.py` + `scripts/run_evals.py` + `evals/`, hybrid sparse/RRF / `places_v2` accessors, and fusion diagnostics when ✅. Stub callouts MUST remain only for packages still stubbed in context (evaluation HTTP; `auth/dependencies.py`; deferred embedding bump / cross-encoder if deferred).

#### Scenario: Junior looks up trip edit HTTP
- **WHEN** a developer opens the module map looking for trip day-edit routes after context marks P7 ✅
- **THEN** they see reorder/remove/add/reoptimize as real with ownership and rate-limit notes, not as “HTTP stubs”

#### Scenario: Junior looks up observability and evals
- **WHEN** a developer opens the module map looking for tracing or golden evals after context marks V2–V3 ✅
- **THEN** they see Langfuse/NoOp tracing, token usage persistence, and the golden harness runner as real, with empty keys = NoOp called out

#### Scenario: Evaluation HTTP remains stub
- **WHEN** a developer looks up evaluation HTTP while context still lists it as stub
- **THEN** the manual states evaluation HTTP is not implemented / not registered without inventing public APIs

### Requirement: How-to-change recipes cover P7 smoke, Langfuse keys, and golden evals
Recipes MUST mention running `python scripts/test_p7_smoke.py` (when context marks 7.6 ✅), setting optional `LANGFUSE_PUBLIC_KEY` / `LANGFUSE_SECRET_KEY` for live traces (empty = NoOp), and running `python scripts/run_evals.py --destination darjeeling` for golden regression (when V3 ✅). Recipes MUST NOT present evaluation HTTP as a live product API. Recipes MUST NOT tell juniors that golden pass_rate appears inside Langfuse unless that integration is explicitly built.

#### Scenario: Smoke and eval recipes after catch-up
- **WHEN** a developer follows verification recipes after this refresh
- **THEN** they are directed to P7 smoke, pytest, and the golden harness consistent with `docs/context.md`

#### Scenario: Langfuse optional path is documented
- **WHEN** a developer wants live token/trace visualization
- **THEN** the manual points them at existing `LANGFUSE_*` settings and states empty keys keep NoOp behavior

#### Scenario: No invented evaluation HTTP
- **WHEN** a developer reads how-to-change guidance after this refresh
- **THEN** they do not find evaluation list/detail HTTP presented as registered live routes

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

### Requirement: Session entry does not treat finished step prompts as current work
`docs/context.md` MUST remain the session checkpoint and MUST still link to the developer manual (`docs/app/documentation.md` → `docs/manual/`). Its opening read order MUST name `AGENT.md`, `docs/app/system.md`, `docs/blueprint_final.md` for P0–P7, `docs/v2_blueprint.md` for post-P7/v7, and `docs/steps/wandr_blueprint_version8.md` for the v8.3 target plan. It MUST include a short map that labels `docs/steps/step*.md` as history. It MUST NOT instruct the reader to open a `docs/steps/step*.md` file as the current build step, and MUST NOT treat the v8 blueprint as as-built truth over context. The manual index `docs/app/documentation.md` MUST describe `docs/steps/` historical build prompts separately from the v8.3 target blueprint, and MUST keep `docs/context.md` as the place for what is done and what is next.

#### Scenario: Agent starts a session
- **WHEN** a reader follows the opening of `docs/context.md`
- **THEN** they are sent to the checkpoint, guardrails, architecture, the two shipped blueprints, and the v8.3 target plan, and the step prompts are labeled history

#### Scenario: Junior opens the manual index
- **WHEN** a reader opens the “what this manual does not replace” table in `docs/app/documentation.md`
- **THEN** finished `docs/steps/step*.md` prompts are historical, the v8.3 blueprint is named as target plan (not as-built), and `docs/context.md` remains the place for what is done and what is next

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
`docs/app/system.md` MUST remain the **all-in-one backend architecture overview** (not a step changelog and not a second FE bible) and MUST stay factually consistent with the current `docs/context.md` checkpoint (today: post-P7 / v8.3). In addition to the P7/v7 baseline already required, it MUST describe: the flag-gated request flow (legacy generate default; V2 location / engine / validator / canonical / reasoning paths); post-save lodging and media enrich outside `POST /planner/generate`; guidebook media as sibling reads covering **stop** media (`GET /places/{id}/media`, `GET /trips/{id}/media`) and **destination area** media (`GET /destinations/{id}/media`) when context lists them live—including lazy resolve, attribution-required display, and optional stock (`pexels`) that clients MUST label as stock; new packages (`location_intelligence`, `planner/runs`, `planner/reasoning`, `geo/media`, destinations media/area helpers, findings/normalizer); HTTP surface summary including locations, runs, stays, place/trip media, and destination media when context lists them live; and build rollup that points to context for step-level progress.

It MUST include a short **Frontend client hints** section (overview bullets only) covering how the Next.js client consumes the API when those surfaces exist: cookie `credentials: "include"`; planner generate via `fetch` + ReadableStream (not browser `EventSource`); trip map from GeoJSON Points/LineStrings with optional satellite/hybrid basemap env (tiles ≠ route geometry); trip hero preference order area media → first stop photo → labelled stock → illustration; credits/attribution required or do not show; list-first map failure. Wire DTOs, auth matrix, and env tables MUST remain in `docs/FE_guide.md` (and the FE repo’s own docs)—`system.md` MUST NOT duplicate those tables.

It MUST use flag-honest language (default false; exit gates unclaimed when context says so). It MUST NOT invent stub APIs, duplicate the full Progress table, pin package versions, or copy the v8 blueprint wholesale. Structural update of `system.md` is allowed when light-touch edits would leave material false claims. Link `docs/steps/wandr_blueprint_version8.md` as target plan and `docs/v8.2/` for ADRs/ops (including ADR-016 / ADR-018) without treating either as as-built SSOT over context.

#### Scenario: Reader gets a current v8.3 architecture picture
- **WHEN** a developer or agent opens `docs/app/system.md` after this refresh with context showing post-P7 / v8.3
- **THEN** they see location / runs / engine V2 / canonical / reasoning / post-save stays-media (including destination area media when context lists it) in the architecture overview, with flags default-off honesty, and do not see a P7-only end state presented as complete product default

#### Scenario: Post-save enrich is outside generate
- **WHEN** a reader checks how lodging/media relate to generate
- **THEN** `system.md` states those paths run after the trip exists and not inside the generate SSE ceiling

#### Scenario: Guidebook covers area and stop media
- **WHEN** a reader opens the guidebook / media section while context lists destination area media and place/trip media as implemented
- **THEN** `system.md` names sibling destination, place, and trip media reads, states attribution is required, notes optional stock must be labelled on the client, and points at FE_guide / ADR-016 / ADR-018 for detail

#### Scenario: FE client hints stay overview-only
- **WHEN** a reader looks for how the frontend consumes trips, maps, and media
- **THEN** `system.md` gives short client-hint bullets (cookies, SSE fetch, GeoJSON map, hero ladder, credits, list-first) and does not replace `docs/FE_guide.md` with full DTO or auth-matrix tables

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
