# Wandr — AI Agent Context

> **Read this first every session.** Then `AGENT.md` (rules), then `docs/app/system.md` (architecture). Build contracts: `docs/blueprint_final.md` (P0–P7), `docs/v2_blueprint.md` (post-P7/v7), and `docs/steps/wandr_blueprint_version8.md` (v8.3 **target plan** — not as-built; this file wins on conflicts).
> **Planner single source of truth (P0–P7):** `docs/blueprint_final.md` **v6.1** (pre-flight addendum merged; `docs/blueprint.md` is a pointer only).
> **Post-P7 / v7 build SSOT (V0–V6):** `docs/v2_blueprint.md` — CI → observability → harness → hybrid RRF; notes in `docs/next_version.md`.
> **Deployment (MVP):** frontend + API under the same registrable domain; auth cookies stay `SameSite=Lax` (Option A).
> Deep reference: `docs/app/system.md` (all-in-one architecture overview + light FE client hints), `docs/app/lld.md` (patterns). Slice ADRs/ops: `docs/v8.2/`.
> Junior map (layers / files / imports): `docs/app/documentation.md` → `docs/manual/` (Last refreshed 2026-11-20 · Through post-P7 / v8.3 — refresh on phase end or every 4–5 steps — not every step).
> P2 study guide (engineering + interview Q&A): `docs/app/p2guide.md` · books: `docs/books/p2-references.md`
> Developer playbook (OpenSpec workflow + example prompts): `docs/spec.md`

**Living vs history**

| Trust now | History (not the next task) |
|-----------|-----------------------------|
| `docs/context.md`, `AGENT.md`, `docs/app/system.md`, `docs/app/lld.md` | `docs/steps/step0.md`–`step7.md`, `docs/steps/step5_critic.md` |
| `docs/blueprint_final.md` (P0–P7), `docs/v2_blueprint.md` (post-P7), `docs/steps/wandr_blueprint_version8.md` (v8.3 target) | Finished build prompts. Each `step*.md` file says so at the top. |
| `docs/FE_guide.md`, `docs/blueprint_frontend.md`, `docs/steps/blueprint_production.md`, `docs/v8.2/` | |

**Last updated:** 2026-12-23 · **Phase:** post-P7 / v8.3 · **Next step:** Propose fallback model. Planned flight and stay stretches are in behind `FLIGHT_PLAN_V1_ENABLED` / `STAY_STRETCH_V1_ENABLED` (default false). Post-save Nuitée stay cards are behind `NUITEE_STAY_V1_ENABLED` (default false) and `NUITEE_API_KEY`. Post-save Nuitée flight facts are behind `NUITEE_FLIGHT_V1_ENABLED` (default false) and the same key. Optional generate `origin` and post-save `POST /trips/{id}/flight-origin` are in; dated missing origin returns `origin_needed`. Planner cache flag fingerprint is in (`TRAVEL_ENGINE` / `VALIDATOR` / `READINESS` / `CANONICAL`); shared-cache flag-mismatch gap closed; those flags still off (cells / Slice 4 / other evidence). Baseline aggregator tooling in; `measured_cells.json` empty; latency window stopped on &gt;45 s; Slice 4 unclaimed. Spend cap off. ADR-013 stay off. Public hosts stay in DNS — site `https://explorai.online` / `https://www.explorai.online`, API `https://api.explorai.online`. **Prod API cutover 2026-12-14:** image `wandr-api:cac9a79` on Oracle (Cloudflare Tunnel → `127.0.0.1:8000`; api-only deploy); Alembic through area-media migration; v8 kill-switch flags remain unset/off in `.env.production`. Parent follow-ups, separate changes: `symptoms.md` row for `generation_capacity_reached`, and the frontend copy for that error.

---

## Current state (one line)

P7 done; v7 **V0–V6.1 done** + **V5 live harness gate closed** (generate-mode baseline; Tiger Hill indexed); V6.2/V6.3 deferred — misses were enrich/index coverage + agent flakiness, not embedding-model; generate default routing haversine; POI ingest multi-source (`PLACES_SOURCES`). v8.3 Slice 1 run tracking is implemented behind `RUN_TRACKING_ENABLED` (default false), with `GET /api/v1/planner/runs/{run_id}`. v8.3 rows 2.5–2.6 are closed: the Darjeeling replay gate exits 0, and the offline judge stays off the request path (`EVALUATION_JUDGE_ENABLED` default false). v8.3 rows 3.1–3.6: location library + flag-gated planner integration, location HTTP routes, and FE contract docs; flag default false keeps legacy generate. v8.3 rows 4.1–4.2: candidate normalizer + evidence-aware scoring behind `TRAVEL_ENGINE_V2_ENABLED` (default false). v8.3 rows 4.3, 4.5, 4.6: allocator identity after comparison, schedule V2, and validator findings in shadow (`VALIDATOR_V2_ENFORCE` default false). v8.3 rows 4.4 and 4.7: return-to-base legs and finding→REPLAN tool mapping behind `TRAVEL_ENGINE_V2_ENABLED` (default false). Full Slice 4 exit gate not claimed. v8.3 rows 5.1–5.4: Readiness V2, opening-hours parsing, `scripts/ingestion_report.py`, and retrieval recall@10 behind `READINESS_V2_ENABLED` (default false). v8.3 rows 6.1–6.5: canonical trip, map geometry, and optimistic day edits behind `CANONICAL_TRIP_V2_ENABLED` (default false; flag not on). v8.3 rows 7.1–7.4: `src/planner/reasoning/` (reasoner + critic via `chat_completion`), shadow after terminal SSE, cache `:reasoning-v1` suffix when layer on, `scripts/compare_reasoning.py`, ADR-013 stay off. Both reasoning flags default off; shadow does not persist a treatment trip; reasoning traces are `tool_trace` names outside `TOOL_REGISTRY` and do not bump `tool_loop_count`. v8.3 rows 9.1–9.5: `fetch_lodging` + `upsert_lodging`, `GET /trips/{id}/stays`, `POST /trips/{id}/stays/{place_id}/base`, `src/geo/media/`, `places.media`, `GET /places/{id}/media`, `GET /trips/{id}/media`; lodging excluded from place list / readiness / enrich / index; ADR-015 and ADR-016. Both guidebook flags default off. §11.2 schema-v2 suite is now 44 non-quarantined cases across 4 destinations (Darjeeling/Manali/Goa/Kalimpong); composition minima closed; Darjeeling `--record` then `--replay` ×2 on 2026-12-02 both exited 0, `pass_rate=1.00`, same 12/12 verdicts (`evals/runs/20261202T182246Z-6fad596.json`, `evals/runs/20261202T182409Z-6fad596.json`); no `--update-baseline`. Slice 8 operator drills passed on disposable `wandr_drill` (`evals/drills/resilience-20261202T180105Z.json`, form live, fault injection). Prompt hygiene is in tree. ADR-017 keep-both. Tokens/trip measured (median 10820 on a 50-row Darjeeling window); latency/cost still unmeasured (`generation_time_ms` 0 on those rows; no $/token table). Full Slice 4 exit gate is not claimed. §11.9 ship gate is not claimed.

