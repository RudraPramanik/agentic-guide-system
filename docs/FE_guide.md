# Wandr — Frontend stack & API integration guide

> **Canonical FE contract** for the Next.js app (sibling of the FastAPI API, not a monorepo).  
> **Phased build bible (v1.1.2 SSOT):** `docs/blueprint.md` (principles, FE AGENT, F0–F7, failure contracts).  
> Live API routes: API repo (`guideagent`) `docs/context.md` → Live endpoints. Update this guide when routes or public DTOs change.

**Non-goals of this document:** changing FastAPI routes; FE hosting/VPS SOP; scaffolding a second Next.js app.

### API contract — source of truth

| Priority | Source | Role |
|----------|--------|------|
| 1 | Live routers + `src/*/schemas.py` (API repo `guideagent`) | Canonical |
| 2 | OpenAPI at `{API}/docs` | Machine-readable companion |
| 3 | API repo (`guideagent`) `docs/context.md` → Live endpoints | Auth matrix checkpoint |
| 4 | **This file** | FE-oriented mirror (stack + navigation) |

If this guide disagrees with Python schemas or `/docs`, **schemas win**. Update the API-contract sections of this file in the same PR (or immediately after) when public routes/DTOs change.

---

## 1. Product & repo relationship

| Repo | Role |
|------|------|
| This repo (`guideagent-frontend`) | Next.js App Router UI + this guide |
| Sibling API repo (`guideagent`) | FastAPI backend |

When the API is reachable at a stable host, the FE switches only:

```bash
NEXT_PUBLIC_API_URL=https://api.example.com   # prod
# NEXT_PUBLIC_API_URL=http://localhost:8000   # local
```

Same build, same screens, same clients — no DB/Redis/LLM env in the frontend.

```
Dev:  Next :3000  ──credentials──▶  uvicorn :8000  ◀── docker compose (PostGIS + Qdrant)
Prod: app.<domain> ──credentials──▶  api.<domain>   ◀── hosted DB / Qdrant / Redis / LLM
```

---

## 2. Locked MVP stack

| Layer | Choice | Role |
|-------|--------|------|
| Framework | Next.js App Router (stable 15/16 line) | RSC + client islands |
| Language | TypeScript (strict) | Required |
| Styling | Tailwind CSS v4 | Utility CSS |
| Components | shadcn/ui | Copy-in primitives |
| Icons | Lucide | Lightweight |
| Motion | Motion | Generate/progress UI motion |
| Forms | React Hook Form + Zod | Client validation |
| Server state | TanStack Query v5 | Destinations, trips, mutations |
| UI state | Zustand (thin) | Wizard / map selection only — not Redux |
| Theme | next-themes | Light/dark (optional) |
| Toasts | Sonner | Errors, claim/edit feedback |
| Dates | date-fns | Lightweight formatting |
| Maps | MapLibre GL JS + MapTiler (see below) | Trip overlay GeoJSON |
| Markdown (optional) | react-markdown + remark-gfm | Day narrative prose only |
| Tests | Vitest + RTL; Playwright smoke | Unit + e2e smoke |
| Lint | ESLint + Prettier | FE repo standards |

### Map stack (explicit)

| Layer | Recommendation |
|-------|----------------|
| Renderer | MapLibre GL JS |
| Tile Provider | MapTiler (free tier) |
| Fallback | OpenStreetMap public tiles (**development only**) |
| Data Format | GeoJSON from FastAPI (`GET /trips/{id}/geojson` — §15) |
| Future | Self-hosted tiles or another provider |

Do **not** use OSM public tiles as the production basemap. Google Maps JS stays deferred as primary SDK (§3).

**Quality (light):** Husky/lint-staged optional. Sentry optional. PostHog deferred.

---

## 3. Deferred / rejected (from generic AI SaaS draft)

| Item | Status | Why |
|------|--------|-----|
| Vercel AI SDK as primary planner client | **Deferred** | Backend SSE is phase/tool progress, not chat tokens |
| Better Auth / NextAuth owning sessions | **Rejected (MVP)** | FastAPI already sets httpOnly cookies |
| Chat / notebook / workspace product shell | **Rejected (MVP)** | Wandr shell is search → generate → trip + map |
| TanStack Table, Recharts/Tremor | **Deferred** | No admin dashboard in MVP |
| WebSockets | **Deferred** | Unidirectional planner SSE is enough |
| File uploads (dropzone, R2/S3) | **Deferred** | No upload APIs |
| Mermaid / LaTeX / heavy code blocks | **Deferred** | Not needed for itinerary narrative |
| Redux | **Rejected** | Overkill vs Query + thin Zustand |
| Google Maps as primary SDK | **Deferred** | MapLibre + GeoJSON matches backend |
| Next.js BFF / rewrites | **Deferred** | Direct browser → API + CORS for MVP |

