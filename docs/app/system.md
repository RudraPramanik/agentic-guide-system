# Wandr Backend — System Context

> **All-in-one backend architecture overview** (modular monolith, phase-gated tool-loop agent)—shape + guidebook + light FE consumption hints. Not a step changelog and not a second FE bible.
> Guardrails: [`AGENT.md`](../../AGENT.md). Step progress / stubs / live routes: [`docs/context.md`](../context.md). Build contracts: [`docs/blueprint_final.md`](../blueprint_final.md) (P0–P7), [`docs/v2_blueprint.md`](../v2_blueprint.md) (v7), [`docs/steps/wandr_blueprint_version8.md`](../steps/wandr_blueprint_version8.md) (v8.3 **target plan** — not as-built). Slice ADRs/ops: [`docs/v8.2/`](../v8.2/). Patterns: [`docs/app/lld.md`](lld.md). Wire DTOs / auth matrix: [`docs/FE_guide.md`](../FE_guide.md). Package versions: `requirements.txt`.

## What Wandr Does

Wandr generates structured multi-day travel itineraries. Users describe preferences in natural language; the backend:

1. Resolves destinations and checks data readiness (catalog search / prepare / readiness)
2. Searches and ranks places (hybrid dense + sparse RRF, with dense-only kill-switch)
3. Builds routes and day schedules via deterministic `travel_engine` logic
4. Orchestrates via a bounded LangGraph agent with typed, phase-gated tools
5. Writes narrative copy via LLM (outside the tool loop)
6. Persists trips (including day edit/replan) and records every generation/edit for evaluation
7. Optionally (flag-gated, default off) enriches after save: suggested stays, credited **stop** photos, and destination **area** hero photos — **never** inside the generate SSE ceiling

**Core principle:** structure from code, narrative from LLM. Place IDs, coordinates, stop order, times, prices, and availability never come from free-form LLM output. **Default path today** is the P7/v7 generate path; v8.3 V2 surfaces exist behind kill-switch flags that default **false**.

## Architecture Overview

```
Client (HTTP/SSE)
    │
    ├─ [LOCATION_V2_ENABLED] POST /locations/* ──► location_intelligence
    │
    ▼
FastAPI Routers          ← ApiResponse[T] / PaginatedResponse[T]; CORS; request-ID + rate limits
    │
    ▼
Domain Services          ← business logic, orchestration
    │
    ├──► Repositories    ← SQLAlchemy async, PostGIS
    ├──► travel_engine/  ← pure Python, no I/O (RoutingProvider injected; V2 normalizer/findings flag-gated)
    ├──► planner/tools/  ← TOOL_REGISTRY + execute_tool(); apply_tool_result sole state writer
    ├──► planner/runs/   ← [RUN_TRACKING_ENABLED] run status + idempotency
    ├──► planner/reasoning/ ← [REASONING_LAYER_ENABLED] optional; ADR-013 stay off
    ├──► location_intelligence/ ← [LOCATION_V2_ENABLED] resolve / search area
    ├──► geo/            ← Nominatim, Overpass (+ optional POI sources), OSRM; geo/media/ (+ area helpers)
    ├──► search/         ← Qdrant (places_v2 named vectors) + embeddings (+ sparse/RRF)
    ├──► core/llm/       ← LiteLLM gateway (only LLM entry point)
    ├──► core/cache/     ← CacheBackend (Redis or in-memory)
    └──► evaluation/     ← generation persist + mark_trip_edited + offline judge (HTTP still stub)

After trip exists (outside generate / planner graph) — [MEDIA_ENRICH_ENABLED] / [LODGING_V1_ENABLED]:
    ├─ suggested stays (not route stops)
    ├─ credited stop photos (GET /places|trips/…/media; attribution required)
    └─ destination area hero (GET /destinations/{id}/media; lazy resolve; ADR-018)
```

## Default path vs V2 paths