---

## Progress

| Step | Status | Key deliverable |
|------|--------|-----------------|
| 0.1–0.10 | ✅ Done | Scaffold, config, logging, tracing, LLM gateway, pagination, responses, exceptions, FastAPI app + `/api/v1/health` |
| 1.1 | ✅ Done | `src/core/database/base.py` — `Base`, `UUIDMixin`, `TimestampMixin`, `SoftDeleteMixin` |
| 1.2 | ✅ Done | `src/core/database/session.py` — pool, `get_db()`, `scripts/test_db_conn.py` |
| 1.3 | ✅ Done | Alembic async env + migration 001 PostGIS (`alembic`, `geoalchemy2`) |
| 1.4a | ✅ Done | User + Destination models |
| 1.4b | ✅ Done | Place + Trip + TripPlace models (PostGIS POINT, TripStatus enum) |
| 1.4c | ✅ Done | TripEvaluation model |
| 1.4d | ✅ Done | Migration 002 — 6 tables + `trip_status` enum |
| 1.5 | ✅ Done | `BaseRepository` — soft-delete aware CRUD, flush-only writes |
| 1.6 | ✅ Done | JWT + `require_auth` / `optional_auth` (Bearer or `wandr_token` cookie) |
| 1.7a | ✅ Done | Auth schemas + exceptions |
| 1.7b | ✅ Done | `UserRepository` + `AuthService` (Google OAuth, upsert commits) |
| 1.7c | ✅ Done | Auth router + `main.py` registration |
| 1.8 | ✅ Done | `RequestLoggingMiddleware` — `X-Request-ID` + latency logs |
| 1.9 | ✅ Done | `TripEditEvent` + `EditType` model, migration 003 `trip_edit_events` |
| 1.10 | ✅ Done | `RateLimitMiddleware` — config-driven limits, fail-open, planner 10/min |
| 1.11 | ✅ Done | pytest harness + auth/core/middleware tests (37 passing) |
| 1.12 | ✅ Done | `scripts/test_p1_smoke.py` — PostGIS, soft-delete, TripEditEvent CASCADE |
| 2.1 | ✅ Done | `geo/schemas` + `geo/geocoder` — Nominatim gateway, dict cache, 1 req/sec throttle |
| 2.2 | ✅ Done | `geo/overpass` — Overpass POI scraper, category map, dedupe, `[]` on failure |
| 2.3 | ✅ Done | `places/repository` — atomic OSM upsert, geography radius, list/count by destination |
| 2.6a | ✅ Done | destinations schemas + `DestinationNotFoundError` |
| 2.6b | ✅ Done | `DestinationRepository` atomic upsert + `DestinationService` cache-aside search |
| 2.4 | ✅ Done | `scripts/seed_destination.py` — geocode → Overpass → per-POI upsert (savepoint per POI), sets `place_count`, commits |
| 2.5 | ✅ Done | `geo/osrm` — OSRM driving route + haversine × 1.4 fallback |
| 2.6c | ✅ Done | destinations router search + readiness stub; registered in `main.py` |
| 2.6c′ | ✅ Done | path-table rate limits; destinations/search 20/min/IP |
| 2.7a | ✅ Done | `PlaceOut` + `PlaceService` (mandatory destination existence → 404) |
| 2.7b | ✅ Done | places router list/get; registered in `main.py` |
| 2.8 | ✅ Done | pure `compute_readiness` + real `DestinationService.get_readiness` |
| 2.9 | ✅ Done | P2 pytest: geo/readiness/repos/routers/seed (68 tests total) |
| 2.10 | ✅ Done | `scripts/test_p2_smoke.py` live P2 proof |
| 3.0 | ✅ Done | Migration `places.enriched_tags` JSONB list (distinct from OSM `tags`) |
| 3.1 | ✅ Done | `search/client.py` AsyncQdrantClient + fail-soft `ensure_places_collection` |
| 3.2 | ✅ Done | `search/embeddings.py` lifespan MiniLM load + `to_thread` encode |
| 3.3 | ✅ Done | `PlaceService.enrich_place` + `PLACE_TAG_VOCAB` constants |
| 3.4 | ✅ Done | `search/places_index.py` batch upsert + destination-scoped search |
| 3.5 | ✅ Done | `scripts/enrich_places.py` + `scripts/index_places.py` |
| 3.6 | ✅ Done | Readiness uses live `is_qdrant_available()` |
| 4.0 | ✅ Done | CORS middleware + `CORS_ALLOWED_ORIGINS` |
| 4.1 | ✅ Done | `travel_engine/protocols.py` — `RouteLeg`, `RoutingProvider`, `legs_to_lookup` |
| 4.2 | ✅ Done | `travel_engine/travel_rules.py` — structural vs interest vocab + `visit_duration_min` |
| 4.3 | ✅ Done | `travel_engine/place_selector.py` — sum scoring, AVOID_SAME_DAY filter, explain |
| 4.4 | ✅ Done | `travel_engine/day_allocator.py` — cluster-first pack under caps + visit budget |
| 4.5 | ✅ Done | `travel_engine/route_optimizer.py` — matrix-once + permutations + drop-retry `dropped_stops` |
| 4.6 | ✅ Done | `travel_engine/schedule_builder.py` — naive HH:MM, lunch gap, morning-only slots |
| 4.7 | ✅ Done | `travel_engine/trip_validator.py` — CoR checks + dropped_stops warning |
| 4.8 | ✅ Done | `OsrmRoutingProvider` + `ToolResult` / `execute_tool` skeleton |
| 4.9 | ✅ Done | P4 pytest: travel_engine + purity + CORS + planner adapter/envelope |
| 4.10 | ✅ Done | `scripts/test_p4_smoke.py` offline Fake pipeline (+ optional live OSRM) |
| 5.1 | ✅ Done | `AgentPhase` / `PHASE_TOOLS` / `ToolContext` + 12-tool `TOOL_REGISTRY` + phase-gated `execute_tool` |
| 5.2 | ✅ Done | DISCOVER tools: `check_readiness`, `search_places`, `rank_places` |
| 5.3 | ✅ Done | PLAN/VALIDATE/control/REPLAN tools (9) + `finish_plan` precondition |
| 5.4 | ✅ Done | Verify `chat_with_tools` + `tests/core/test_llm_chat_with_tools.py` |
| 5.5 | ✅ Done | `apply_tool_result` / `maybe_transition_phase` / `check_preconditions` + tool_trace bookkeeping |
| 5.6 | ✅ Done | `TravelState` TypedDict + `langgraph==0.2.76` (hello-world configurable passthrough) |
| 5.7 | ✅ Done | `build_agent_messages` — phase-aware system prompt + REPLAN expand guidance |
| 5.8 | ✅ Done | `parse_preferences` — `chat_completion` JSON bookend; defaults on LLM fail |
| 5.9 | ✅ Done | `agent_node` + `tool_executor_node` — sole `execute_tool` + stuck-detector |
| 5.10 | ✅ Done | `write_narrative` + `record_evaluation` + evaluation repo/service |
| 5.11 | ✅ Done | `build_planner_graph` / `get_compiled_graph` singleton compile |
| 5.12 | ✅ Done | `PlannerService.generate` — emit bridge, `wait_for`, settings-derived `recursion_limit` |
| 5.13 | ✅ Done | `tests/planner/test_tool_loop.py` — ★ cases incl. stuck/timeout/concurrent ctx (162 suite) |
| 5.14 | ✅ Done | `scripts/test_agent.py` live smoke sections 1–8 PASS (provider via `LLM_*` env; not vendor-locked) |
| 6.0 | ✅ Done | `route_polyline` + OptimizeResult polylines; schedule day-dict shape with `leg_polyline`/`day_polyline` |
| 6.1 | ✅ Done | trips exceptions/schemas/repo/service — `save_from_state` UoW, ownership, `claim_for_user` |
| 6.2 | ✅ Done | planner schemas + SSE `/generate` — floor 409, terminal buffer + save, proxy headers |
| 6.3 | ✅ Done | trips HTTP CRUD + GeoJSON + claim (`build_geojson`, ownership 403, claim 200/403/409) |
| 6.4 | ✅ Done | `CacheBackend` + Redis/InMemory rate limiter; planner MVP cache hit still persists new trip |
| 6.5 | ✅ Done | P6 pytest gaps + `scripts/test_p6_smoke.py` + import guards; Next → P7.1 |
| 7.0 | ✅ Done | `save_from_state` base prefs + `_resolve_base` (prefs → Destination); no migration |
| 7.1 | ✅ Done | Public `populate_leg_polylines`; `optimize_route` calls it; legs stay full pairwise |
| 7.2 | ✅ Done | TripService edit ops + preserve-order schedule; TripEditEvent UoW; thin `mark_trip_edited` |
| 7.3 | ✅ Done | trips edit HTTP (4 routes) + `rate_limit_trip_edit` + `RateLimitedError` 429 |
| 7.4 | ✅ Done | `tests/trips/test_edit_replan.py` — 20 locked scenarios + persist SQL-delete fix |
| 7.5 | ✅ Done | `EvaluationService.mark_trip_edited` flag polish — `get_latest_for_trip` + `mark_user_edited(evaluation)` |
| 7.6 | ✅ Done | P7 smoke (`scripts/test_p7_smoke.py`) + import guards; context P7-complete stamp |
| V0 | ✅ Done | `.github/workflows/ci.yml` — pytest + PostGIS service + `docker build` (no deploy) |
| V1 | ✅ Done | `search_places` → `client.query_points`; three pinned tests mock `query_points` |
| V2 | ✅ Done | `LLMUsage` + state `token_usage`; Langfuse parent trace around `PlannerService.generate` (start/end + tool spans; NoOp when keys empty) |
| V3 | ✅ Done | Golden harness `evals/` + `scripts/run_evals.py` + `src/evaluation/scorers.py` |
| V4 | ✅ Done | `_canonical_text` includes `name` + `category`; reindex required for gains |
| V5 | ✅ Done | `places_collection()` + `sparse.py` + `places_v2` named vectors + RRF; kill-switch dense-only; **live** golden harness gate closed 2026-08-26 (`mode: generate` baseline) |
| V6.1 | ✅ Done | Fusion diagnostics (dense/sparse/fused ids) → `tool_trace`; `SEARCH_FUSION_DIAGNOSTICS` kill-switch |
| V6.2–V6.3 | ⬜ Deferred | Embedding bump / cross-encoder — **go/no-go: defer** (live evals: Tiger Hill miss was unenriched/unindexed; residual fails = validation/agent prefs, not retrieval-dominant) |
| v8.3 2.5–2.6 | ✅ Done | Regression gate (quarantine split, measured-only tolerances, PR `--replay`, nightly live) and offline judge. Darjeeling `--replay` ×2 exit 0, `pass_rate=1.00`, 2026-11-17. Judge sample records `skipped` while the flag is false. |
| v8.3 3.1–3.3 | ✅ Done | Dark `location_intelligence` library: candidate merge, type/confidence resolve, search-area builder. |
| v8.3 3.4–3.6 | ✅ Done | Flag-gated planner `SearchArea` integration; `trips.discovery_anchor`/`search_area`; `POST /api/v1/locations/*` (404 when flag off); FE contract in `FE_guide.md`. Flag default false. FE picker = sibling PR. |
| v8.3 4.1–4.2 | ✅ Done | `candidate_normalizer` + evidence-aware scoring behind `TRAVEL_ENGINE_V2_ENABLED` (default false). Tools inject; engine stays pure. Full Slice 4 exit gate not claimed. |
| v8.3 4.3, 4.5, 4.6 | ✅ Done | Allocator comparison (no cap miss; V2 packing matches today). Schedule V2 behind the same engine flag. `VALIDATOR_V2_ENFORCE` default false shadows findings. Replay `pass_rate=1.00`. |
| v8.3 4.4, 4.7 | ✅ Done | Return-to-base behind `TRAVEL_ENGINE_V2_ENABLED` (default false). Drop cap stays `MAX_ROUTE_DROP_ATTEMPTS` (5). `RouteLeg` unchanged. Flag-on REPLAN forces one existing repair tool; no progress forces `accept_partial`. Flag-off replay `pass_rate=1.00` (2026-11-18). Slice 4 golden-improvement exit gate not claimed. Terminal transcript: `mode=open-jaw order=Museum -> Park base_to_first=15 hops=[15] last_to_base=0 total=30 drops=none return_polyline=null` / `mode=return order=Museum -> Park base_to_first=15 hops=[15] last_to_base=15 total=45 drops=none return_polyline=set` / `finding OPENING_HOURS_CONFLICT -> reoptimize_routes` / `unchanged signature -> accept_partial`. |
| v8.3 §11.2 / S8 Phase 0 | ✅ Done | Golden schema-v2: 44 cases / 4 destinations; `SUITE_UNDERSIZED` reporter; fixtures baselines for manali/goa/kalimpong; Darjeeling `--record` + `--replay` ×2 exit 0 (2026-11-19). |
| v8.3 8.1–8.5 (partial) | 🟡 In progress | Trace metadata, cost, media URL checks, spend cap (off), prompt hygiene, drills, baseline aggregator tooling (no cells promoted; latency stop). Planner **cache fingerprint** closes shared-cache flag mismatch for four V2 flags (unit proof; flags still off). Slice 4 unclaimed. Next: fallback model. |
---