---

## 4. Environment variables

### Frontend only

| Variable | Example | Notes |
|----------|---------|--------|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | API origin, no trailing slash |
| `NEXT_PUBLIC_MAP_STYLE_URL` | MapTiler style JSON URL (often includes `?key=…`) | **Recommended** basemap for real/staging/prod |
| (optional) OSM / local style URL | Public OSM-compatible style or raster tiles | **Development only** when MapTiler is unset |

Prefer one style URL over scattering keys. If you build the MapTiler URL in code, a `NEXT_PUBLIC_MAPTILER_KEY` is acceptable — still FE-only. Never put MapTiler (or any tile) credentials in backend `.env`.

**Never put in the frontend:** `DATABASE_URL`, `REDIS_URL`, `QDRANT_*`, `LLM_*`, `GEMINI_API_KEY`, `SECRET_KEY`, OAuth client secrets.

### Backend (must match FE host — configured on API, not in Next)

| Variable | Purpose |
|----------|---------|
| `CORS_ALLOWED_ORIGINS` | Must include FE origin (e.g. `["http://localhost:3000"]` or `["https://app.…"]`) — never `*` with cookies. Local: do not copy a Vercel-only list from production into laptop `.env`; that blocks `Origin: http://localhost:3000` even when the API is healthy |
| `GOOGLE_REDIRECT_URI` | API callback URL |
| `GOOGLE_CLIENT_ID` / `SECRET` | OAuth |
| Data plane | `DATABASE_URL`, `QDRANT_*`, `REDIS_URL`, `LLM_*`, embeddings |

Production cookie model (Option A): put `app.` and `api.` under the **same registrable domain** so `SameSite=Lax` works.

---

## 5. Auth, cookies, CORS

FastAPI owns auth. The FE is a **cookie client**.

| Cookie | httpOnly | Purpose |
|--------|----------|---------|
| `wandr_session` | yes | Guest trip ownership |
| `wandr_token` | yes | JWT after Google login |

**Rules:**

1. Every cookie-scoped call MUST use `credentials: "include"`.
2. Do **not** store access tokens in `localStorage` or readable JS cookies.
3. Prefer `GET {API_URL}/api/v1/auth/me` to learn guest vs user.
4. Login: navigate/redirect to `GET {API_URL}/api/v1/auth/google`.
5. Logout: `POST {API_URL}/api/v1/auth/logout` with credentials.
6. After login, keep the same browser session so `wandr_session` still matches for `POST /trips/{id}/claim`.

Local: `localhost:3000` ↔ `localhost:8000` is fine with CORS + Lax. If local `.env` lists only the Vercel origin, the browser will hide catalog responses (`GET /places`, destination search) even though curl to `:8000` works.  
Prod: same registrable domain (`app.` + `api.`).

---

## 6. Response envelopes

Most single-resource JSON endpoints use `ApiResponse[T]`:

```ts
// success
{ success: true, data: T, message?: string }

// error (global handler)
{ success: false, code: string, message: string, details?: object }
```

**Envelope exceptions (branch the client):**

| Response | Shape |
|----------|--------|
| `GET /places`, `GET /trips` | Bare `PaginatedResponse[T]` — **not** wrapped in `ApiResponse` |
| `GET /destinations/search` | `ApiResponse<DestinationOut[]>` (array in `data`) |
| `GET /destinations/resolve` | `ApiResponse<DestinationResolveOut>` (`kind` + destination/hubs/candidates) |
| `GET /trips/{id}/geojson` | Raw GeoJSON `FeatureCollection` — **not** `ApiResponse` |
| `POST /planner/generate` | SSE frames — **not** `ApiResponse` |
| `DELETE /trips/{id}` | HTTP **204** empty body |

Pagination query defaults: `page=1`, `size=20` (`size` max 100). See §14 for `PaginatedResponse` fields.

Build one shared `lib/api/client.ts` that:

- prefixes `NEXT_PUBLIC_API_URL`
- sets `credentials: "include"`
- parses success/error envelopes
- has separate parsers for pagination / GeoJSON / SSE
- throws typed errors on `success: false` or non-OK HTTP

---

## 7. Planner SSE contract

Endpoint: `POST /api/v1/planner/generate`  
Auth: **Optional** (guest via `wandr_session`; sets/creates session cookie on response).  
Body: `PlanRequest` — see §14.

**Do not use** the browser `EventSource` API — it is GET-only.

Use `fetch` + `ReadableStream` and parse frames:

```
event: <name>
data: <json>

```

### Progress vs terminal

| Kind | Events |
|------|--------|
| Progress | `preferences_done`, `phase_changed`, `tool_started`, `tool_done`, `tool_batch_done`, `validation_done`, … |
| Terminal (buffer until end; exactly one yielded) | `itinerary_done`, `error`, `clarification_needed` |

