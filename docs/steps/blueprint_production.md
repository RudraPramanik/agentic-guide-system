# Wandr — Production deploy blueprint (VPS + hosted services)

> **Scope:** Backend API on a VPS. Postgres/PostGIS, Qdrant, Redis, chat LLM, and place embeddings are **hosted** (env URLs/keys).  
> **Not in scope:** workers/queues, self-hosted DB/Qdrant/Redis on the box, frontend hosting, multi-worker scale-out.  
> **Dev infra:** root `docker-compose.yml` (PostGIS + Qdrant + Redis + API) is **local development only** — never use it as the production data plane.

**OpenSpec change:** `prod-align-v8-ram-safe` (extends `production-vps-deploy`)  
**Image:** `Dockerfile` + `requirements-prod.txt` (no MiniLM/torch)  
**Compose:** `docker-compose.prod.yml` — **api required**; on-box Caddy optional (`profile: proxy`)  
**Env template:** `.env.production.example` → copy to `.env.production` on VPS (never commit)  
**Ops:** ship image → `ops/migrate.sh` → `ops/deploy.sh` (api only) → `ops/health.sh` → prune (`ops/prune.md`)

---

## Topology

**Live explorai (Oracle ~1 GB):** Cloudflare Tunnel terminates TLS and forwards to the API on loopback. Caddy is **not** required on the box.

```
                    HTTPS api.explorai.online
                            │
                    Cloudflare Tunnel
                            │
┌───────────────────────────┼───────────────────────────┐
│  Oracle VPS (~1 GB RAM)   ▼                           │
│                 http://127.0.0.1:8000                  │
│                 ┌─────────────────┐                   │
│                 │ wandr-api       │  uvicorn --workers 1│
│                 │ (Docker)        │                   │
└────────────┬────┴─────┬──────────┴─────┬──────────────┘
             │          │                │
             ▼          ▼                ▼
      Hosted PostGIS  Qdrant Cloud   Hosted Redis
      (Neon/…)                       (Upstash/…)
             │
             ▼
      LiteLLM: chat (LLM_*) + Gemini embeddings (GEMINI_API_KEY)
      Public geo: Nominatim / Overpass / OSRM (override via env later)
```

**Optional alternate:** on-box Caddy/nginx on :443 (compose profile `proxy` / `WANDR_ENABLE_CADDY=1`) when you are not using a tunnel. Prefer tunnel on 1 GB hosts.

---

## Non-goals (do not add during this deploy)

- Redis/Celery/arq workers or moving planner off the API process  
- Running Postgres, Qdrant, or Redis containers on the VPS  
- Baking MiniLM into the image (prod uses **hosted** embeddings)  
- Frontend / same-domain app UI (API + OAuth callback only for now)  
- Enabling v8 kill-switch flags on a routine code cutover (keep prod defaults unless a separate flag rollout is approved)

---

## 1. Presetup — accounts & APIs to create