## Implemented modules (real code)

| Module | Exports / notes |
|--------|-----------------|
| `src/config.py` | `get_settings()` — Qdrant/embeddings (`QDRANT_PLACES_COLLECTION`, `_V2`, `SEARCH_SPARSE_ENABLED`, `SEARCH_RRF_K`, `SEARCH_FUSION_DIAGNOSTICS`), OAuth, JWT, rate limits (incl. `RATE_LIMIT_TRIP_EDIT_*`, `RATE_LIMIT_DESTINATIONS_PREPARE_*`), geo (`PLACES_SOURCES`, OpenTripMap/Geoapify keys), CORS, `PLANNER_ABSOLUTE_MIN_PLACES`, `RUN_TRACKING_ENABLED` (default false), `LOCATION_V2_ENABLED` (default false) + location radius/confidence knobs, `TRAVEL_ENGINE_V2_ENABLED` (default false; tools inject into pure engine), `VALIDATOR_V2_ENFORCE` (default false; validate tool only), `EVALUATION_JUDGE_ENABLED` (default false), `EVALUATION_JUDGE_TIMEOUT_SECONDS` (default 15), `DESTINATIONS_PREPARE_LOCK_TTL_SECONDS`, `REDIS_URL`, `ROUTING_BACKEND` (`haversine` default \| `hybrid` \| `osrm`) |
| `src/location_intelligence/` | Library + router: search/resolve/search-area; containment; map pins. Flag-gated HTTP. Reuses `geocode_search` + read-only catalog. No upsert. |
| `src/core/llm/client.py` | `chat_completion` / `chat_with_tools` / `embed_texts` — **only** litellm import; `LLMUsage` + retry counts |
| `src/core/llm/hygiene.py` | `wrap_untrusted` — one data block for retrieved/provider text. `parse_preferences` is not wrapped. |
| `src/core/observability/tracing.py` | `get_tracer()` / `flush_tracer()` / `start_generation_trace` + `end_generation_trace` + tool spans around generate (fail-soft) |
| `src/evaluation/scorers.py` | Pure golden-case scorers |
| `scripts/run_evals.py` | Golden harness runner. Gate pass rate ignores quarantined cases. Prints `REGRESSION <id>`. Writes a baseline only with `--update-baseline`. After scoring, samples one case through `judge_case` (flag off → `skipped`, no gateway call). Report carries `geographic_coherence_km` / `schedule_feasibility` (null when unscorable); they do not gate without a derived tolerance. |
| `src/evaluation/measurement/` | Pure baseline aggregates, promote, doc block, spend-cap derive, rollout gate check, Slice 4 compare. Floor 20 for nearest-rank percentiles. |
| `scripts/measure_baseline.py` | Read-only measure / derive-tolerance / promote into `evals/baselines/measured_cells.json`; optional `--sync-doc`. |
| `scripts/derive_spend_cap.py` | Print-only recommended daily cap; never writes settings. |
| `scripts/check_rollout_gate.py` | Advance/hold from `evals/rollout/flag_dependencies.json` + cells + drills; never edits flags. |
| `scripts/compare_flag_ab.py` | Flag-off vs flag-on report compare for Slice 4 exit claim. |
| `src/search/embeddings.py` | `local` MiniLM or `hosted` via `embed_texts`; fail-soft; lazy ST import |
| `src/search/sparse.py` | Pure-Python BM25-style sparse encode; `is_sparse_available` fail-soft gate |
| `src/search/client.py` | `places_collection()` accessor; ensure legacy dense or V2 named `dense`+`bm25` |
| `src/search/places_index.py` | Canonical text + hybrid RRF / dense-only; `search_places_with_diagnostics` sidecar → tool_trace |
| `src/evaluation/judge/` | Offline judge. Dimensions relevance, diversity, narrative. Versions `"1"`. Gateway only. Default sample size 1. Flag off returns `skipped`. |
| `scripts/run_evals.py` | Live path ensures Qdrant and embeddings before generate. Replay serves fixtures and does not call the provider. |
| `src/core/cache/backends.py` | `CacheBackend` Protocol (`get`/`set`/`delete`); `InMemoryCacheBackend` / `RedisCacheBackend`; `get_cache_backend()` |
| `src/core/middleware/rate_limit.py` | `InMemoryRateLimiter` / `RedisRateLimiter`; `get_rate_limiter()` selects on `REDIS_URL`; fail-open |
| `src/planner/schemas.py` | `PlanRequest` (destination_id, raw_input, optional days/base/accommodation_label/travel_dates/origin); `PlannerRunOut` |
| `src/planner/cache.py` | MVP key + flag fingerprint (`ITINERARY_AFFECTING_FLAGS`) + `maybe_get_cached_state` / `maybe_set_cached_state` / `_replay_cached` (skip tool loop; still feeds `save_from_state`) |
| `src/planner/router.py` | `POST /generate` SSE — floor check, queue+task, terminal buffer → `save_from_state` + `trip_id`, cache set on fresh success, proxy headers. Flag on: idempotency + additive `run_id`. `GET /runs/{run_id}` |
| `src/planner/runs/` | `PlannerRun` + flush-only repository; `PlannerRunService` owns status; idempotency key and outcome map. Writes only when `RUN_TRACKING_ENABLED` |
| `src/destinations/exceptions.py` | + `DestinationNotReadyError` (409 `destination_not_ready`) |
| `src/travel_engine/protocols.py` | `RouteLeg`, `RoutingProvider` (`travel_matrix` + `route_polyline`), `legs_to_lookup` — pure, no I/O |
| `src/travel_engine/travel_rules.py` | Caps, structural durations, interest weights, `visit_duration_min`; Slice 4.1–4.2 normalizer thresholds + V2 score weights; `DAY_END_TIME` |
| `src/travel_engine/candidate_normalizer.py` | `normalize_candidates` — name/category keys, confidence dedup, user-selected retention (pure) |
| `src/travel_engine/place_selector.py` | `PlaceCandidate`, `TripPreferences`, `ScoredPlace`, `score_place`, `select_places`, `explain_selection`, `rank_candidates` (injected `v2_enabled`); optional hours fields default `unknown` |
| `src/travel_engine/day_allocator.py` | `allocate_days` — cluster + caps/budget + morning≤2/day + soft geo spill; `v2_enabled` shares this body (comparison found no miss) |
| `src/travel_engine/route_optimizer.py` | `optimize_route` — full-matrix legs; drop until under travel or 1 stop; public `populate_leg_polylines` for winning/fixed order |
| `src/travel_engine/schedule_builder.py` | `build_day_schedule` — morning extract ≤2; `preserve_order=True` skips extract (P7 reorder); injected `v2_enabled` adds buffer, day end, verified hours |
| `src/travel_engine/findings.py` | `ValidationFinding`, `collect_findings`, `FINDING_CODES` — pure; no settings read |
| `src/travel_engine/finding_codes.py` | Re-exports `FINDING_CODES` for the G14 registry path |
| `src/travel_engine/trip_validator.py` | `validate_trip`, `ValidationResult`, `DayPlan`, `TripItinerary` — pure CoR rules; morning errors prefixed `morning_slot_violation:`; string result unchanged by findings |
| `src/planner/routing_provider.py` | `get_routing_provider()` — `HaversineRoutingProvider` (default), `HybridRoutingProvider` (haversine matrix + OSRM `route_polyline`), or `OsrmRoutingProvider` (full live matrix + polylines) |
| `src/planner/tools/schemas.py` | `AgentPhase`, `PHASE_TOOLS`, `ToolResult` (+`fallback_used`), `ToolContext`, 12 input models |
| `src/planner/tools/registry.py` | 12-tool `TOOL_REGISTRY`, phase/precondition `execute_tool`, re-exports orchestration helpers |
| `src/planner/tools/orchestration.py` | `check_preconditions`, `apply_tool_result` (sole writer), `maybe_transition_phase`, `_make_test_state` |
| `src/planner/tools/constants.py` | `RANK_EXPLANATION_TOP_N`, `SEARCH_EXPAND_FACTOR`, search defaults |
| `src/planner/tools/*.py` (12) | Real tool bodies → `ToolResult` only (no TravelState mutation) |
| `src/planner/graph/state.py` | `TravelState` TypedDict — no db/routing; schedule = day-dict list (P6.0); list fields last-write-wins |
| `src/planner/graph/messages.py` | `build_agent_messages` — phase + PHASE_TOOLS + compact summary |
| `src/planner/graph/nodes/parse_preferences.py` | Fixed `chat_completion` prefs bookend; defaults + `llm_retry_count` on fail |
| `src/planner/graph/nodes/agent.py` | Decides `pending_tool_calls` only (nudge / phase-default); never runs tools |
| `src/planner/graph/nodes/tool_executor.py` | Sole `execute_tool` caller; `apply_tool_result` + stuck-detector every cycle |
| `src/planner/graph/nodes/write_narrative.py` | Titles/paragraphs via `chat_completion`; templates on LLM fail; geometry locked |
| `src/planner/graph/nodes/record_evaluation.py` | Best-effort `EvaluationService.record_generation`; warning on DB fail |
| `src/planner/graph/builder.py` | Compiled graph singleton — agent→executor unconditional; bookends on `plan_complete` |
| `src/planner/service.py` | `PlannerService.generate` — fresh ToolContext (`get_routing_provider()` default), emit/`last_known_state`, `wait_for`, recursion ceiling; post-terminal flush of reasoning notes + optional shadow/critic |
| `src/planner/reasoning/` | Slice 7 experience reasoner + advisory critic (`chat_completion` only); shadow sampler; budget/deadline; not registry tools |
| `scripts/compare_reasoning.py` | Slice 7.4 replay/fixture comparison → `evals/runs/*-reasoning-compare.json`; does not update baselines |
| `docs/v8.2/adr/013-reasoning-layer-ship.md` | ADR-013: stay off (§11.9 not met; human pairs and §4 cells missing) |
| `src/geo/media/` | Slice 9 media facade (OSM → Wikimedia → OpenTripMap); attribution required. Wikimedia uses an evidence ladder (no name search); provider errors are not cached as misses; still-image rule; trip read budget (`MEDIA_RESOLVE_CONCURRENCY`, `MEDIA_TRIP_BUDGET_SECONDS`). ADR-016 amended 2026-11-27; one-time reset in `docs/v8.2/rollout_checklist.md` |
| `src/places/media_service.py` | Resolve/cache `places.media`; trip batch for routed stops |
| `src/destinations/media_service.py`, `src/geo/area.py`, `src/geo/media/area.py`, `src/geo/media/pexels.py` | Area hero photo (ADR-018): `GET /destinations/{id}/media`; identity via Nominatim lookup/reverse zoom 10 → Wikidata `P18` / en-wiki lead (hero rule 1200×675, ratio 1.3–2.4); optional Pexels stock (needs `PEXELS_API_KEY`, `pexels` in `MEDIA_SOURCES`, and `images.pexels.com` in `MEDIA_ALLOWED_HOSTS`; FE labels it stock). Columns `destinations.media`, `area_name`, `area_wikidata`. `MEDIA_AREA_BUDGET_SECONDS` (default 10, max 19); 60 s failure cooldown. Never on the generate path (G16). |
| `docs/v8.2/adr/018-destination-area-media.md` | ADR-018: area photo, lazy resolve, labelled stock fallback |
| `docs/v8.2/adr/015-lodging-source.md` | ADR-015: lodging as `category=lodging`; unknown price; supply filter |
| `docs/v8.2/adr/016-place-media.md` | ADR-016: media cache + sibling reads; no PlaceOut field |
| `src/evaluation/repository.py` | `EvaluationRepository` — flush-only create; `get_latest_for_trip`; `mark_user_edited(evaluation)` |
| `src/evaluation/service.py` | `record_generation(state)` + `mark_trip_edited` flag-only (no TripEditEvent; skip if missing/already flagged) |
| `src/planner/tools/schemas.py` | + `DEFAULT_TOOL_BY_PHASE` (nudge / LLM-fail defaults) |
| `src/planner/tools/registry.py` | + `parse_tool_input`; re-exports `run_stuck_detector` |
| `src/planner/tools/orchestration.py` | + unconditional `run_stuck_detector` |
| `src/core/observability/logging.py` | `configure_logging()`, `get_logger()` |
| `src/core/observability/tracing.py` | `get_tracer()`, `flush_tracer()` |
| `src/core/llm/client.py` | (see Implemented modules — includes hosted `embed_texts`) |
| `src/core/pagination.py` | `PageParams`, `PaginatedResponse[T]`, `paginate()` |
| `src/core/responses.py` | `ApiResponse[T]`, `ErrorResponse` |
| `src/core/exceptions.py` | `WandrError` tree + `RateLimitedError` (429 `rate_limit_exceeded`) |
| `src/core/database/base.py` | `Base`, mixins (SQLAlchemy 2.0 `Mapped[]`) |
| `src/core/database/session.py` | `get_engine()`, `get_session_factory()`, `get_db()`, `ping_db()`, `dispose_engine()` |
| `src/core/database/base_repository.py` | `BaseRepository[ModelT, IDT]` — soft-delete, paginate, flush-only writes |
| `src/core/security/jwt.py` | `TokenPayload`, `create_access_token()`, `verify_token()` |
| `src/core/security/permissions.py` | `require_auth`, `optional_auth`, `get_current_user_id` |
| `src/core/middleware/logging.py` | `RequestLoggingMiddleware` |
| `src/core/middleware/rate_limit.py` | `RateLimitMiddleware`, path limits, Redis/InMemory backends |
| `src/main.py` | lifespan: DB ping + Qdrant ensure + embedding load; CORSMiddleware; routers |
| `alembic/env.py` | Async Alembic + model imports |
| `alembic/versions/001_enable_postgis.py` | PostGIS + uuid-ossp |
| `alembic/versions/20260717_*_create_all_tables.py` | Migration 002 — 6 core tables |
| `alembic/versions/20260721_*_add_trip_edit_events.py` | Migration 003 — `trip_edit_events` |
| `alembic/versions/20260728_*_add_place_enriched_tags.py` | Migration 004 — `places.enriched_tags` |
| `src/auth/*` | User model, OAuth service, JWT auth router |
| `src/destinations/*` | search + readiness + public prepare (`ingest.py`, IP-keyed limiter); search does not scrape Overpass |
| `src/places/models.py` | `tags` (OSM) + `enriched_tags` (LLM list) + POINT |
| `src/places/constants.py` | `PLACE_TAG_VOCAB` |
| `src/places/service.py` | list/get + `enrich_place` |
| `src/places/repository.py` / `router.py` / `schemas.py` | P2 places HTTP |
| `src/search/client.py` | `places_collection()`, ensure (legacy or V2 hybrid), `is_qdrant_available` |
| `src/search/embeddings.py` | (see above — local MiniLM or hosted `embed_texts`) |
| `src/search/sparse.py` | Pure-Python BM25-style sparse encode |
| `src/search/places_index.py` | upsert (named vectors on V2), hybrid RRF / dense-only `search_places`, `count_indexed` |
| `.github/workflows/ci.yml` | Phase A CI — pytest on PostGIS + prod Dockerfile build; no registry/deploy |
| `src/geo/*` | geocoder, overpass (widened tags), `places.fetch_destination_pois` facade, opentripmap, geoapify_places, osrm (`get_route` live-first; public `estimate_route` never HTTP), `nuitee.fetch_nuitee_stays` (post-save hotel list/rates; fail-soft `[]`), `nuitee.fetch_nuitee_flights` (post-save flight rates; fail-soft `None`) |
| `src/trips/models.py` | Trip / TripPlace / TripEditEvent (+ `Trip.places` / `TripPlace.place` relationships for eager load) |
| `src/trips/exceptions.py` | `TripNotFoundError`, `TripForbiddenError`, `TripAlreadyClaimedError` (409), `TripEditValidationError` (422), `TripStopConflictError` (409), `TripStopNotFoundError` (404) |
| `src/trips/schemas.py` | `TripOut` / `TripPlaceOut`; `ReorderStopsIn` / `AddStopIn` |
| `src/trips/repository.py` | `TripRepository` — list/get_with_places, flush-only place insert/delete, sole `insert_edit_event` |
| `src/trips/service.py` | `save_from_state` UoW; `_resolve_base`; ownership/claim/GeoJSON; day surgery; post-save `get_flight_plan` / `list_stay_stretches` behind default-off flags |
| `src/trips/polyline.py` | Pure Google-encoded polyline decode (no package; invalid → `[]`) |
| `src/trips/dependencies.py` | `rate_limit_trip_edit` — user-keyed `{user_id}:trip_edit`; fail-open; dual OK with middleware IP |
| `src/trips/router.py` | CRUD + GeoJSON + claim + four day-edit routes (`require_auth` via rate-limit dep); DELETE require_auth intentional vs guest GET |
| `src/evaluation/models.py` | TripEvaluation |