**Pre-stream failure:** destination `place_count` below planner floor → HTTP **409** `{ success: false, code: "destination_not_ready", … }` — **no SSE**. Call `POST /destinations/{id}/prepare` and poll readiness; do not treat this as missing login.

**Cache replay:** may emit `preferences_done` / `phase_changed` / `itinerary_done` **without** `tool_started` / `tool_done`. Treat missing tool events as normal.

**After success:** prefer navigating to the trip via `trip_id` on `itinerary_done`, then `GET /trips/{id}` (+ `/geojson`). Do not treat the full SSE itinerary blob as the long-term UI model.

### Representative `data` keys (illustrative)

| Event | Typical `data` |
|-------|----------------|
| `preferences_done` | `{ interests, budget, days, include_offbeat, include_trekking }` |
| `phase_changed` | `{ phase: string, from_cache?: boolean }` |
| `tool_done` | `{ name: string, ok: boolean, code?: string \| null, ms: number }` |
| `tool_batch_done` | `{}` (may accompany state internally; FE can show “batch done”) |
| `itinerary_done` | `{ itinerary?, days?, from_cache?, trip_id?, accommodation_label? }` — `trip_id` added after save |
| `error` | `{ code: "generation_timeout" \| "graph_recursion_limit" \| "run_in_progress" \| string }` |
| `clarification_needed` | question / clarification payload (terminal; no trip save) |

Ignore unknown event names (log in dev). Spec catalog may include `tool_started` / `validation_done` even when a given run omits them.

### Run id and idempotency

Optional header `Idempotency-Key` (1–128 characters). When the server flag `RUN_TRACKING_ENABLED` is on, a repeat of the same key for the same owner returns the original run: `itinerary_done` with the saved `trip_id`, or one `error` frame. An in-progress duplicate is `error` / `run_in_progress` and does not start a second generate. There is no cancel route. Disconnect of the stream is what stops an in-flight generate.

While the flag is on, every SSE `data` object includes `run_id`. Event names stay the same. While the flag is off, `run_id` is absent and a second submit can save a second trip.

Poll `GET /api/v1/planner/runs/{run_id}` (`ApiResponse`). Guest cookie `wandr_session` must match the run; a signed-in caller must own it (or match the session when the run is still anonymous). Unknown id is **404**. Wrong owner is **403**. The body is `run_id`, `status`, `failure_code`, `trip_id`, `created_at`, `updated_at`. It omits the idempotency key, input hash, and session id. GET works after the flag is turned off for rows that already exist.

Proxy note (prod): reverse proxy must not buffer this path (see API repo (`guideagent`) `docs/context.md` / production blueprint).

Optional later: Vercel AI SDK only if you add a true chat surface — **not** as the MVP planner client.

---

## 8. Domain API modules ↔ live endpoints (auth matrix)

Organize `lib/api/` by Wandr domains (not Chat/Notebook/Workspace).  
Auth vocabulary: **None** | **Optional** | **Required** (+ ownership notes).

### Ops

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| GET | `/api/v1/health` | None | Smoke / ops |

### `auth`

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| GET | `/api/v1/auth/google` | None | Start OAuth (redirect or not-configured message) |
| GET | `/api/v1/auth/callback` | None | Google → API only; see §11 gap |
| GET | `/api/v1/auth/me` | Optional | Guest or cookie/Bearer → `AuthMeResponse` |
| POST | `/api/v1/auth/logout` | None | Clears cookies; use `credentials: "include"` |

### `destinations`

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| GET | `/api/v1/destinations/search?q=` | None | `q` min length 2; rate limit **20/min/IP**; `ApiResponse<DestinationOut[]>`. **Does not scrape Overpass** — a new place may return `place_count=0` |
| GET | `/api/v1/destinations/resolve?q=` | None | Search-first resolve; `ApiResponse<DestinationResolveOut>`; `kind`: `destination` \| `hubs` \| `ambiguous`. Country/region → hub HITL (do not plan on centroid). Rate limit **20/min/IP**. Additive — search unchanged |
| GET | `/api/v1/destinations/{id}/readiness` | None | `DestinationReadinessOut` — use `tier` / score / pcts (not a `search_available` field) |
| GET | `/api/v1/destinations/{id}/media` | None | `ApiResponse<{ area_name: string \| null; items: PlaceMedia[] }>`. Area/city hero photo (Wikimedia by Wikidata id; optional Pexels stock). Unknown id → 404; empty `items` when unresolved, on provider failure/timeout/cooldown, or `MEDIA_ENRICH_ENABLED=false` (never 5xx). Any item with `source="pexels"` MUST be labelled as a stock photo, not the place. Not folded into `DestinationOut`. Resolves lazily on first read (up to `MEDIA_AREA_BUDGET_SECONDS`); later reads are cached. |
| POST | `/api/v1/destinations/{id}/prepare` | None | Overpass seed kickoff; `ApiResponse<DestinationPrepareOut>`; HTTP **200** `status=ready` if already at planner floor; HTTP **202** `status=preparing` if scrape started/in-flight. Optional body `{ radius_km?: number }` (default 30, max 50). Rate limit **5/min/IP**. Country/region polygons are out of scope (point + radius only). Same-country POI filter applies (tagged cross-border POIs dropped) |