| # | Service | Create | Paste into env |
|---|---------|--------|----------------|
| 1 | **PostGIS host** (Neon / Supabase / …) | Project + database with **PostGIS** enabled; async-friendly connection string | `DATABASE_URL` (`postgresql+asyncpg://…`) |
| 2 | **Qdrant Cloud** | Cluster URL + API key | `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_PLACES_COLLECTION` |
| 3 | **Redis** (Upstash / …) | Redis URL (`rediss://` if TLS) | `REDIS_URL` |
| 4 | **Chat LLM** | Provider API key (NIM / Groq / Gemini chat / …) | `LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE` (if needed) |
| 5 | **Gemini embeddings** | Google AI Studio / Gemini API key | `GEMINI_API_KEY`; model in `PLACES_EMBEDDING_MODEL` |
| 6 | **Google OAuth** | Web client; authorized redirect URI | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` |
| 7 | **DNS + TLS edge** | Hostname for API — Cloudflare Tunnel to `127.0.0.1:8000` **or** A/AAAA + on-box Caddy | `WANDR_API_HOST`; CORS + OAuth host |
| 8 | (Optional) Langfuse | Public/secret keys | `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` |

---

## 2. Env vars to populate (production)

Create `.env.production` on the VPS from `.env.production.example` (never commit secrets).

| Variable | Prod value |
|----------|------------|
| `ENVIRONMENT` | `production` |
| `DEBUG` | `false` |
| `SECRET_KEY` | strong random string |
| `DATABASE_URL` | hosted PostGIS `postgresql+asyncpg://…` |
| `QDRANT_URL` | Qdrant Cloud URL |
| `QDRANT_API_KEY` | Qdrant Cloud key |
| `QDRANT_PLACES_COLLECTION` | e.g. `places` or `places_v2` after dim cutover |
| `PLACES_EMBEDDING_BACKEND` | `hosted` |
| `PLACES_EMBEDDING_MODEL` | `gemini/text-embedding-004` |
| `PLACES_EMBEDDING_DIM` | `768` (must match model + collection) |
| `GEMINI_API_KEY` | Google AI key for embeddings |
| `REDIS_URL` | hosted Redis URL (non-empty) |
| `LLM_MODEL` / `LLM_API_KEY` / `LLM_API_BASE` | chosen chat provider |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | OAuth web client |
| `GOOGLE_REDIRECT_URI` | `https://<api-host>/api/v1/auth/callback` |
| `CORS_ALLOWED_ORIGINS` | JSON list of explicit app origins — **never** `*` with cookies |
| `NOMINATIM_USER_AGENT` | **Real contact email** in the string (OSM policy). Never `contact@example.com` |
| `NOMINATIM_BASE_URL` / `NOMINATIM_API_KEY` | Default public OSM often **403s from cloud/VPS IPs**. If blocked after a real UA, point `NOMINATIM_BASE_URL` at a Nominatim-compatible free-tier provider and set `NOMINATIM_API_KEY` |
| `OVERPASS_API_URL` / `PLACES_SOURCES` | Public Overpass may 4xx from datacenters — set a mirror or prefer `opentripmap,geoapify` (free keys) |
| `OSRM_BASE_URL` | public default OK for MVP |

Also see `.env.production.example` (committed template with correct Settings field names).

**Geo troubleshooting:** `GET /destinations/search` returning **502** `external_service_error` (service=`nominatim`) means the geocoder upstream rejected the request — fix UA or swap provider. **404** `not_found` means a true miss (or geocode timeout). Empty places after search works → check Overpass / `PLACES_SOURCES` + free API keys.

**Dev note:** local MiniLM uses `PLACES_EMBEDDING_BACKEND=local`, dim `384`, model `sentence-transformers/all-MiniLM-L6-v2` against root `docker-compose.yml` (`docker compose up --build` starts PostGIS, Qdrant, Redis, and the API). That compose file is still **not** the VPS data plane.

---

## 3. Build elsewhere & run API (RAM-safe)

**Never `docker build` on the ~1 GB Oracle VPS.** Build on a laptop or CI, then ship the image.

### 3a. First deploy order (hosted data plane)

1. Copy `.env.production.example` → `.env.production`; fill secrets; set `WANDR_API_HOST`.
2. Ship a prebuilt image (`docker load` tarball, or GHCR pull after `docker login`).
3. `ops/migrate.sh` — Alembic against hosted `DATABASE_URL` (uses the new image).
4. §5 Qdrant dim cutover + `scripts/index_places.py` only if moving from local MiniLM 384 → hosted 768.
5. `ops/deploy.sh` — recreates **`api` only** by default (set `WANDR_ENABLE_CADDY=1` only if using on-box proxy).
6. `ops/health.sh` — `GET /api/v1/health` over HTTPS (tunnel or Caddy).
7. Planner SSE smoke (§7).
8. After green health: prune superseded images per `ops/prune.md` (keep running + last-good).

### 3b. Routine update (tunnel-fronted / 1 GB)

```
Build off-VPS → docker save → scp → docker load
  → tag prior digest for rollback
  → ops/migrate.sh (new image)
  → ops/deploy.sh          # api only
  → ops/health.sh
  → ops/prune.md           # only if health OK
```

```bash
# On laptop / CI (example):
git rev-parse --short HEAD
docker build -t wandr-api:$(git rev-parse --short HEAD) -f Dockerfile .
docker save wandr-api:$(git rev-parse --short HEAD) | gzip > wandr-api.tar.gz

# Or GHCR: .github/workflows/deploy.yml with skip_ssh_deploy=true

# On VPS — never docker build:
gunzip -c wandr-api.tar.gz | docker load
docker tag wandr-api:<sha> wandr-api:prod   # after tagging old prod as wandr-api:rollback-<old>
export WANDR_IMAGE=wandr-api:<sha>
./ops/migrate.sh
./ops/deploy.sh
./ops/health.sh
# then ops/prune.md
```