**Tests:** `tests/core/`, `tests/auth/`, `tests/geo/`, `tests/destinations/` (incl. prepare 200/202/409 floor proof), `tests/places/`, `tests/search/`, `tests/scripts/`, `tests/travel_engine/`, `tests/planner/`, `tests/trips/`, `tests/evaluation/`, `tests/location_intelligence/`, `tests/architecture/` — run `python -m pytest tests/ -v` (DB `wandr_test`)

**Scripts:** `scripts/test_db_conn.py`, `scripts/test_p1_smoke.py`, `scripts/test_p2_smoke.py`, `scripts/test_p4_smoke.py`, `scripts/test_agent.py`, `scripts/test_p6_smoke.py`, `scripts/test_p7_smoke.py`, `scripts/test_geocoder.py`, `scripts/test_overpass.py`, `scripts/seed_destination.py`, `scripts/enrich_places.py`, `scripts/index_places.py`

**Known limitations / TODO (post-P7):** geocoder cache + Nominatim throttle are per-process; empty `REDIS_URL` keeps rate limit + planner cache in-memory (not shared across workers) — set `REDIS_URL` for multi-worker prod. Prod uses **hosted** embeddings (`PLACES_EMBEDDING_BACKEND=hosted`, Gemini via LiteLLM) — dim cutover 384→768 requires Qdrant recreate + `index_places` reindex (see `docs/steps/blueprint_production.md`). Local MiniLM remains `BACKEND=local`. **P7 MVP:** concurrent trip edits are last-write-wins (no row locking). **Cold generate SSE (2026-08-16):** live path emits `preferences_done` / `phase_changed` / terminal `itinerary_done`\|`clarification_needed`\|`error` (incl. `generation_aborted`); router yields `missing_terminal` if no terminal buffered. Default `ROUTING_BACKEND=haversine` (in-process times, Point-only GeoJSON). Set `ROUTING_BACKEND=hybrid` for map LineStrings (haversine times + OSRM fail-soft polylines via `HybridRoutingProvider`); full `osrm` remains optional/spike (pairwise matrix). Trips saved under haversine stay Point-only until regenerate or owner day reoptimize — GeoJSON schema unchanged. Sibling FE OpenSpec: `trip-route-polyline-map`. Proof: destination `458854b1-…` (132 places, tier `limited`) → `itinerary_done` + `trip_id` in ~10s wall (under 45s graph ceiling; public OSRM not required for generate times).