### `places`

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| GET | `/api/v1/places?destination_id=` | None | Bare `PaginatedResponse<PlaceOut>`; unknown destination → 404. Omits `category=lodging`. No media field on `PlaceOut`. |
| GET | `/api/v1/places/{id}` | None | `ApiResponse<PlaceOut>` |
| GET | `/api/v1/places/{id}/media` | None | Slice 9.5. `ApiResponse<PlaceMedia[]>`. Empty when unresolved or `MEDIA_ENRICH_ENABLED=false`. Not folded into `PlaceOut`. |

### `locations` (Slice 3.5 — dark when `LOCATION_V2_ENABLED=false`)

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| POST | `/api/v1/locations/search` | None | Body `{ query }` (2–200 chars). `ApiResponse<LocationResolution>`. **HTTP 404** when the flag is off (do not call Nominatim). Does **not** upsert destinations. Rate limit **20/min/IP** (same budget as destinations search). |
| POST | `/api/v1/locations/resolve` | None | Body `{ query, provider?, provider_id? }`. Without provider id → library auto-resolve (may be `ambiguous`). With provider id → confirms that candidate only (`anchor_not_confirmed` if missing). 404 when flag off. |
| POST | `/api/v1/locations/search-area` | None | Body `{ anchor, radius_km?, polygon_geojson? }`. Returns `SearchArea`. 422 `oversized_admin` / `invalid_polygon` / `invalid_coordinates`. 404 when flag off. |

**Compose-page contract (3.6):** Home and explore still use `GET /api/v1/destinations/resolve` to obtain `destination_id`. After that id is chosen, `/generate` may show a location panel when search does not 404: candidate list with **type labels**, selected anchor, editable radius only for radius/map-pin strategies, text preview of strategy / radius / `fallback_used` / description. **Anchor ≠ trip base** — never copy anchor lat/lng into `base_lat`/`base_lng`. Omit optional generate fields when search 404s.

### `planner`

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| POST | `/api/v1/planner/generate` | Optional | SSE; floor 409 `destination_not_ready`; sets `wandr_session`; planner rate limit **10/min**. Optional `Idempotency-Key`. `run_id` on frames only when run tracking is on |
| GET | `/api/v1/planner/runs/{run_id}` | Optional + ownership | `ApiResponse`; 404 unknown, 403 wrong owner. No rate limit. No cancel route |

### `trips`

