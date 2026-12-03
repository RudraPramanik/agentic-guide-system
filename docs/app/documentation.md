# Wandr — Developer Manual

> **Audience:** Junior and mid-level backend developers onboarding to this repo.  
> **Not for:** End-user / traveler product docs.  
> **Agents:** Still start every session with [`docs/context.md`](../context.md) — this manual is complementary navigation.

**Last refreshed:** 2026-11-20 · **Through step:** post-P7 / v8.3

---

## What this is

A living map of the Wandr backend: **what layers exist and why**, **which files are real vs stubs**, **who imports whom**, and **where to start when you want to change something**.

It does **not** replace:

| Doc | Role |
|-----|------|
| [`docs/context.md`](../context.md) | What’s done / stub / next step (update every validated step) |
| [`AGENT.md`](../../AGENT.md) | Non-negotiable coding rules |
| [`docs/app/system.md`](system.md) | Architecture essays |
| [`docs/app/lld.md`](lld.md) | Pattern catalog |
| [`docs/steps/`](../steps/) | Historical build prompts (`step*.md`) — not the next task; see `docs/context.md` |
| [`docs/steps/wandr_blueprint_version8.md`](../steps/wandr_blueprint_version8.md) | v8.3 **target plan** (not as-built; context wins on conflicts) |
| [`docs/spec.md`](../spec.md) | OpenSpec workflow playbook |
| [`docs/v2_blueprint.md`](../v2_blueprint.md) | Post-P7 / v7 build SSOT (V0–V6) |
| [`docs/FE_guide.md`](../FE_guide.md) | FE HTTP/SSE/DTO contract |

---

## Recommended read order (first day)

1. [`01-orientation.md`](../manual/01-orientation.md) — how docs fit together  
2. [`02-layers.md`](../manual/02-layers.md) — request path + AI boundary  
3. [`03-module-map.md`](../manual/03-module-map.md) — where is what  
4. [`04-imports-and-wiring.md`](../manual/04-imports-and-wiring.md) — file connections  
5. [`05-how-to-change.md`](../manual/05-how-to-change.md) — recipes when you open a ticket  
6. [`06-maintenance.md`](../manual/06-maintenance.md) — when this manual gets refreshed  

Then skim [`docs/context.md`](../context.md) so you know **post-P7 / v8.3** status (P7 + V0–V6.1 done; v8 code behind default-false flags; Slice 8 drills open) and what is still a stub.

---

## Table of contents

| # | Page | Contents |
|---|------|----------|
| 1 | [Orientation](../manual/01-orientation.md) | Doc layers, who reads what |
| 2 | [Layers & AI boundary](../manual/02-layers.md) | Router→Service→Repo, geo, LLM, travel_engine, planner loop |
| 3 | [Module map](../manual/03-module-map.md) | Packages/files through post-P7 / v8.3 + stubs |
| 4 | [Imports & wiring](../manual/04-imports-and-wiring.md) | Mermaid + import tables |
| 5 | [How to change](../manual/05-how-to-change.md) | Env, endpoints, geo, enrich, planner, SSE, flags, stays/media, evals, tests |
| 6 | [Maintenance](../manual/06-maintenance.md) | Refresh cadence (phase or every 4–5 steps) |

---

## Snapshot (through post-P7 / v8.3)

- **Running app:** FastAPI (`src/main.py`) — health + auth + destinations + places + locations (flag) + planner SSE + runs (flag) + trips (CRUD + day edits + stays/media siblings); CORS; lifespan DB ping + Qdrant ensure + embeddings load  
- **Data:** Postgres/PostGIS, Alembic migrations, domain models  
- **Geo (real):** Nominatim `geocode()`, Overpass (+ optional multi-source) `fetch_pois()`, OSRM / haversine routing; `geo/media/` photo facade (Slice 9)  
- **Catalog HTTP:** destinations search + readiness + prepare; places list/get (paginated; lodging omitted from list)  
- **Search / enrich (P3 + V4–V6.1):** Qdrant `places_v2` hybrid dense+sparse RRF (kill-switch dense-only); local or hosted embeddings; enrich/index scripts; fusion diagnostics → tool_trace  
- **Travel engine (P4 + V2 code):** pure Python selector → allocator → optimizer → schedule → validator; V2 normalizer/findings/return-to-base behind `TRAVEL_ENGINE_V2_ENABLED` (default false); Slice 4 exit unclaimed  
- **Planner (P5 + P6):** phase-gated 12-tool registry + graph loop + `PlannerService.generate`; SSE `POST /api/v1/planner/generate`; MVP planner cache; optional run tracking (`RUN_TRACKING_ENABLED` default false)  
- **Location V2:** `src/location_intelligence/` + locations HTTP behind `LOCATION_V2_ENABLED` (default false; 404 when off)  
- **Canonical / reasoning:** canonical trip fields behind `CANONICAL_TRIP_V2_ENABLED` (default false); `planner/reasoning/` real but ADR-013 stay off  
- **Guidebook enrich (Slice 9):** stays + credited media behind `LODGING_V1_ENABLED` / `MEDIA_ENRICH_ENABLED` (default false); post-save only; stays are not stops  
- **Trips (P6 + P7):** `save_from_state` UoW + HTTP CRUD/GeoJSON/claim + day edit routes with `rate_limit_trip_edit`  
- **Observability (V2):** `LLMUsage` + `TravelState.token_usage` → `trip_evaluations`; Langfuse via `tracing.py` (empty keys = NoOp)  
- **Golden evals:** `evals/` + `scripts/run_evals.py` + scorers; PR `--replay`; offline judge flag default false (not request-path)  
- **Cache / rate limit:** Redis or in-memory backends selected by `REDIS_URL`  
- **Evaluation:** generation persist + `mark_trip_edited` flag polish **real**; evaluation HTTP still stub  
- **Still stub / deferred / open:** evaluation HTTP; `auth/dependencies.py`; V6.2/V6.3 deferred; Slice 4 exit unclaimed; ADR-013 stay off; Slice 8 drills in progress; all V2/guidebook/judge flags default false  
- **SSE note:** reverse proxy must disable buffering for `/api/v1/planner/generate`; clients must use POST `fetch()` (not `EventSource`)

Truth for “is this implemented?” → always [`docs/context.md`](../context.md).