| Path | When | Notes |
|------|------|-------|
| **Default generate** | All V2 flags false (current defaults) | Legacy destination_id + base prefs; haversine routing default; P7 edits |
| Location V2 | `LOCATION_V2_ENABLED` | Discovery anchor / search area; locations HTTP; else 404 |
| Engine V2 | `TRAVEL_ENGINE_V2_ENABLED` | Normalizer, evidence scoring, schedule V2, return-to-base; Slice 4 exit **unclaimed** |
| Validator enforce | `VALIDATOR_V2_ENFORCE` | Critical findings block publish when on; default shadows only |
| Canonical trip | `CANONICAL_TRIP_V2_ENABLED` | One ID space + wire fields / GeoJSON provenance when on |
| Run tracking | `RUN_TRACKING_ENABLED` | Idempotency + `run_id` on SSE + `GET …/runs/{run_id}` |
| Reasoning | `REASONING_LAYER_ENABLED` (+ shadow rate) | Code real; **ADR-013 stay off** — not shipped |
| Stays / media | `LODGING_V1_ENABLED` / `MEDIA_ENRICH_ENABLED` | Post-save only; stays are not stops; area + stop media sibling reads |
| Offline judge | `EVALUATION_JUDGE_ENABLED` | Harness sample only — never request-path gate |
| Daily spend cap | `DAILY_SPEND_CAP_ENABLED` (default false) | When on, fresh generate may terminal `generation_capacity_reached` (see FE_guide) |

Do not advance production flags casually — Slice 8 flag enablement / measured latency·cost still open in `docs/context.md`.

## Repository Layout

| Path | Role |
|------|------|
| `src/config.py` | Env SSOT via `get_settings()` (incl. v8 kill-switch flags) |
| `src/core/` | DB, security/JWT, middleware, cache, observability, LLM gateway, envelopes |
| `src/auth/` | Google OAuth + JWT cookie/Bearer; user upsert |
| `src/destinations/` | Catalog search/resolve, readiness (optional Readiness V2), public prepare; sibling area media |
| `src/location_intelligence/` | Resolve / search-area / map pins; flag-gated HTTP |
| `src/places/` | POI storage, enrich, HTTP list/get; sibling stop media resolve |
| `src/trips/` | Persist from planner state; CRUD / GeoJSON / claim; day edits; stays + trip media siblings |
| `src/planner/` | Tools + LangGraph + `PlannerService.generate` + SSE `/generate` + MVP cache |
| `src/planner/runs/` | Run tracking + idempotency (writes only when flag on) |
| `src/planner/reasoning/` | Optional reasoner/critic wrappers; ship-gated |
| `src/travel_engine/` | Pure select / allocate / optimize / schedule / validate + V2 normalizer/findings |
| `src/geo/` | Geocoder, Overpass (+ multi-source), OSRM; `geo/media/` facade + area / optional Pexels |
| `src/search/` | Embeddings, sparse encode, Qdrant client, hybrid `search_places` |
| `src/evaluation/` | Generation persist + edit flags + scorers + offline judge — **no evaluation HTTP** |
| `scripts/` | Seed / enrich / index / smokes / `run_evals.py` / `compare_reasoning.py` |
| `tests/` | Pytest per domain + `tests/architecture/` + `tests/location_intelligence/` |
| `.github/workflows/` | CI (pytest + image build); deploy is `workflow_dispatch` |

## Request Path

1. Middleware: CORS → request logging (`X-Request-ID`) → rate limits (path + IP; Redis or in-memory).
2. Router validates input, applies auth deps (`require_auth` / `optional_auth`), returns `ApiResponse[T]` or `PaginatedResponse[T]` only (planner generate is SSE).
3. Service owns business rules and UoW commits; repository is flush-only CRUD (soft-delete aware where applicable).
4. External I/O only via gateways (`geo/`, `core/llm/`, Qdrant client) with timeouts, tenacity retry, and named fallbacks.
5. Global handlers map `WandrError` → `ErrorResponse`; unhandled → generic 500 (traceback logged).

## Planner (tool-loop agent)