| Method | Path | Auth | Notes |
|--------|------|------|-------|
| GET | `/api/v1/trips` | Required | Bare `PaginatedResponse<TripOut>` for authenticated user |
| GET | `/api/v1/trips/{id}` | Optional + ownership | Guest session **or** owner |
| GET | `/api/v1/trips/{id}/geojson` | None (public) | Raw `FeatureCollection` — see §15 |
| DELETE | `/api/v1/trips/{id}` | Required + ownership | **No anonymous delete**; HTTP 204 |
| POST | `/api/v1/trips/{id}/claim` | Required | Session must match; unclaimed only |
| PATCH | `/api/v1/trips/{id}/days/{day}/stops/reorder` | Required + owner | Body `ReorderStopsIn`; trip-edit rate limit |
| DELETE | `/api/v1/trips/{id}/days/{day}/stops/{place_id}` | Required + owner | Trip-edit rate limit |
| POST | `/api/v1/trips/{id}/days/{day}/stops` | Required + owner | Body `AddStopIn`; trip-edit rate limit |
| POST | `/api/v1/trips/{id}/days/{day}/reoptimize` | Required + owner | Trip-edit rate limit |
| GET | `/api/v1/trips/{id}/stays` | Optional + ownership | Slice 9.2. `ApiResponse<{ suggestions: LodgingSuggestion[]; fallback_used: boolean }>`. Empty when `LODGING_V1_ENABLED=false`. Suggestions are not stops and have no booking URL. `price_status` stays `unknown` unless a lodging source returned a total. Optional sourced fields: `photo_url`, `star_rating`, `price_total`, `price_currency`, `quote_kind` (`sandbox` when the source marks a sandbox quote, otherwise `live` when a total is present). Nuitée runs only when `NUITEE_STAY_V1_ENABLED` and `NUITEE_API_KEY` are set; otherwise OSM lodging. |
| GET | `/api/v1/trips/{id}/flight-plan` | Optional + ownership | `ApiResponse<TripFlightPlanOut>`. Flag off or no start date: `available=false`, `enabled=false`. Dated flag-on with unresolved origin: `enabled=true`, `origin_needed=true`, `available=false`. Stored origin wins over IP. When `NUITEE_FLIGHT_V1_ENABLED` and `NUITEE_API_KEY` are set, a resolved dated plan may include sourced `fare_total`, `fare_currency`, and per-leg `flight_number`, `airline`, `departure_at`, `arrival_at`, and `connection_airports`. Missing facts keep `fare_status`, `flight_number_status`, and `schedule_status` at `unknown`. No booking URL or offer id. Generate does not call this read. |
| POST | `/api/v1/trips/{id}/flight-origin` | Optional + ownership | Body `{ "origin": "<city, airport, or IATA>" }`. Returns updated `TripFlightPlanOut`. Unreadable origin → 422 `origin_unresolved`. Flag off → 422 `flight_plan_unavailable`. |
| GET | `/api/v1/trips/{id}/stay-stretches` | Optional + ownership | `ApiResponse<TripStayStretchesOut>`. Empty when `STAY_STRETCH_V1_ENABLED=false`. Each 10 km day stretch keeps `stay` as the first ranked hotel and `stays` with up to three ranked hotels. When prices exist, one pick is the lowest sourced stay total. Stays are not stops. Stretch stays use the same sourced card fields as `/stays`. |
| POST | `/api/v1/trips/{id}/stays/{place_id}/base` | Required + owner | Slice 9.3. Confirm one suggestion as trip base and reoptimize routed days. 404 when flag off or place not in current stay suggestions or stretch picks. Optional body `{ expected_version? }` + `If-Match` when canonical V2 is on. Trip-edit rate limit. |
| GET | `/api/v1/trips/{id}/media` | Optional + ownership | Slice 9.5. `ApiResponse<{ place_id; items: PlaceMedia[] }[]>`. Routed stops only. Empty items when unresolved or `MEDIA_ENRICH_ENABLED=false`. |

Wrap each module with TanStack Query hooks (`useQuery` / `useMutation` + invalidation on edit/claim).

**Evaluation HTTP** is still stub on the backend — do **not** invent FE screens or `lib/api/evaluation` modules that call it.

---

## 9. MVP screen flow

```
[Search destination]   (any place; may be a geocoded shell with place_count=0)
        ↓
[Readiness] tier / score / place_count / enriched_pct / indexed_pct / message
        ↓
[Prepare] POST /destinations/{id}/prepare  →  200 ready | 202 preparing
        ↓
[Poll readiness] every ~2s, up to ~120s; first sparse poll is NOT failure
        ↓
[Compose] raw_input (+ optional days / base)   when place_count meets planner floor
        ↓
[Generating…] SSE phase/tool progress   (guest OK — no Google login)
        ↓
[Trip] day list + MapLibre (GeoJSON / polylines)  via trip_id + wandr_session
        ↓
[Edit] reorder / add / remove / reoptimize   (auth)
        ↓
[Claim] after Google login                   (auth + wandr_session)
```

Search does **not** load POIs. Empty readiness (score 0 / places 0) is expected for a new place until prepare finishes. Poll `GET /destinations/{id}/readiness` until `place_count` is at least the planner floor (API default **10**, `PLANNER_ABSOLUTE_MIN_PLACES`) or until the client timeout — then show “not enough places”, not a login or SSE error.

HTTP **409** `destination_not_ready` on generate means the place floor is unmet (call prepare / keep polling). It is **not** an auth failure and **not** an SSE client bug. Guests generate and open `GET /trips/{id}` without Google login; `GET /trips` list still requires login.

Do **not** use the default ~20s JSON client timeout as a hang on prepare — prepare returns 202 quickly. Gate generate on `place_count` (and still handle 409). There is **no** `search_available` boolean on the readiness JSON — Qdrant availability is folded into scoring / `indexed_pct` server-side.

This is **not** a multi-turn chat notebook as the primary shell. Progress UI should surface planner phases/tools; the durable artifact is the **trip**.

---

## 10. Local verification loop

In the **API** repo (`guideagent`):

```bash
docker compose up --build     # PostGIS :5433, Qdrant :6335, Redis :6380, API :8000
# Catalog/health boot without LLM_API_KEY. Generate/enrich need a real key in guideagent/.env
# Health: http://localhost:8000/api/v1/health
# CORS includes http://localhost:3000
```