Default process: `uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1`.

Compose publishes `127.0.0.1:8000:8000` so Cloudflare Tunnel can reach the API. Do not drop that bind on tunnel hosts.

**Proxy / SSE:** When using on-box Caddy (`deploy/Caddyfile`), `flush_interval -1` on `/api/v1/planner/generate`. Nginx example: `deploy/nginx.conf.example` with `proxy_buffering off`. With Cloudflare Tunnel, ensure the tunnel does not buffer SSE (HTTP service to localhost is fine for MVP).

**Flags:** Routine cutovers MUST NOT flip v8 kill-switches (`LOCATION_V2_ENABLED`, `MEDIA_ENRICH_ENABLED`, etc.) unless a separate approved flag rollout says so.

---

## 4. Migrate DB (not in app lifespan)

Prefer `ops/migrate.sh`. Equivalent one-off:

```bash
# Example: one-off container with same image + env
docker run --rm --env-file .env.production wandr-api:prod \
  python -m alembic upgrade head
```

(If the image `PATH`/working dir needs `PYTHONPATH=/app`, it is already set in the Dockerfile.)

Abort cutover if migrate exits non-zero; keep the previous API image running.

---

## 5. Qdrant dim cutover + reindex (**BREAKING**)

Local/dev MiniLM vectors are **384-d**. Hosted Gemini `text-embedding-004` uses **768-d**. Do **not** query a 384 collection with 768 vectors.

**Preferred:** new collection name (e.g. `places_v2`), set `QDRANT_PLACES_COLLECTION=places_v2`, keep old collection until verified.

1. App lifespan `ensure_places_collection()` creates collection at `PLACES_EMBEDDING_DIM` if missing.  
2. With prod env (`hosted` + dim 768), run index:

```bash
docker run --rm --env-file .env.production wandr-api:prod \
  python scripts/index_places.py --destination "Darjeeling" --limit 0
```

Repeat per destination (or your batch process). Enrich first if summaries/tags missing (`scripts/enrich_places.py`).

Routine `v8` code aligns usually **skip** this section if prod is already on hosted 768 / `places_v2`.

---

## 6. Google OAuth + CORS

- OAuth redirect: `https://<api-host>/api/v1/auth/callback` in Google Cloud Console **and** `GOOGLE_REDIRECT_URI`.  
- **Cookie SameSite:** when `ENVIRONMENT=production`, `wandr_token` / `wandr_session` use `SameSite=None; Secure` so a cross-origin SPA (e.g. Vercel staging → API host) can send credentials on fetch/SSE. Non-production keeps `SameSite=Lax`. After deploy, clear old cookies and re-login.  
- `CORS_ALLOWED_ORIGINS` must list explicit HTTPS origins (JSON array) including the staging/production FE origin; never `*` with cookies.  
- `FRONTEND_URL` must be the SPA origin used for OAuth success/error redirects.

---

## 7. Smoke checklist

1. `GET https://<api-host>/api/v1/health` → 200  
2. `GET /api/v1/destinations/search?q=…` (rate-limited)  
3. Destination readiness shows search available when Qdrant + embeddings OK  
4. `POST /api/v1/planner/generate` SSE streams events (edge not buffering)  
5. Optional: Google login round-trip if OAuth configured  

**Rollback:** keep prior image digest; `./ops/rollback.sh` (api-only recreate, no Alembic downgrade). See `ops/prune.md` — do not delete the prior image until smoke is green.

---

## Quick reference — repo files

| File | Role |
|------|------|
| `Dockerfile` | Prod API image |
| `requirements-prod.txt` | Prod deps (no sentence-transformers) |
| `docker-compose.prod.yml` | VPS: api (+ optional Caddy profile `proxy`) |
| `docker-compose.yml` | **Dev only** PostGIS + Qdrant + Redis + API |
| `.env.production.example` | Committed prod env template (no secrets) |
| `ops/*.sh` | migrate, deploy (api-only), health, status, logs, rollback, backup |
| `ops/prune.md` | Post-smoke image reclaim on small VPS |
| `deploy/Caddyfile` | Optional on-box TLS + SSE flush |
| `deploy/nginx.conf.example` | Nginx SSE alternative |
| `.env.example` | Dev defaults + commented prod checklist |
