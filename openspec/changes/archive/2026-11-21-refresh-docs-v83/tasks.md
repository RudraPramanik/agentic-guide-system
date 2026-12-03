## 1. Re-read sources

- [x] 1.1 Re-read `docs/context.md` (Current state, Progress v8.3 rows, Implemented modules, Live endpoints, Stubs) and note flag defaults / open gates
- [x] 1.2 Skim `docs/steps/wandr_blueprint_version8.md` §5 request flow + invariants for narrative shape only (do not treat as as-built)
- [x] 1.3 Confirm wire names for locations / runs / stays / media / canonical fields against `docs/FE_guide.md` (no inventing)

## 2. Refresh system.md

- [x] 2.1 Update `docs/app/system.md` intro + architecture diagram for flag-gated V2 paths and post-save lodging/media outside generate
- [x] 2.2 Extend repository layout / domain sections for `location_intelligence`, `planner/runs`, `planner/reasoning`, findings/normalizer, `geo/media`
- [x] 2.3 Update HTTP surface summary, stubs/open gates, and one-line build rollup to post-P7 / v8.3; link blueprint + `docs/v8.2/` without Progress-table clone
- [x] 2.4 Grep `system.md` for overclaims (default-on flags, closed Slice 4/ADR-013/Slice 8, invented APIs) and fix

## 3. Refresh developer manual

- [x] 3.1 Bump `docs/app/documentation.md` Last refreshed / Through step to post-P7 / v8.3; update snapshot + “does not replace” pointers (context, v8 blueprint as target)
- [x] 3.2 Update `docs/manual/01-orientation.md` and `02-layers.md` for v8 doc hierarchy + AI/deterministic boundary (reasoning ship-gated; media/lodging not in generate)
- [x] 3.3 Rewrite `docs/manual/03-module-map.md` package tree and tables from context Implemented modules (flag notes; stubs only where context stubs)
- [x] 3.4 Extend `docs/manual/04-imports-and-wiring.md` for new routers/packages (locations, runs, stays/media, reasoning shadow)
- [x] 3.5 Add/adjust `docs/manual/05-how-to-change.md` recipes for flags, run poll, locations HTTP, stays/media sibling reads, golden `--replay` / offline judge (no evaluation HTTP)
- [x] 3.6 Update `docs/manual/06-maintenance.md` refresh log with post-P7 / v8.3 catch-up row

## 4. Refresh lld.md

- [x] 4.1 Add additive v8.3 pattern notes (flag dual-path, ValidationFinding shadow/enforce, run status ownership, sibling media/stays, offline judge vs request path)
- [x] 4.2 Fix any existing `lld.md` rows that still contradict post-P7 / v8.3 context; do not rewrite historical step 0.x essays wholesale

## 5. Context pointer + verify

- [x] 5.1 Bump `docs/context.md` living/history + manual “Last refreshed / Through …” pointer to name v8.3 blueprint and this refresh (no Progress rewrite)
- [x] 5.2 Final checklist: system / documentation / manual / lld match context on stubs, flags default false, open gates; TOC links resolve; no code/API edits
