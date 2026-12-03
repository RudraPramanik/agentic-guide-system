## Why

`docs/context.md` already records post-P7 / v8.3 reality (location intelligence, run tracking, engine V2, canonical trip, reasoning behind ship-gate, Slice 9 stays/media, golden schema-v2, Slice 8 in progress), and `docs/steps/wandr_blueprint_version8.md` already holds the target plan. The living architecture and developer docs — `docs/app/system.md`, `docs/app/documentation.md` + `docs/manual/*`, and `docs/app/lld.md` — still read as **P7 + V6.1 (Aug 2026)** and omit flag-gated v8 surfaces. Agents and juniors who open those files get a false default-path picture.

## What Changes

- Refresh `docs/app/system.md` so the architecture overview matches the current `docs/context.md` checkpoint (v8.3 modules, flag lattice, post-save enrich branch, HTTP surface summary) without claiming flags are on or exit gates are closed when context says otherwise.
- Refresh `docs/app/documentation.md` and linked `docs/manual/01`–`06` through a **post-P7 / v8.3** marker: orientation, layers, module map, imports/wiring, how-to-change recipes, maintenance log.
- Refresh `docs/app/lld.md` with additive pattern entries for shipped v8 patterns (flag dual-path, findings, run tracking, sibling media/stays reads, offline judge) — not a full rewrite of P0–P7 essays.
- Point living docs at `docs/steps/wandr_blueprint_version8.md` as the v8.3 target plan (alongside `blueprint_final.md` / `v2_blueprint.md`); keep `docs/v8.2/*` as linked slice/ops archive, not merged into essays.
- Bump the manual “Last refreshed / Through step” pointer in `docs/context.md` when the refresh lands (no Progress-table rewrite).

**Non-goals:** no application code; no OpenAPI/runtime changes; no rewrite of the v8 blueprint, `docs/FE_guide.md`, or `docs/v8.2/*` content; no parent `tripplanner/docs/context` vault work; no inventing endpoints or claiming default-on flags / unclaimed Slice 4 / ADR-013 ship / unfinished Slice 8 drills.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `developer-manual`: Require a v8.3 catch-up refresh of the developer manual index + `docs/manual/*`, and require `system.md` / `lld.md` to stay consistent with post-P7 / v8.3 `docs/context.md` (flag honesty; new modules; no Progress-table clone).
- `docs-housekeeping`: Living-doc read order / pointers MUST name `docs/steps/wandr_blueprint_version8.md` as the v8.3 target plan without treating it as as-built truth.

## Impact

- **Docs (guideagent):** `docs/app/system.md`, `docs/app/documentation.md`, `docs/manual/01-orientation.md` … `06-maintenance.md`, `docs/app/lld.md`; light pointer bump in `docs/context.md`.
- **Specs:** deltas under `openspec/specs/developer-manual` and `openspec/specs/docs-housekeeping`.
- **Code / APIs / deps / AGENT.md / Compose:** none.
- **Work surface:** BE-only (guideagent remote).