- **Phases + tools:** `AgentPhase` / `PHASE_TOOLS`; 12-tool `TOOL_REGISTRY`; phase-gated `execute_tool`. Tools return `ToolResult` only; `apply_tool_result` is the sole TravelState writer from tools.
- **Graph:** `parse_preferences` → agent ↔ tool_executor loop → `write_narrative` bookend, then END. `PlannerService.generate` persists the one evaluation row per generation (there is no graph evaluation node). Agent sets `pending_tool_calls` only; `tool_executor_node` is the sole `execute_tool` caller. Stuck-detector and tool-call ceiling bound the loop.
- **HTTP:** `POST /api/v1/planner/generate` SSE — readiness floor (409), absolute timeout ceiling (≤ 45s), terminal buffer → `TripService.save_from_state` + `trip_id`. Optional auth + `wandr_session` cookie. Clients use `fetch()` + ReadableStream SSE (not `EventSource`); proxies must not buffer this path. When spend cap is on, fresh generate may end with `generation_capacity_reached` (no auto-retry; cache/idempotent replay may still succeed).
- **Runs:** when `RUN_TRACKING_ENABLED`, additive `run_id` on SSE frames + `GET /api/v1/planner/runs/{run_id}`; status transitions are code-owned.
- **Cache:** MVP planner cache via `CacheBackend`; cache hit still persists a new trip (reasoning / engine flag fingerprint may affect key when those layers are considered).
- **Reasoning:** optional post-terminal notes / shadow sampler via `planner/reasoning/` — not registry tools; ADR-013 keeps ship off.

## Location intelligence (flag-gated)

- Library: candidate merge, type/confidence resolve, search-area builder (`src/location_intelligence/`).
- Planner integration: SearchArea constrains retrieval when `LOCATION_V2_ENABLED`.
- HTTP: `POST /api/v1/locations/search|resolve|search-area` — **404 when flag off**; does not upsert destinations. Wire contract: `docs/FE_guide.md`.

## Search and place knowledge

- Enrich places (`PLACE_TAG_VOCAB`) → index into Qdrant. Lodging category excluded from place list / readiness / enrich / index when Slice 9 paths apply.
- Active collection via `places_collection()` — typically `places_v2` with named `dense` + `bm25` vectors and hybrid RRF (`SEARCH_SPARSE_ENABLED` kill-switch → dense-only).
- Optional fusion diagnostics into `tool_trace` (`SEARCH_FUSION_DIAGNOSTICS`).
- Embeddings: local MiniLM or hosted via LiteLLM (`PLACES_EMBEDDING_BACKEND`).
- Readiness V2 (distribution/diversity) behind `READINESS_V2_ENABLED` (default false).

## Travel engine V2 (flag-gated)

- Still **pure Python** — no LLM/network/DB. Tools inject `v2_enabled`.
- Additive: `candidate_normalizer`, evidence-aware scoring, schedule V2 buffers/hours, return-to-base legs, structured `ValidationFinding`s (`findings.py`).
- `VALIDATOR_V2_ENFORCE` default false → shadow findings; critical findings never overridden by a judge.
- Slice 4 golden-improvement exit gate **not claimed**.

## Routing backends

`get_routing_provider()` selects on `ROUTING_BACKEND`:

| Value | Matrix / times | Polylines / GeoJSON |
| ----- | -------------- | ------------------- |
| `haversine` (default) | In-process haversine × factor | Point-only GeoJSON |
| `hybrid` | Haversine times | OSRM fail-soft polylines → map LineStrings |
| `osrm` | Live pairwise OSRM matrix | Live polylines (spike / self-host) |

`travel_engine` stays pure; times and polylines are injected. Shared `populate_leg_polylines` used by optimize and day reoptimize.

## Trips and canonical identity

- **Generate path:** `save_from_state` UoW from planner terminal state (ownership / guest session).
- **HTTP:** list/get/delete, public GeoJSON, claim, plus four day-edit routes with owner auth + user-keyed `rate_limit_trip_edit`.
- **Edits:** TripService day surgery + preserve-order schedule; `TripEditEvent` + `EvaluationService.mark_trip_edited` in the same UoW. Concurrent edits are last-write-wins (MVP) unless canonical optimistic fields are on.
- **Canonical V2** (`CANONICAL_TRIP_V2_ENABLED`, default false): one ID space for cards/markers/GeoJSON/edits; additive wire fields (`stop_status`, `version`, `geometry_provenance`) when on — see `docs/FE_guide.md`.

## Guidebook enrich (post-save)

