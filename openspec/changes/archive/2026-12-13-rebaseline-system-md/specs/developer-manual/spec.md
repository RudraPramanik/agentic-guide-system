## MODIFIED Requirements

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