---

## Stubs only (do not assume implemented)

trips HTTP CRUD + GeoJSON/claim **real** (P6.3); planner **HTTP SSE** `/planner/generate` **real** (6.2); planner cache + Redis/in-memory backends **real** (6.4). evaluation HTTP still stub (generation persist + locked flag-only `mark_trip_edited` **real**); `src/auth/dependencies.py` — still step 0.1 placeholders. Planner **tools** + **orchestration** + **graph** + `PlannerService.generate` (5.1–5.14) are **real**. Route geometry (`route_polyline`, schedule polylines) **real** (6.0); shared `populate_leg_polylines` **real** (7.1); TripService day surgery + preserve-order schedule **real** (7.2); trips edit HTTP + user-keyed `rate_limit_trip_edit` **real** (7.3); full edit/replan pytest **real** (7.4); evaluation flag polish **real** (7.5); P7 smoke + context close-out **real** (7.6). Clarification path ends at END without graph `record_evaluation`; service always calls `record_evaluation` after invoke/timeout. Search + enrich/index scripts **real** (P3). `travel_engine/*` through validator **real** (P4). **P7 complete** — do not claim evaluation HTTP done.

**Deployment / frontend notes:** Operator SOP `docs/steps/blueprint_production.md` + VPS log `docs/vps.md` — `.env.production.example`, `ops/*.sh` (migrate / api-only deploy / health; see `ops/prune.md`), `docker-compose.prod.yml` (api required; Caddy optional via profile `proxy`). Live TLS: Cloudflare Tunnel → `127.0.0.1:8000` (do not build on the 1 GB VPS — ship prebuilt image). Root `docker-compose.yml` is **dev-only**. CD: `.github/workflows/deploy.yml` (`workflow_dispatch`). Proxy/tunnel MUST not buffer `/api/v1/planner/generate`. FE: `fetch()` + manual SSE (not `EventSource`); `docs/FE_guide.md`. Public site `https://explorai.online` and `https://www.explorai.online`; API `https://api.explorai.online`. Confirm liveness with `ops/health.sh`.