- **Never** inside `POST /planner/generate` (architecture guard G16). Flag: `MEDIA_ENRICH_ENABLED` / `LODGING_V1_ENABLED` (both default **false**).
- **Stays** (`LODGING_V1_ENABLED`): `GET /trips/{id}/stays`, optional `POST …/stays/{place_id}/base` to set trip base. Suggestions are lodging places, not route stops; price/availability stay `unknown`. ADR: `docs/v8.2/adr/015-lodging-source.md`.
- **Stop media** (`MEDIA_ENRICH_ENABLED`): `src/geo/media/` facade (OSM → Wikimedia → OpenTripMap); sibling `GET /places/{id}/media`, `GET /trips/{id}/media` (routed stops; trip read budgeted). Attribution required or do not show; no media field on `PlaceOut`. Stops never show `pexels`. ADR: `docs/v8.2/adr/016-place-media.md`.
- **Area media** (`MEDIA_ENRICH_ENABLED`): sibling `GET /destinations/{id}/media` → `{ area_name, items }` (lazy resolve / cache on destination columns; empty when unresolved, cooldown, or flag off — not 5xx). Identity via OSM → Wikidata / en-wiki lead (hero size rule); optional Pexels stock only after Wikimedia miss and only when key + `pexels` in `MEDIA_SOURCES` + host allowlist — **clients must label `source=pexels` as stock**. ADR: `docs/v8.2/adr/018-destination-area-media.md`.
- Wire detail: [`docs/FE_guide.md`](../FE_guide.md).

## Frontend client hints

Overview only — how the Next.js app consumes this API. Full DTOs / auth matrix / FE env live in [`docs/FE_guide.md`](../FE_guide.md) and the FE repo docs.

- Cookie session: browser calls use `credentials: "include"` (`wandr_session` / `wandr_token` owned by the API).
- Planner generate: `POST` + `fetch` + ReadableStream SSE parsing — **not** browser `EventSource`. Abort on navigate-away. Optional run poll when `run_id` present and tracking is on.
- Trip map: Points + LineStrings from `GET /trips/{id}/geojson` only — never invent coordinates. Basemap style URLs are tiles only (optional street | satellite/hybrid on the FE); they are not route geometry. Style/tile failure → collapse map; day list stays usable (list-first).
- Trip hero imagery order: destination area media → first routed stop photo → labelled stock (`pexels`) → category illustration. Credits / attribution required or do not show the photo.
- Explore / places catalog: list places by `destination_id`; media is not on `PlaceOut`.

## Observability and evals

- **Logging:** structlog (`configure_logging` / `get_logger`); request-id contextvars.
- **Tracing:** `get_tracer()` → Langfuse when keys set, else `NoOpTracer`. Parent generate trace + tool spans around `PlannerService.generate` (fail-soft).
- **Usage:** `LLMUsage` / `TravelState.token_usage` through the LLM gateway.
- **Golden harness:** `evals/` + `scripts/run_evals.py` + `src/evaluation/scorers.py`; PR gate `--replay`; schema-v2 suite in context. Offline judge samples after scoring when flagged — never gates the request path.
- **Ops / drills:** `docs/v8.2/` (dashboards, rollout checklist, drill log, ADR-017). Operator drills recorded; measured latency/cost cells and production flag enablement still open in context — no flags advanced.

## Local Development Infrastructure

`docker-compose.yml` is **dev-only** (never production):

| Service | Typical host port | Purpose |
| ------- | ----------------- | ------- |
| `wandr_postgres` | 5433 | PostGIS |
| `wandr_qdrant` | 6335 / 6336 | Vector search |
| Redis | 6380 | Rate limit + planner cache (Compose API injects `redis://redis:6379/0`) |
| `wandr_api` | 8001 | Host publish of container port 8000; uvicorn reload (`--reload-dir` src) |

Empty host `REDIS_URL` keeps rate limit + planner cache **in-memory** (fine for pytest / single-process host uvicorn; not shared across workers). Compose API sets Redis; optional host uvicorn: `redis://localhost:6380/0`.

Production uses hosted services + `docker-compose.prod.yml` / `ops/*.sh` — see [`docs/steps/blueprint_production.md`](../steps/blueprint_production.md).

