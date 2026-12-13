## 1. Re-read truth sources

- [x] 1.1 Re-read `docs/context.md` (Implemented modules for media/area/stays, stubs, open gates, Last updated) and confirm no invented routes or closed gates
- [x] 1.2 Re-read `docs/FE_guide.md` media rows (`/destinations/{id}/media`, `/places/{id}/media`, `/trips/{id}/media`) plus ADR-016 / ADR-018 headers for accurate overview wording

## 2. Rebaseline `docs/app/system.md`

- [x] 2.1 Update the architecture diagram / “After trip exists” branch and destinations package row so destination area media appears alongside stop media and stays (flag-honest; never on generate)
- [x] 2.2 Expand **Guidebook enrich** into stays + stop media + **area media** (sibling reads, attribution, optional stock labelled on FE, ADR-016/018 pointers)—overview bullets only, no DTO tables
- [x] 2.3 Add a short **Frontend client hints** section: cookies/`credentials`, SSE via `fetch` not EventSource, GeoJSON map + optional satellite basemap env, hero ladder (area → stop → labelled stock → illustration), credits required, list-first map failure; point to `docs/FE_guide.md` for wire detail
- [x] 2.4 Refresh HTTP surface summary and configuration key groups so destination media / area settings named in context appear; keep stubs and open gates (Slice 8, ADR-013, Slice 4 exit, evaluation HTTP) aligned with context
- [x] 2.5 Sanity pass: no package version pins, no full Progress table copy, no invented APIs; overview length stays readable as all-in-one

## 3. Optional pointer + validate

- [x] 3.1 Only if needed: one-line honesty fix in `docs/context.md` read-order / role blurb so it still points at `system.md` as the architecture overview (do not rewrite Progress)
- [x] 3.2 `openspec validate --changes rebaseline-system-md` (or project-equivalent) and fix any artifact issues before archive