---

## Live endpoints

> FE stack + API navigation contract: `docs/FE_guide.md` (auth matrix, DTOs, SSE, GeoJSON, error codes). FE build phases: `docs/blueprint_frontend.md` (v1.1).

| Method | Path | Auth |
|--------|------|------|
| GET | `/api/v1/health` | None |
| GET | `/api/v1/auth/google` | None (redirect or not-configured message) |
| GET | `/api/v1/auth/callback` | None (OAuth redirect) |
| GET | `/api/v1/auth/me` | Optional (guest or cookie/Bearer) |
| POST | `/api/v1/auth/logout` | None |
| GET | `/api/v1/destinations/search?q=` | None (public catalog; rate limit 20/min/IP; Nominatim shell on miss — no Overpass) |
| GET | `/api/v1/destinations/resolve?q=` | None (search-first; `kind` destination\|hubs\|ambiguous; 20/min/IP; additive) |
| GET | `/api/v1/destinations/{id}/readiness` | None (`tier` / score / pcts; Qdrant folded into scoring — no `search_available` on wire) |
| POST | `/api/v1/destinations/{id}/prepare` | None (200 ready / 202 preparing; Overpass around stored point; 5/min/IP) |
| GET | `/api/v1/places?destination_id=` | None (paginated; unknown destination → 404) |
| GET | `/api/v1/places/{id}` | None |
| POST | `/api/v1/planner/generate` | Optional (SSE; floor 409 if place_count low; `wandr_session` cookie) |
| GET | `/api/v1/trips` | Required |
| GET | `/api/v1/trips/{id}` | Optional + ownership (guest session or owner) |
| GET | `/api/v1/trips/{id}/geojson` | Public FeatureCollection |
| DELETE | `/api/v1/trips/{id}` | Required + ownership (no anonymous delete) |
| POST | `/api/v1/trips/{id}/claim` | Required + session match + unclaimed |
| PATCH | `/api/v1/trips/{id}/days/{day}/stops/reorder` | Required + owner + `rate_limit_trip_edit` |
| DELETE | `/api/v1/trips/{id}/days/{day}/stops/{place_id}` | Required + owner + `rate_limit_trip_edit` |
| POST | `/api/v1/trips/{id}/days/{day}/stops` | Required + owner + `rate_limit_trip_edit` |
| POST | `/api/v1/trips/{id}/days/{day}/reoptimize` | Required + owner + `rate_limit_trip_edit` |
| GET | `/api/v1/trips/{id}/stays` | Optional + ownership (empty when `LODGING_V1_ENABLED=false`; Nuitée when `NUITEE_STAY_V1_ENABLED` and key are set) |
| GET | `/api/v1/trips/{id}/flight-plan` | Optional + ownership (unavailable when `FLIGHT_PLAN_V1_ENABLED=false`; dated missing origin sets `origin_needed`; sourced fare and schedule when `NUITEE_FLIGHT_V1_ENABLED` and key are set) |
| POST | `/api/v1/trips/{id}/flight-origin` | Optional + ownership (stores typed origin; flag off → 422) |
| GET | `/api/v1/trips/{id}/stay-stretches` | Optional + ownership (empty when `STAY_STRETCH_V1_ENABLED=false`; up to three ranked stay picks per stretch; sourced stay cards when Nuitée is on) |