```bash
docker compose up --build
# Health: http://localhost:8001/api/v1/health
# OpenAPI: http://localhost:8001/docs
```

Host URLs: Postgres `…@localhost:5433/wandr`, Qdrant `http://localhost:6335`. `LLM_API_KEY` optional for catalog/health; required for generate/enrich.

## Configuration

All env access through `get_settings()` — never `os.environ.get()` in feature code. Key groups: Core, Database, Vector search / hybrid flags, Cache (`REDIS_URL`), LLM (+ optional daily spend cap), Planner bounds / timeout, Observability (`LANGFUSE_*`), Geo (`PLACES_SOURCES`, Nominatim/Overpass/OSRM), media (`MEDIA_SOURCES`, `MEDIA_ALLOWED_HOSTS`, `MEDIA_AREA_BUDGET_SECONDS`, optional `PEXELS_API_KEY`), CORS, routing (`ROUTING_BACKEND`), and v8 kill-switches (`RUN_TRACKING_ENABLED`, `LOCATION_V2_ENABLED`, `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`, `REASONING_LAYER_ENABLED`, `LODGING_V1_ENABLED`, `MEDIA_ENRICH_ENABLED`, `EVALUATION_JUDGE_ENABLED`). See `.env.example`.

## HTTP surface (summary)

Registered under `/api/v1`: health, auth, destinations (search / resolve / readiness / prepare + sibling **area media**), places (list/get + sibling stop media), planner `POST /generate` (SSE) + optional `GET /planner/runs/{run_id}`, locations (flag-gated; 404 when off), trips (CRUD / GeoJSON / claim / day edits + sibling stays / trip media).

Full auth matrix and DTOs: [`docs/FE_guide.md`](../FE_guide.md). Checkpoint table: [`docs/context.md`](../context.md) → Live endpoints (FE_guide may list flag-gated siblings ahead of that table — trust FE_guide + Implemented modules for those).

## Stubs and open gates

| Item | Status |
| ---- | ------ |
| Evaluation HTTP | Stub — generation persist + `mark_trip_edited` are real |
| `src/auth/dependencies.py` | Still step 0.1 placeholders (real auth deps live under `core/security`) |
| V6.2 / V6.3 (embedding bump / cross-encoder) | Deferred — not retrieval-dominant |
| Graph `record_evaluation` node | Removed: `PlannerService.generate` is the single evaluation writer for every terminal path (including cancel) |
| Slice 4 exit gate | Unclaimed |
| ADR-013 reasoning ship | Stay off |
| Slice 8 | Operator drills recorded; measured latency/cost and production flag enablement still open — no flags advanced |
| All V2 / guidebook / judge / spend-cap flags | Default **false** |

Do not invent public APIs for stub rows. Do not claim gates closed when context says open.

## Build status (rollup)

**P0–P7 + v7 V0–V6.1 ✅.** V6.2/V6.3 deferred. **v8.3:** code for Slices 1–7 and 9 (incl. area media) is in-tree behind flags; Slice 8 evidence/ops continue — flags stay off. **Public hosts:** site `https://explorai.online` and `https://www.explorai.online`; API `https://api.explorai.online` (prod image `wandr-api:cac9a79` as of 2026-12-14; Cloudflare Tunnel → loopback; api-only compose). Liveness: `ops/health.sh`.

Step-level Progress and Implemented modules live only in [`docs/context.md`](../context.md) — do not treat this file as a changelog. Target architecture sequence: [`wandr_blueprint_version8.md`](../steps/wandr_blueprint_version8.md).

## Key Constraints for AI Agents

1. Read `AGENT.md` first; then `docs/context.md` for what is real vs stub
2. All env via `get_settings()`
3. Router → Service → Repository only
4. External calls behind gateways with timeout, retry, and named fallback
5. Record evaluation on every planner generation (and edits via trip edit UoW)
6. New packages → `requirements.txt` with a why-comment
7. Prefer this doc for architecture shape + guidebook/FE hints; prefer `context.md` for “is it built?”; prefer FE_guide for wire DTOs
8. Never treat the v8 blueprint as as-built over `context.md`
