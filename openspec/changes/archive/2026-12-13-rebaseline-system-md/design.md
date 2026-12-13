## Context

See proposal.md — Why. `docs/app/system.md` is already the named architecture overview; `docs/context.md` and `docs/FE_guide.md` are ahead on destination area media (ADR-018) and related settings. This change is docs-only inside `guideagent`. Apply edits by editing markdown—no runtime, OpenAPI, or Compose changes.

Truth sources for the refresh (read at apply time, do not invent):

- `docs/context.md` — as-built modules, stubs, open gates, Last updated
- `docs/FE_guide.md` — destination/place/trip media routes and FE labelling rules
- `docs/v8.2/adr/016-place-media.md`, `018-destination-area-media.md`
- Existing `system.md` structure (keep durable sections; patch gaps)

## Goals / Non-Goals

**Goals:**

- One readable all-in-one backend overview in `system.md`
- Guidebook section includes area + stop media + stays
- Short FE client hints so BE-only readers understand consumption
- Spec bar under `developer-manual` matches that role

**Non-Goals:**

- Rewriting FE_guide, developer manual chapters, FE `system.md`, or parent vault
- Expanding into full DTO / auth-matrix / env tables
- Closing Slice 8 or advancing flags in docs beyond what context states
- Application code

## Decisions

### 1. Overview depth, not a second bible

- Keep section length roughly current; add bullets and one short “Frontend client hints” section rather than multi-page FE narrative.
- **Why:** User asked for all-in-one that “might not be details.”
- **Alternative:** Port FE `system.md` wholesale — rejected (wrong repo ownership; drifts immediately).

### 2. Guidebook as one section with three sibling reads

- Structure: stays | stop media (place + trip) | area media (destination) | never on generate | ADR pointers.
- Diagram “After trip exists” branch grows to mention area media (destination sibling), not only stop photos.
- **Why:** Matches how FE hero + stop cards actually call the API; area media was the main factual hole.
- **Alternative:** Separate top-level “Destination media” chapter — unnecessary for overview.

### 3. FE hints are consumption contracts, not UI design

- Bullets only: credentials, SSE transport, map/GeoJSON/basemap, hero ladder, attribution, list-first.
- Explicit “details → FE_guide / FE repo docs.”
- **Why:** Prevents agents from inventing FE file paths or DTO fields from a BE doc.
- **Alternative:** Omit FE entirely — rejected; user asked for “a little hints.”

### 4. Modify `developer-manual` requirement; do not touch product specs

- Delta only on **System architecture documentation covers post-P7 / v8.3**.
- No changes to `place-media` / `destinations-http` product specs (runtime unchanged).
- **Why:** Same pattern as prior `refresh-system-md` / `refresh-docs-v83`.

### 5. Optional context one-liner only

- Touch `docs/context.md` only if its read-order blurb still understates system.md’s role; no Progress-table rewrite.
- **Why:** Context already documents area media modules; avoid dual SSOT churn.

## Risks / Trade-offs

- [Overview drifts again after next slice] → Mitigation: keep the developer-manual requirement; next docs catch-up cites it.
- [FE hint bullets become stale] → Mitigation: keep them abstract (transport/ladder), point to FE_guide for routes/DTOs.
- [Over-copying FE_guide into system.md] → Mitigation: tasks checklist explicitly forbids DTO tables.
- [Pexels still inert without host allowlist] → Mitigation: flag-honest wording per context (optional stock; FE labels; adapter may be inert until hosts/key configured).

## Migration Plan

- Docs-only PR on `guideagent`. No deploy steps. Rollback = revert the markdown commit.