If the sibling FE shows `net::ERR_CONNECTION_REFUSED` to `:8000` (e.g. `/api/v1/destinations/search`), the API process is not listening. `docker compose ps` / `docker logs wandr_api` — usually other missing required env (`SECRET_KEY`, `DATABASE_URL`, `NOMINATIM_USER_AGENT`), not an empty `LLM_API_KEY` (catalog boots without it). That is not a Next.js `NEXT_PUBLIC_API_URL` bug. Unused font preload warnings on `:3000` are unrelated. If the API is healthy but Chrome shows `net::ERR_EMPTY_RESPONSE`, the connection dropped (Nominatim miss vs 20s abort, or uvicorn reload) — search now 404s after `SEARCH_GEOCODE_TIMEOUT_SECONDS`. See `docs/issue_solve.md`.

Optional host uvicorn: stop Compose `api` first, then `uvicorn src.main:app --reload --port 8000`.

In the **FE** repo:

```bash
# .env.local — never put LLM_* / DATABASE_URL here
NEXT_PUBLIC_API_URL=http://localhost:8000

npm run dev   # http://localhost:3000
```

Happy path: search → prepare (if `place_count` is below the floor) → poll readiness → generate → open trip → map from `/geojson`.

---

## 11. OAuth return to app

Google redirects to the **API** (`GOOGLE_REDIRECT_URI=…/api/v1/auth/callback`). On success the API sets `wandr_token` and **redirects** to `{FRONTEND_URL}/auth/done` (default `http://localhost:3000/auth/done`). Failures redirect to `{FRONTEND_URL}/auth/error?reason=…`.

When `FRONTEND_URL` is empty, success falls back to JSON + Set-Cookie on the API host (local debugging only).

### Google Cloud Console checklist

1. Create an OAuth 2.0 **Web application** client.
2. **Authorized redirect URI:** must match `GOOGLE_REDIRECT_URI` exactly (dev: `http://localhost:8000/api/v1/auth/callback`; prod: `https://<api-host>/api/v1/auth/callback`).
3. Copy **Client ID** and **Client secret** into backend `.env` as `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET`.
4. Set `FRONTEND_URL` to the Next.js origin (dev: `http://localhost:3000`; prod: `https://<app-host>`).
5. Ensure `CORS_ALLOWED_ORIGINS` includes the frontend origin (never `*` with credentials).

The frontend `/auth/done` page re-probes `GET /api/v1/auth/me` and navigates into the app. Login and signup are the same flow (OAuth upsert creates the user on first sign-in).

---

## 12. Suggested FE repo layout (feature-first)

```
app/                    # App Router routes
components/
  ui/                   # shadcn
  map/
  generate/             # SSE progress
features/
  auth/
  destinations/
  planner/
  trips/
hooks/
lib/
  api/                  # auth, destinations, places, planner, trips + client.ts
  sse/                  # planner stream parser
  utils/
store/                  # zustand UI stores
types/
providers/              # QueryClient, theme, toaster
```

Prefer feature folders over dumping everything under `components/` as the app grows.

---

## 13. Checklist before pointing FE at production API

- [ ] API HTTPS up; health OK  
- [ ] Destination seeded/indexed on **prod** data plane  
- [ ] `CORS_ALLOWED_ORIGINS` includes prod FE origin  
- [ ] `app.` + `api.` same registrable domain (Option A)  
- [ ] SSE path not buffered by proxy  
- [ ] FE `NEXT_PUBLIC_API_URL` set to API origin  
- [ ] OAuth redirect URIs updated (and ideally `FRONTEND_URL` bounce landed)

---

## 14. DTO sketches (TypeScript mirrors)

> **Illustrative mirrors** of `src/*/schemas.py` + `src/core/responses.py` / `pagination.py`.  
> Field names match the backend. If drift appears, **Python schemas + `/docs` win**.

