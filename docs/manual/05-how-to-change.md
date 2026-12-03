# 05 — How to change (recipes)

**Up:** [Developer Manual index](../app/documentation.md) · **Prev:** [04-imports](04-imports-and-wiring.md)

Each recipe lists **first files to open**. Follow [`AGENT.md`](../../AGENT.md). Prefer an OpenSpec change (`/opsx:propose`) for non-trivial work — see [`docs/spec.md`](../spec.md).

---

## I want a new environment variable

1. Add field + default on `Settings` in `src/config.py`  
2. Document in `.env.example`  
3. Read only via `get_settings()` — **never** `os.environ.get()` in feature code  
4. Restart / clear `get_settings` cache in long-lived processes if testing overrides  

---

## I want a new HTTP endpoint

Assume domain package already has (or you create) router → service → repository:

1. **Schema** — Pydantic in `src/<domain>/schemas.py`  
2. **Repository** — extend `BaseRepository` in `src/<domain>/repository.py` (DB only)  
3. **Service** — orchestration in `src/<domain>/service.py`  
4. **Router** — FastAPI routes; depend on service + `get_db` / auth deps  
5. Return `ApiResponse[T]` or `PaginatedResponse[T]` — no raw dicts  
6. Register router in `src/main.py` (`include_router`)  
7. Update `docs/context.md` Live endpoints when validated  

**Wrong:** SQL in the router, or calling Nominatim from the service without going through `src/geo/`.

---

## I want to call Nominatim or Overpass

1. Open `src/geo/geocoder.py` or `src/geo/overpass.py`  
2. Call `geocode()` / `fetch_pois()` from a **service or script**  
3. Handle `None` / `[]` fallbacks — never assume success  
4. Do **not** construct OverpassQL or Nominatim URLs elsewhere  
5. Validate with `scripts/test_geocoder.py` / `scripts/test_overpass.py`  
6. If public Overpass is down, override `OVERPASS_API_URL` (see context.md)  

OSRM: use `src/geo/osrm.py` → `get_route()` (never call OSRM HTTP outside `geo/`).

---

## I want to understand destination readiness

1. Pure formula lives in `src/destinations/readiness.py` (`compute_readiness`) — no DB/HTTP  
2. Service loads the destination, passes `search_available=is_qdrant_available()` (live since P3.6), maps to `DestinationReadinessOut`  
3. HTTP: `GET /api/v1/destinations/{id}/readiness`  
4. **Volume vs score:** `place_count >= 50` is a seed/Overpass volume floor only. Unenriched limited-band (`tier=limited`, `score >= 0.35`) needs `place_count >= 88` minimum; prefer `>= 100` for exact score `0.4`. `compute_readiness(50, 0, 0, False)` is **sparse** (`score=0.2`)  
5. Enrichment / Qdrant indexing (P3) flips enrichment/index inputs; readiness itself still stays pure — only the `search_available` flag comes from the search client  

---

## I want to enrich or index places (P3)

1. Enrich: `python scripts/enrich_places.py --destination "Darjeeling" --limit 0` (LLM via `core/llm` only)  
2. Index: `python scripts/index_places.py --destination "Darjeeling" --limit 0` (Qdrant + MiniLM; needs `docker compose` Qdrant on :6335)  
3. Open `PlaceService.enrich_place` and `search/places_index.py` — do not call litellm or Qdrant HTTP outside those modules  
4. Migration `places.enriched_tags` must be applied (004) before enrich writes  

**Wrong:** importing sentence-transformers or qdrant-client from a router, or skipping savepoints on batch enrich.

---

## I want to seed a destination (or write another batch script)

1. Run it: `python scripts/seed_destination.py --destination "Darjeeling" --radius 30` (idempotent); use `--radius 50` if you need ~100+ places for readiness `limited` band (volume ≥50 alone is not enough)  
2. Read `scripts/seed_destination.py` as the batch template: geo gateway → repositories → single commit at the end  
3. Wrap each item in `async with session.begin_nested()` so one bad row rolls back to its savepoint instead of aborting the whole transaction  
4. Log skips (`log.warning("seed.poi_failed", ...)`) and keep going — only a fatal precondition (geocode miss) exits non-zero  
5. Keep the per-item loop in a plain importable function (`seed_places` / `seed_destination_into`) so tests can inject a session without the CLI  
6. Scripts commit; repositories only flush  

**Wrong:** calling httpx/Overpass directly from a script, or letting one failed row abort the batch.

---

## I want a new database table / column

