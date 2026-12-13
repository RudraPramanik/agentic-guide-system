## Why

`docs/app/system.md` is the backend’s main architecture overview, but it still stops at Slice 9 **stop** media and omits destination **area** media (ADR-018), capacity/run-tracking product cues, and any light FE client hints. Agents who open only this file miss the guidebook story and how the Next.js app actually consumes the API. Context / FE_guide already know the truth; the all-in-one doc does not.

## What Changes

- Rebaseline `docs/app/system.md` as the **all-in-one backend overview** (architecture shape + guidebook + light FE consumption hints)—overview depth, not a second FE_guide or FE `system.md`.
- Expand the guidebook / media section to cover: post-save stays; place + trip stop media; **destination area media** (`GET /destinations/{id}/media`, lazy resolve, attribution, optional Pexels stock labelled on FE); never inside generate SSE.
- Add a short **Frontend client hints** section: cookie credentials, SSE via `fetch` (not EventSource), trip GeoJSON + optional satellite basemap env, hero ladder (area → stop → labelled stock → illustration), credits required, list-first map failure—pointers only.
- Refresh HTTP surface / architecture diagram / destinations row so area media and related settings appear when `docs/context.md` marks them real.
- Keep flag honesty and open gates (Slice 8, ADR-013, Slice 4 exit, evaluation HTTP stub) aligned with context.
- **Non-goals:** no application code; no OpenAPI / runtime changes; no rewrite of `docs/FE_guide.md`, FE repo docs, parent vault, developer manual chapters, or `lld.md` (except a one-line honesty fix if a claim contradicts the refreshed system.md); no inventing endpoints or enabling production flags; no duplicating full DTO tables or Progress changelog.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `developer-manual`: Extend the **System architecture documentation** bar so `docs/app/system.md` MUST act as the all-in-one backend overview: include destination area media in the guidebook story, stay consistent with current `docs/context.md`, and include a short FE client-hints section (overview only; wire detail stays in `docs/FE_guide.md`).

## Impact

- **Work surface:** BE-only (`guideagent`). Docs-only apply.
- **Docs:** `docs/app/system.md` (primary). Optional tiny pointer in `docs/context.md` only if the system.md role sentence is stale. No FE package edits.
- **Specs:** delta under `openspec/specs/developer-manual`.
- **Code / APIs / deps / Docker:** none.
- **AGENT.md:** unchanged; system.md continues to defer hard rules there.