```ts
// Envelopes
type ApiResponse<T> = {
  success: true;
  data: T;
  message?: string | null;
};

type ErrorResponse = {
  success: false;
  code: string;
  message: string;
  details?: Record<string, unknown> | null;
};

type PaginatedResponse<T> = {
  items: T[];
  total: number;
  page: number;
  size: number;
  pages: number;
  has_next: boolean;
  has_prev: boolean;
};

// Query: page >= 1 (default 1), size 1..100 (default 20)

// Auth — src/auth/schemas.py
type UserOut = {
  id: string; // UUID
  email: string;
  name: string;
  avatar_url: string | null;
  is_active: boolean;
  created_at: string; // ISO datetime
};

type AuthMeResponse = {
  is_guest: boolean;
  session_id: string;
  user: UserOut | null;
};

// Destinations — src/destinations/schemas.py
type DestinationOut = {
  id: string;
  name: string;
  country: string;
  display_name: string;
  lat: number;
  lng: number;
  place_count: number;
  created_at: string;
};

type DestinationReadinessOut = {
  destination_id: string;
  score: number;
  tier: "ready" | "limited" | "sparse";
  place_count: number;
  enriched_pct: number;
  indexed_pct: number;
  message: string | null;
};

type PrepareIn = {
  radius_km?: number | null; // default 30, max 50 (km around the geocoded point)
};

type DestinationPrepareOut = {
  destination_id: string;
  status: "ready" | "preparing";
  place_count: number;
};

type DestinationResolveOut = {
  kind: "destination" | "hubs" | "ambiguous";
  destination: DestinationOut | null;
  hubs: DestinationOut[];
  candidates: DestinationOut[];
  query: string;
  message: string | null;
};

// Places — src/places/schemas.py
type PlaceOut = {
  id: string;
  osm_id: string;
  name: string;
  category: string;
  tags: Record<string, unknown>;
  summary: string | null;
  lat: number;
  lng: number;
  destination_id: string;
  created_at: string;
};

// Planner — src/planner/schemas.py
type DiscoveryAnchorIn = {
  canonical_name: string;
  location_type: string;
  lat: number;
  lng: number;
  provider: "nominatim" | "catalog" | "user";
  query?: string | null;
  provider_id?: string | null;
};

type PlanRequest = {
  destination_id: string;
  raw_input: string; // min length 1
  days?: number | null;
  base_lat?: number | null; // trip base / route start — not the discovery anchor
  base_lng?: number | null;
  accommodation_label?: string | null; // display-only; not a Trip column
  travel_dates?: string | null; // free-text range; unreadable supplied dates → clarification_needed
  origin?: string | null; // free-text city, airport, or IATA; unreadable supplied origin → clarification_needed
  discovery_anchor?: DiscoveryAnchorIn | null; // ignored when LOCATION_V2_ENABLED=false
  radius_km?: number | null; // ignored when flag off; clamped server-side when on
};

// Trips — src/trips/schemas.py
type TripStatus = "draft" | "complete" | "failed";

type TripPlaceOut = {
  id: string;
  place_id: string;
  day_number: number;
  order_in_day: number;
  travel_time_min: number;
  visit_duration_min: number;
  suggested_start_time: string | null;
  arrival_note: string | null;
  polyline: string | null;
  // Present only when CANONICAL_TRIP_V2_ENABLED is true. Absent on flag-off JSON.
  stop_status?: "confirmed" | "suggested" | "removed" | "user_added";
  geometry_provenance?: "osrm" | "haversine_estimate" | "none" | null;
  name: string | null;
  lat: number | null;
  lng: number | null;
};

type TripOut = {
  id: string;
  user_id: string | null;
  session_id: string;
  destination_id: string;
  days: number;
  start_date?: string; // ISO date; omitted when the trip has no validated range
  end_date?: string;
  preferences: Record<string, unknown>; // may include base_lat/base_lng
  // Present only when non-null (flag-on located trips). Absent on legacy rows.
  discovery_anchor?: Record<string, unknown>;
  search_area?: Record<string, unknown>;
  status: TripStatus;
  // Present only when CANONICAL_TRIP_V2_ENABLED is true. Also sent as ETag `"<version>"`.
  version?: number;
  created_at: string;
  updated_at: string;
  places: TripPlaceOut[]; // may be empty on list endpoints; flag on includes suggested and removed
};

type ReorderStopsIn = { place_ids: string[]; expected_version?: number | null };
type AddStopIn = { place_id: string; expected_version?: number | null };
```

---

## 15. GeoJSON map contract (`GET /trips/{id}/geojson`)

Itinerary overlay data for MapLibre (basemap tiles are MapTiler / OSM-dev — §2). Public raw GeoJSON (not `ApiResponse`). Built by `TripService.build_geojson`.

```ts
type TripGeoJson = {
  type: "FeatureCollection";
  features: Array<TripPointFeature | TripLineFeature>;
};

// Point — stop markers (coordinates are GeoJSON [lng, lat])
type TripPointFeature = {
  type: "Feature";
  geometry: { type: "Point"; coordinates: [number, number] }; // [lng, lat]
  properties: {
    name: string | null;
    day: number;
    order: number;
    suggested_start_time: string | null;
    place_id: string;
    trip_place_id: string;
  };
};

// LineString — concatenated day legs when polylines decode
type TripLineFeature = {
  type: "Feature";
  geometry: { type: "LineString"; coordinates: [number, number][] };
  properties: {
    day: number;
    trip_id: string;
    // Present only when CANONICAL_TRIP_V2_ENABLED is true and the line is a real road route.
    geometry_provenance?: "osrm";
  };
};
```

MapLibre: use Point features for markers; LineString features for day routes. Missing polylines → points only (never invent coordinates). A line is a road when `geometry_provenance` is `osrm` or the property is absent (flag-off lines). Do not draw a LineString for `haversine_estimate` or `none`.