1. Edit or add SQLAlchemy model under the right package (`models.py`) using mixins from `core/database/base.py`  
2. Ensure `alembic/env.py` imports the model  
3. `alembic revision --autogenerate -m "..."` then review the migration  
4. `alembic upgrade head` (not at app startup)  
5. Add repository methods as needed; keep writes flush-only unless a service intentionally commits  

---

## I want to require login on a route

1. Use `Depends(require_auth)` from `src/core/security/permissions.py`  
2. For optional guest+user: `optional_auth` (see auth `/me`)  
3. Tokens: Bearer header or `wandr_token` cookie — don’t invent a third scheme without design  

---

## I want to call an LLM

1. Only `from src.core.llm.client import chat_completion` (or `chat_with_tools`)  
2. Never import `litellm` / vendor SDKs elsewhere  
3. Don’t ask the model for place IDs, lat/lng, or schedule times  

---

## I want to use travel_engine (P4)

1. Import pure functions from `src/travel_engine/` only — **no** geo/DB/LLM inside that package  
2. Inject travel times via a `RoutingProvider` (tests: Fake; app: `OsrmRoutingProvider`)  
3. Proof offline: `python scripts/test_p4_smoke.py` (optional `OPTIONAL_LIVE_OSRM=1`)  
4. Planner tools call travel_engine internally — do not re-implement ranking/routing in graph nodes  

---

## I want to work on the planner graph (P5)

1. Tools: `src/planner/tools/` — bodies return `ToolResult` only; state writes via `apply_tool_result`  
2. Agent node sets `pending_tool_calls` only — **never** call `execute_tool` from `agent.py`  
3. `tool_executor_node` is the sole `execute_tool` caller; `ToolContext` from `config["configurable"]`  
4. Compile via `get_compiled_graph()` — do not bind per-request closures onto the compiled graph  
5. Verify: `python -m pytest tests/planner -v`  

---

## I want to call planner generate (SSE)

1. Endpoint: `POST /api/v1/planner/generate` (optional auth; `wandr_session` cookie for guest ownership)  
2. Client: use POST `fetch()` + manual SSE parsing — native `EventSource` is GET-only  
3. Reverse proxy: disable response buffering (`proxy_buffering off;` for nginx)  
4. Floor: low `place_count` → 409 `destination_not_ready`  
5. On success the stream ends with a terminal event that includes `trip_id` (persist always runs, including cache hits)  
6. After login: `POST /api/v1/trips/{id}/claim` with matching `wandr_session`  
7. Empty `REDIS_URL` → in-memory rate limit + planner cache (not shared across workers); set `REDIS_URL` for multi-worker  

---

## I want to edit a trip day (P7)

1. Auth required + ownership; routes under `/api/v1/trips/{id}/days/{day}/…`  
2. Ops: reorder stops, remove stop, add stop, reoptimize day — see `docs/context.md` Live endpoints  
3. User-keyed `rate_limit_trip_edit` (fail-open); dual OK with middleware IP limits  
4. Proof: `python scripts/test_p7_smoke.py` (+ optional live OSRM)  

**Still stub:** evaluation HTTP — do not invent list/detail evaluation APIs.

---

## I want live Langfuse traces / token visualization

1. Set `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in `.env` (via `get_settings()` — never invent new env accessors)  
2. Optional `LANGFUSE_HOST` (default EU `https://cloud.langfuse.com`; `LANGFUSE_BASE_URL` works as alias)  
3. Empty keys → `NoOpTracer`; generate behavior unchanged; no Langfuse network traffic  
4. With keys: each `PlannerService.generate` opens one parent trace with first-class `session_id` (and `user_id` when authenticated); LiteLLM calls nest generation observations under that trace; tools emit post-hoc spans from `tool_trace`  
5. Verify: `python scripts/prove_langfuse.py` (keys set) or one generate → Langfuse **Traces** + **Sessions** views  
6. Token totals also land in `trip_evaluations.token_usage` (Postgres) regardless of Langfuse  
7. Cost ($) — use Langfuse model pricing in their UI; Wandr does not compute USD  

---

## I want to run golden evals (accuracy / regression)

1. Offline harness: `python scripts/run_evals.py --destination darjeeling`  
2. PR / CI gate: `python scripts/run_evals.py --destination darjeeling --replay` (no live provider)  
3. Writes `evals/runs/<ts>-<sha>.json`; diffs baselines under `evals/baselines/`  
4. `--update-baseline` only when intentionally freezing a new gate  
5. Pass_rate / case reasons live in those JSON files + CLI — **not** inside Langfuse  
6. Live path needs `LLM_API_KEY` + indexed destination; replay uses fixtures  
7. Offline judge sample (after scoring) respects `EVALUATION_JUDGE_ENABLED` (default false → `skipped`); judge never gates the request path  

