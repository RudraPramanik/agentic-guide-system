# 02 — Layers & AI boundary

**Up:** [Developer Manual index](../app/documentation.md) · **Prev:** [01-orientation](01-orientation.md)

Hard rules live in [`AGENT.md`](../../AGENT.md). This page explains **why** the layers exist.

---

## Request path (implemented today)

```text
Client
  │
  ▼
Middleware (outer → inner as registered)
  RequestLoggingMiddleware   ← X-Request-ID, latency logs
  RateLimitMiddleware        ← per-IP limits (fail-open)
  │
  ▼
Router  (auth / destinations / locations* / places / planner / trips, /api/v1/health)
  │  returns ApiResponse[T] or PaginatedResponse[T] (planner generate is SSE)
  ▼
Service (e.g. AuthService, PlannerService, TripService, LocationIntelligenceService)
  │  business logic, orchestration, external HTTP (OAuth)
  ▼
Repository (e.g. UserRepository → BaseRepository)
  │  SQLAlchemy async, flush-only writes
  ▼
Postgres / PostGIS
```

`*` locations HTTP returns **404** when `LOCATION_V2_ENABLED=false` (default).

**Why this order?**

| Layer | Owns | Must not |
|-------|------|----------|
| Router | HTTP shape, auth deps, status codes | Touch DB / SQLAlchemy sessions for business writes directly |
| Service | Use-cases, retries for domain externals (e.g. Google) | Be imported by repositories |
| Repository | Queries, upserts, soft-delete awareness | Know about FastAPI Request / HTTP |

---

## Cross-cutting “core”

| Concern | Module | Why it exists |
|---------|--------|---------------|
| Settings | `src/config.py` → `get_settings()` | Single env access; no scattered `os.environ` |
| Logging | `src/core/observability/logging.py` | Structured logs + request context |
| Tracing | `src/core/observability/tracing.py` | Optional OpenTelemetry / Langfuse hooks |
| Errors | `src/core/exceptions.py` | `WandrError` tree → global handlers in `main.py` |
| Envelope | `src/core/responses.py` | Consistent JSON success/error shape |
| Pagination | `src/core/pagination.py` | Shared page params / responses |
| JWT / deps | `src/core/security/*` | Tokens + `require_auth` / `optional_auth` |
| DB | `src/core/database/*` | Engine, session, mixins, `BaseRepository` |
| Cache | `src/core/cache/backends.py` | `CacheBackend`; Redis or in-memory via `REDIS_URL` |
| Rate limit | `src/core/middleware/rate_limit.py` | Path table; Redis/InMemory backends; fail-open |

---

## Geo gateway layer

External map providers are **unstable and rate-limited**. All Nominatim / Overpass / OSRM / media traffic stays in `src/geo/`:

| File | Status | Public entry | Failure behavior |
|------|--------|--------------|------------------|
| `geo/schemas.py` | Real | DTOs: `GeocodedPlace`, `RawPOI`, `RouteResult` | — |
| `geo/geocoder.py` | Real | `geocode(query)` | returns `None` |
| `geo/overpass.py` | Real | `fetch_pois(lat, lng, radius_km)` | returns `[]` |
| `geo/osrm.py` | Real | `get_route(waypoints)` | haversine × 1.4 fallback; never raises httpx |
| `geo/media/` | Real | place media facade (OSM → Wikimedia → OpenTripMap) | empty list / no show without attribution |

**Why a gateway?** Callers never build OverpassQL or Nominatim URLs. Resilience (timeouts, tenacity, fallbacks) lives in one place.

---

## AI / LLM boundary (critical)

```text
❌  Anywhere else importing litellm / groq / openai
✅  src/core/llm/client.py  →  chat_completion / chat_with_tools / embed_texts
```

**Product rule:**

- LLM may help with **narrative / language** and (flag-gated) qualitative reasoning notes.  
- LLM must **not** invent place IDs, coordinates, stop order, clock times, prices, or availability — those come from DB, geo, `travel_engine`, and planner tools.  
- Critical validator findings are never overridden by a judge or agent.  
- Optional `planner/reasoning/` uses `chat_completion` only; it is **not** in `TOOL_REGISTRY`; ADR-013 keeps ship off.

Today: LLM client is real; **`travel_engine` is real**; **planner tools + graph + SSE generate are real**; trips HTTP + day edits are real; Langfuse tracing + token usage + golden evals are real (empty Langfuse keys = NoOp). Still not built: evaluation HTTP. Stays/media are real code but **post-save** and flag-gated — never inside generate.

---

## Deterministic vs LLM

| Kind of work | Where | I/O? |
|--------------|-------|------|
| Ranking days, travel times, validation | `travel_engine/` (real; V2 behind flag) | **No** network/DB/LLM — pure Python; routing times injected |
| Location resolve / search area | `location_intelligence/` (flag) | Geo/catalog reads only |
| Tool side effects (search, route, persist) | `planner/tools/` + domain services | Yes, via gateways/services |
| Agent orchestration | `planner/graph` agent↔tool_executor | LLM decide; executor runs tools |
| SSE generate + persist | `planner/router` + `PlannerService` + `trips/service` | Yes |
| Optional reasoner/critic | `planner/reasoning/` (ship-gated) | Yes via `chat_completion` only |
| Prose for the itinerary | `write_narrative` via `core/llm` **outside** the tool loop | Yes |
| Suggested stays / stop photos | trips/places + `geo/media/` **after save** | Yes — not in generate |

---

## Flag dual-path (v8)

Most v8 behavior is a **kill-switch dual path**: flag off → legacy path; flag on → V2 path. Defaults are **false**. See [`docs/app/system.md`](../app/system.md) flag table and `.env.example`. Do not enable production flags without reading Slice 8 / rollout notes in `docs/v8.2/` and `docs/context.md`.

Next: [03 — Module map](03-module-map.md)