**Canonical trip (`CANONICAL_TRIP_V2_ENABLED`, default false):** one id space. `places[].place_id` and GeoJSON `properties.place_id` are the place. `places[].id` and `properties.trip_place_id` are the stop row. Routed stops are `confirmed` and `user_added`. Flag on, GeoJSON points are routed rows only; a day LineString is emitted only when every routed leg that day is `osrm` and decodes, with `geometry_provenance: "osrm"`. A mixed day is points only. Suggested and removed rows stay on `TripOut.places` and are omitted from the map. Flag off JSON omits `version`, `stop_status`, and `geometry_provenance`, and GeoJSON stays points plus concatenated lines with no provenance property.

**Optimistic edits:** when `version` is a number, send it as `If-Match: "<version>"` on the four day-edit routes. Do not also send `expected_version` in the JSON body. Success responses set `ETag` to the new quoted version. `409` `trip_version_conflict` means a stale edit; refetch the trip and GeoJSON. A legacy client that omits the version still succeeds and the server increments `version`. Flag off ignores `If-Match` and does not change `version`.

**Backend routing for lines:** `TripPlace.polyline` is populated at generate/edit via `RoutingProvider.route_polyline`. Default `ROUTING_BACKEND=haversine` yields Point-only GeoJSON. Operators who want road routes set `ROUTING_BACKEND=hybrid` (in-process travel times + OSRM geometry; fail-soft → still Point-only). Full `osrm` is optional/spike. Existing trips stay Point-only until regenerate or owner day reoptimize. `build_geojson` remains decode-only (no network I/O). FE sibling OpenSpec: `v83-slice-6-6-trip-map-selection`.

---

## 16. Error codes & rate limits (UX)

### HTTP / JSON `ErrorResponse.code` (branch toasts on these)

| Code | Typical HTTP | When |
|------|--------------|------|
| `destination_not_ready` | 409 | Generate refused — not enough places (prepare / poll; not login or SSE) |
| `not_found` | 404 | Unknown destination / place / trip |
| `unauthorized` | 401 | Missing/invalid auth where Required |
| `forbidden` | 403 | Ownership / claim failure |
| `rate_limit_exceeded` | 429 | Middleware or trip-edit limiter |
| `validation_error` | 422 | Bad query/body |
| `trip_edit_validation_failed` | 422 | Day edit failed validation; trip unchanged |
| `lodging_suggestion_not_found` | 404 | Stay confirm: lodging flag off, or `place_id` not in the current suggestion set |
| `version_header_mismatch` | 422 | `If-Match` and body `expected_version` both set and unequal; no mutation |
| `invalid_if_match` | 422 | `If-Match` is not a quoted integer version |
| `stop_already_on_trip` | 409 | Place is already a routed stop |
| `trip_version_conflict` | 409 | Flag on, `If-Match` or `expected_version` ≠ `trips.version`; no edit event. Refetch trip + GeoJSON |
| `stop_not_found_on_day` | 404 | Place is not a routed stop on that day |
| `external_service_error` | 502 | Upstream geo/etc. |
| `llm_unavailable` | 503 | LLM gateway down |
| `db_unavailable` | 503 | DB health |
| `internal_error` | 500 | Unhandled |

Also handle non-JSON failures (network, CORS, proxy buffering on SSE).

### SSE terminal `error` codes

| Code | Meaning |
|------|---------|
| `generation_timeout` | Graph hit `PLANNER_GENERATION_TIMEOUT_SECONDS` |
| `graph_recursion_limit` | Recursion bound exceeded |
| `generation_capacity_reached` | The daily LLM spend cap is reached, so no new generation starts. Payload `{ code, retry_after_seconds, run_id? }`. `retry_after_seconds` is the whole seconds until the next UTC day (at least 1). Only a fresh generation is refused; a cache hit or an idempotent replay of an earlier key still succeeds. Additive: unknown codes already fall through to the generic error path. |

`generation_capacity_reached` is a normal, expected outcome and not a fault. Show a "try again later" message and do not auto-retry before `retry_after_seconds`. The cap is off by default (`DAILY_SPEND_CAP_ENABLED`), so most environments never emit it.

### UX-visible rate limits (defaults from settings / context)

| Route | Limit (default) |
|-------|-----------------|
| `GET /destinations/search` | **20/min/IP** |
| `GET /destinations/resolve` | **20/min/IP** |
| `POST /destinations/{id}/prepare` | **5/min/IP** (IP-keyed; not the search path table) |
| `POST /planner/generate` | **10/min** |
| Trip day-edit routes | **20/min** (trip-edit limiter) |
| Default API paths | 60/min (middleware default) |

Exact numbers are config-driven (`RATE_LIMIT_*` in settings); treat the table as UX guidance and re-check `/docs` or settings if limits feel wrong.

---

*Source decisions: OpenSpec changes `frontend-stack-guide`, `fe-api-contract-guide`, `fe-guide-map-tiles` (API repo history). The earlier brainstorm draft is not a file in this repo.*