**Still stub:** evaluation HTTP — do not invent list/detail evaluation APIs.

---

## I want to understand or toggle a v8 kill-switch flag

1. Flags live only on `Settings` in `src/config.py` — read via `get_settings()`  
2. Document / default in `.env.example` (defaults are **false** for V2 / guidebook / judge / reasoning)  
3. Dual path: flag off → legacy behavior; flag on → V2 path  
4. Do **not** enable production flags without Slice 8 / rollout notes (`docs/v8.2/`, `docs/context.md`)  
5. Key names: `RUN_TRACKING_ENABLED`, `LOCATION_V2_ENABLED`, `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`, `REASONING_LAYER_ENABLED`, `LODGING_V1_ENABLED`, `MEDIA_ENRICH_ENABLED`, `EVALUATION_JUDGE_ENABLED`  

---

## I want to poll planner run status

1. Requires `RUN_TRACKING_ENABLED=true` for new writes; `run_id` appears on SSE frames when on  
2. Poll `GET /api/v1/planner/runs/{run_id}` (`ApiResponse`) — ownership/session rules in `docs/FE_guide.md`  
3. Status transitions are code-owned (`planner/runs/`); LLM never sets status  
4. No cancel route  

---

## I want to call locations HTTP

1. Only when `LOCATION_V2_ENABLED=true`; otherwise routes return **404** (do not call Nominatim from FE expecting them)  
2. `POST /api/v1/locations/search|resolve|search-area` — DTOs in `docs/FE_guide.md`  
3. Does **not** upsert destinations; rate limit shares destinations search budget  
4. Library code: `src/location_intelligence/`  

---

## I want suggested stays or stop photos (Slice 9)

1. **After** the trip exists — never from inside `POST /planner/generate`  
2. Stays: `GET /api/v1/trips/{id}/stays` when `LODGING_V1_ENABLED`; confirm base via `POST …/stays/{place_id}/base`  
3. Suggestions are lodging places, **not** route stops; price/availability stay `unknown`  
4. Media: `GET /api/v1/places/{id}/media` and `GET /api/v1/trips/{id}/media` when `MEDIA_ENRICH_ENABLED`  
5. Facade: `src/geo/media/`; attribution required or do not show; not a field on `PlaceOut`  
6. Wire details: `docs/FE_guide.md`; ADRs under `docs/v8.2/adr/`  

---

## I want to work on trips HTTP

1. Router → Service → Repository only (`src/trips/`)  
2. Ownership: guest session or owner for GET; DELETE requires auth + ownership  
3. Public GeoJSON: `GET /api/v1/trips/{id}/geojson`  
4. Persist path from planner: `TripService.save_from_state` (UoW) — trips service must not import `PlannerService`  

---

## I want to run validation / tests

```bash
docker compose up -d
# set PYTHONPATH to repo root if needed
python scripts/test_db_conn.py
python scripts/test_p1_smoke.py
python scripts/test_geocoder.py "Darjeeling"
python scripts/test_overpass.py 27.041 88.263 30
python scripts/seed_destination.py --destination "Darjeeling" --radius 30
python scripts/enrich_places.py --destination "Darjeeling" --limit 0   # LLM required
python scripts/index_places.py --destination "Darjeeling" --limit 0    # Qdrant + embeddings
python -m pytest tests/ -v
python scripts/test_p2_smoke.py   # network + commits seed data to the development DB
python scripts/test_p4_smoke.py   # offline Fake travel_engine pipeline
python scripts/test_agent.py      # P5 agent smoke (needs LLM_*)
python scripts/test_p6_smoke.py   # P6 SSE + trips + cache
python scripts/test_p7_smoke.py   # P7 day edits + TripEditEvent
python scripts/run_evals.py --destination darjeeling
uvicorn src.main:app --reload
```

Focused packages: `python -m pytest tests/geo tests/destinations tests/places tests/scripts tests/search tests/travel_engine tests/planner tests/trips tests/evaluation tests/location_intelligence tests/architecture tests/core -v`.

Replay gate example: `python scripts/run_evals.py --destination darjeeling --replay`.

DB URL uses port **5433** locally — see `docs/context.md`.

---

## I want to know if something is already built

1. Check **Implemented modules** and **Stubs only** in `docs/context.md`  
2. If stub (~1 line), don’t design callers against imaginary APIs  
3. For behavior contracts of shipped slices, see `openspec/specs/`  

Next: [06 — Maintenance](06-maintenance.md)
