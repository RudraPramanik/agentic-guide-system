# 03 — Module map (through post-P7 / v8.3)

**Up:** [Developer Manual index](../app/documentation.md) · **Prev:** [02-layers](02-layers.md)

Source of truth for “real vs stub”: [`docs/context.md`](../context.md). This page is a navigable snapshot as of **post-P7 / v8.3**. Flag-gated modules are **real code** with **default-off** flags unless context says otherwise.

---

## Package tree (mental map)

```text
src/
├── main.py                 # App factory ✅ (auth + destinations + locations + places + planner + trips)
├── config.py               # Settings ✅ (incl. v8 kill-switches, REDIS_URL, CORS, …)
├── auth/                   # Google OAuth + JWT cookie flow ✅ (deps.py stub)
├── location_intelligence/  # Resolve / search-area ✅ (HTTP 404 when LOCATION_V2_ENABLED=false)
├── geo/                    # schemas, geocoder, overpass, osrm, media/ ✅
├── core/                   # shared infrastructure ✅
│   ├── cache/              # CacheBackend + Redis/InMemory ✅
│   ├── database/           # base, session, BaseRepository ✅
│   ├── security/           # jwt, permissions ✅
│   ├── middleware/         # logging, rate_limit ✅
│   ├── observability/      # logging, tracing ✅
│   └── llm/                # litellm gateway ✅
├── destinations/           # search / readiness / prepare ✅
├── places/                 # models…router + enrich + media_service ✅
├── search/                 # Qdrant client, embeddings, sparse, places_index ✅
├── travel_engine/          # pure pipeline + candidate_normalizer + findings ✅
├── planner/                # tools + graph + service + SSE + cache ✅
│   ├── runs/               # run tracking ✅ (writes when RUN_TRACKING_ENABLED)
│   └── reasoning/          # reasoner/critic ✅ (ADR-013 stay off; flags default false)
├── trips/                  # CRUD/GeoJSON/claim/edits + stays siblings ✅
└── evaluation/             # models + generation repo/service + scorers + judge/ ✅ · HTTP ❌

alembic/ / migrations/      # ✅
scripts/                    # smokes + seed/enrich/index + run_evals + compare_reasoning ✅
tests/                      # domain + location_intelligence + architecture ✅
```

---

## Real modules (implemented)

### App & config

| Path | Exports / role |
|------|----------------|
| `src/main.py` | `create_app()`, lifespan, CORS, handlers, routers (incl. locations) |
| `src/config.py` | `get_settings()` — DB, OAuth, JWT, rate limits, geo, Qdrant, embeddings, CORS, planner ceilings, `REDIS_URL`, v8 flags (`RUN_TRACKING_ENABLED`, `LOCATION_V2_ENABLED`, `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`, `REASONING_LAYER_ENABLED`, `LODGING_V1_ENABLED`, `MEDIA_ENRICH_ENABLED`, `EVALUATION_JUDGE_ENABLED` — all default false where named) |

### Location intelligence (v8)

| Path | Exports / role |
|------|----------------|
| `src/location_intelligence/` | Library + router: search/resolve/search-area; containment; map pins. Flag-gated HTTP. Reuses geocode + read-only catalog. No upsert. |

### Travel engine (P4 + V2)

| Path | Exports / role |
|------|----------------|
| `src/travel_engine/protocols.py` | `RouteLeg`, `RoutingProvider`, `legs_to_lookup` |
| `src/travel_engine/travel_rules.py` | Caps, weights, V2 thresholds |
| `src/travel_engine/candidate_normalizer.py` | Dedup / normalize (pure) |
| `src/travel_engine/place_selector.py` | Scoring / select; injected `v2_enabled` |
| `src/travel_engine/day_allocator.py` | `allocate_days` |
| `src/travel_engine/route_optimizer.py` | `optimize_route`, `populate_leg_polylines` |
| `src/travel_engine/schedule_builder.py` | `build_day_schedule` (+ V2 buffers/hours when injected) |
| `src/travel_engine/findings.py` | `ValidationFinding`, `collect_findings`, finding codes |
| `src/travel_engine/trip_validator.py` | `validate_trip` — pure CoR; findings shadow unless enforce flag |

### Planner

| Path | Exports / role |
|------|----------------|
| `src/planner/tools/*` | 12-tool registry, phase-gated `execute_tool`, orchestration |
| `src/planner/graph/*` | TravelState, nodes, compiled graph |
| `src/planner/service.py` | `PlannerService.generate` — SSE bridge, timeout, optional reasoning flush |
| `src/planner/router.py` | `POST /generate` SSE; `GET /runs/{run_id}` when tracking on |
| `src/planner/cache.py` | MVP cache (still persists trip on hit) |
| `src/planner/runs/` | `PlannerRun` + service; writes only when `RUN_TRACKING_ENABLED` |
| `src/planner/reasoning/` | Experience reasoner + advisory critic; shadow sampler; not registry tools |
| `src/planner/routing_provider.py` | Haversine / Hybrid / OSRM selection |

### Places, trips, media, stays

| Path | Exports / role |
|------|----------------|
| `src/places/*` | List/get/enrich; lodging excluded from list; `media_service` caches `places.media` |
| `src/geo/media/` | Media facade; attribution required |
| `src/trips/*` | `save_from_state`, CRUD/GeoJSON/claim, day edits, stays routes when lodging flag on |

### Search, destinations, evaluation, geo

| Path | Exports / role |
|------|----------------|
| `src/search/*` | Qdrant `places_v2`, hybrid RRF, sparse, embeddings |
| `src/destinations/*` | Search/resolve/readiness/prepare; optional Readiness V2 |
| `src/evaluation/*` | `record_generation`, `mark_trip_edited`, scorers, offline `judge/` |
| `src/geo/geocoder.py` / `overpass.py` / `osrm.py` | Gateways as in P2 |

### Scripts & tests (selected)

| Path | Role |
|------|------|
| `scripts/run_evals.py` | Golden harness; `--replay` PR gate; optional judge sample |
| `scripts/compare_reasoning.py` | Reasoning compare artifacts (does not update baselines) |
| `scripts/test_p*_smoke.py` / `test_agent.py` | Phase smokes |
| `tests/architecture/` | Import/purity/flag/finding guardrails |
| `tests/location_intelligence/` | Location library/HTTP tests |

---

## Stubs only (no public API — do not invent imports)

| Area | Notes |
|------|-------|
| `src/auth/dependencies.py` | Unused placeholder |
| Evaluation HTTP | Generation persist via repo/service is **real**; HTTP surface still stub |
| Graph `record_evaluation` node | Removed: `PlannerService.generate` is the single evaluation writer for every terminal path (including cancel) |

**Not stubs (but default off / ship-gated):** location HTTP, run tracking, engine V2, canonical fields, reasoning (ADR-013 stay off), stays/media, offline judge. Slice 4 exit unclaimed; Slice 8 drills open — see `docs/context.md`.

If unsure: open the file and check context. Planner **tools** + **graph** + **SSE generate** + trips **HTTP** + **cache backends** are **real**.

Next: [04 — Imports & wiring](04-imports-and-wiring.md)