---

## Local dev quick ref

```bash
docker compose up --build     # PostGIS :5433, Qdrant :6335, Redis :6380, API host :8001 → container :8000 (uvicorn --reload --reload-dir /app/src)
# browser: http://localhost:8001/docs  and  /api/v1/destinations/search?q=Darjeeling
# optional host uvicorn (only while Compose `api` is stopped): uvicorn src.main:app --reload --port 8000
python scripts/test_db_conn.py
python scripts/test_p1_smoke.py
python scripts/test_geocoder.py "Darjeeling"   # needs PYTHONPATH=project root if imports fail
python scripts/test_overpass.py 27.041 88.263 30   # public Overpass may 504; override OVERPASS_API_URL if needed
# in-stack scripts (uses container env / Docker DNS):
# docker compose exec api python scripts/seed_destination.py --destination "Darjeeling" --radius 30
python scripts/seed_destination.py --destination "Darjeeling" --radius 30   # host; idempotent; exit 1 only on geocode miss
python scripts/enrich_places.py --destination "Darjeeling" --limit 0   # LLM required
python scripts/index_places.py --destination "Darjeeling" --limit 0    # Qdrant + embeddings
python scripts/test_p2_smoke.py   # network + commits seed data to dev DB
python scripts/test_p4_smoke.py   # offline Fake travel_engine pipeline
# OPTIONAL_LIVE_OSRM=1 python scripts/test_p4_smoke.py
python scripts/test_p7_smoke.py   # offline Fake trip reorder + TripEditEvent + GeoJSON
# OPTIONAL_LIVE_OSRM=1 python scripts/test_p7_smoke.py
# alembic: script_location=migrations; Compose bind-mounts ./migrations and runs `alembic upgrade head` on start
python -m pytest tests/ -v
```

