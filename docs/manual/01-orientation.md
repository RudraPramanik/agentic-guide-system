# 01 — Orientation

**Up:** [Developer Manual index](../app/documentation.md)

---

## What Wandr is (one paragraph)

Wandr is a **FastAPI modular monolith** that generates multi-day travel itineraries. Structure (places, routes, times) comes from **code**; narrative prose comes from an **LLM** outside the tool loop. Through **P7 + V0–V6.1** you have: app scaffold, auth, database models, geo gateways, destination/place HTTP APIs with readiness/prepare, seed + enrich + index CLIs, hybrid Qdrant search, pure `travel_engine` (incl. polylines), CORS, the phase-gated LangGraph planner, SSE generate, trips HTTP CRUD/GeoJSON/claim **and day edits**, Redis/in-memory cache + rate-limit backends, Langfuse/token observability (keys optional), and the offline golden eval harness. **v8.3** adds flag-gated (default **false**) location intelligence, run tracking, engine/validator V2, canonical trip fields, optional reasoning (ADR-013 stay off), and post-save stays/media. Deferred: V6.2/V6.3 embedding/cross-encoder; evaluation HTTP still stub; Slice 8 drills / flag enablement still open.

---

## How documentation layers relate

```text
┌─────────────────────────────────────────────────────────────┐
│  docs/context.md     ← “Where are we?” (agents + humans)   │
│  AGENT.md            ← “What must never be violated?”      │
├─────────────────────────────────────────────────────────────┤
│  docs/app/documentation.md + docs/manual/*                 │
│                      ← “Where is what / how do I change?”  │
├─────────────────────────────────────────────────────────────┤
│  docs/app/system.md  ← architecture (why the system)       │
│  docs/app/lld.md     ← patterns (how we implement)         │
├─────────────────────────────────────────────────────────────┤
│  docs/blueprint_final.md ← P0–P7 SSOT                      │
│  docs/v2_blueprint.md    ← v7 SSOT                         │
│  docs/steps/wandr_blueprint_version8.md ← v8.3 target plan │
│  docs/v8.2/*             ← slice ADRs / ops / drills       │
│  docs/steps/step*.md     ← historical build prompts only   │
├─────────────────────────────────────────────────────────────┤
│  openspec/changes/*  ← active planning for one slice       │
│  openspec/specs/*    ← permanent behavior after archive    │
│  docs/spec.md        ← how to use OpenSpec in this repo    │
└─────────────────────────────────────────────────────────────┘
```

| You want… | Open first |
|-----------|------------|
| Is feature X already built? | `docs/context.md` (Implemented / Stubs) |
| Can I call Overpass from a router? | `AGENT.md` (no — only via `src/geo/`) |
| How does auth flow through files? | This manual → [04-imports](04-imports-and-wiring.md) |
| Deep design of repositories | `docs/app/lld.md` |
| Exact build instructions for step 2.3 | `docs/steps/step2.md` (history — not current task) |
| v8.3 target architecture / sequence | `docs/steps/wandr_blueprint_version8.md` (target; context wins if conflict) |
| Wire DTOs / SSE / stays / media | `docs/FE_guide.md` |
| Propose/apply a change with Cursor | `docs/spec.md` + `/opsx:propose` |

---

## Who maintains what

| Doc | Update frequency |
|-----|------------------|
| `docs/context.md` | **Every** validated build step |
| This developer manual | Full phase end **or** every **4–5** steps ([06-maintenance](06-maintenance.md)) |
| `AGENT.md` / blueprints | Rare — team decision |
| OpenSpec change artifacts | Per feature slice |

---

## Local mental model

1. **HTTP** hits FastAPI routers in domain packages (`src/auth/`, `src/destinations/`, `src/location_intelligence/`, `src/places/`, `src/planner/`, `src/trips/`).  
2. Routers call **services**; services call **repositories** (never skip layers).  
3. **External geo** (Nominatim, Overpass, OSRM, media providers) only inside `src/geo/`.  
4. **LLM** only inside `src/core/llm/client.py`; **search** only via `src/search/`; **scheduling math** only via `src/travel_engine/` (pure).  
5. If a file is listed under **Stubs** in `context.md`, it has **no public API** — don’t import it expecting logic. Still stub: evaluation HTTP, `auth/dependencies.py`. P7 trip edit HTTP is **real**. v8 V2 paths are **real code** but **default off**.

Next: [02 — Layers & AI boundary](02-layers.md)