- `DATABASE_URL=postgresql+asyncpg://wandr:wandr@localhost:5433/wandr` (port **5433**, not 5432) — host tools; Compose `api` overrides to `postgres:5432`
- `QDRANT_URL=http://localhost:6335` — host tools; Compose `api` overrides to `http://qdrant:6333`
- Places collection cutover: `QDRANT_PLACES_COLLECTION=places_v2` (active via `places_collection()`); `SEARCH_SPARSE_ENABLED=false` → dense-only; `SEARCH_FUSION_DIAGNOSTICS=false` → skip diagnostic subqueries; rollback also `QDRANT_PLACES_COLLECTION=places` (keep legacy until soak)
- Live golden harness: `python scripts/run_evals.py --destination darjeeling` (needs `LLM_MODEL` with LiteLLM provider prefix, e.g. `nvidia_nim/...` — bare `deepseek-ai/...` → BadRequestError). PR gate is `python scripts/run_evals.py --destination darjeeling --replay` (no provider call). Baseline stays generate-mode (`evals/baselines/darjeeling.json`); do not `--update-baseline` to hide a fail. 2026-12-02 `--record` then `--replay` ×2 both exited 0, `pass_rate=1.00`. The agent place block is sorted by name so a Qdrant tie does not change the replay hash.
- Empty host `REDIS_URL` keeps in-memory backends for pytest; Compose `api` sets `redis://redis:6379/0` (published **6380**). Optional host uvicorn: `redis://localhost:6380/0`
- Stop any other process on **:8001** before `docker compose up` (port clash on the published API port)
- `.env` must have a **bare** `DATABASE_URL` value — no comment prefix on the same line
- `LLM_API_KEY` is optional for catalog/health boot (defaults empty). Generate/enrich need a real key in `guideagent/.env` (bind-mounted at `/app/.env` plus Compose `env_file`) — not in the Next app. `docker compose down` unbinds `:8001` until `up` and `wandr_api` is healthy. If `wandr_api` is `Exited`/`Restarting` while Postgres is healthy, host `:8001` `ERR_CONNECTION_REFUSED` means the API never bound the published port — `docker logs wandr_api` (`Path doesn't exist: migrations` → local `Dockerfile.dev`/Compose volume; other missing required env), not a Next.js URL bug. Tracking: `docs/issue_solve.md`
- Root `.gitignore` ignores `.env` / `.env.*` (keeps `.env.example`). `.env` is untracked; git history still has old blobs until a separate rewrite
- Geo: `NOMINATIM_BASE_URL`, `OVERPASS_API_URL`, `NOMINATIM_USER_AGENT`, `PLACES_SOURCES` (`overpass` default; optional `opentripmap`,`geoapify`), `OPENTRIPMAP_*`, `GEOAPIFY_*` via `get_settings()`
- Routing: `ROUTING_BACKEND=haversine` (default, in-process, Point-only GeoJSON), `hybrid` (haversine times + OSRM polylines for map LineStrings), or `osrm` + `OSRM_BASE_URL` (live pairwise matrix; spike / self-host)
- Overpass: `read=90s` + retry on 5xx (amendment vs step `read=30`); failure → `[]`

---

## Hard rules (reminder)

See `AGENT.md` for full list. Non-negotiable:

- Router → Service → Repository only
- LLM only via `src/core/llm/client.py`
- Geo only via `src/geo/`
- `travel_engine/` — pure Python, no I/O
- All env via `get_settings()`
- Endpoints return `ApiResponse[T]` or `PaginatedResponse[T]`

---

## After completing a step

Update this file: bump **Last updated**, set **Next step**, mark step ✅ in Progress, add row to Implemented modules if new real code landed. See `.cursorrules`.

Refresh the **developer manual** (`docs/app/documentation.md` + `docs/manual/`) only when a full phase ends **or** every 4–5 validated steps since its “Through step” marker — see `docs/manual/06-maintenance.md`.
