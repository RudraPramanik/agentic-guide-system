## Context

See `proposal.md` for motivation. As of 2026-11-19, `docs/context.md` is the as-built checkpoint (post-P7 / v8.3; flags default false; Slice 8 drills open). `docs/steps/wandr_blueprint_version8.md` is the living target plan. `docs/FE_guide.md` and `docs/v8.2/*` already cover wire contracts and slice ADRs/ops. The stale surfaces are `docs/app/system.md`, `docs/app/documentation.md` + `docs/manual/*`, and `docs/app/lld.md` (still P7 + V6.1 / Aug 2026). No runtime code changes.

## Goals / Non-Goals

**Goals:**
- Bring system / documentation(+manual) / lld into flag-honest alignment with context.
- Keep blueprint and FE_guide as linked SSOTs (target plan vs wire contract), not duplicated.
- Preserve manual cadence rules; record one catch-up refresh log row.

**Non-Goals:**
- Rewriting the v8 blueprint, FE_guide, or `docs/v8.2/*` bodies.
- Parent vault / frontend docs.
- Application code, OpenAPI, flag defaults, or claiming unclaimed gates.
- Turning `lld.md` into a second system.md essay.

## Decisions

### D1 — Fact source order
**Choice:** Write from `docs/context.md` first, then verify package names against Implemented modules / Live endpoints / FE_guide; use the v8 blueprint only for durable architecture narrative (request flow, invariants wording) when it does not contradict context.
**Why:** Blueprint §2 hierarchy; avoids documenting proposed-as-shipped.
**Alternatives:** Blueprint-first (rejected — overclaims flags/gates); code-tree-only (rejected — misses product framing already locked in context).

### D2 — Flag honesty as a first-class voice
**Choice:** Every new v8 surface in system/manual/lld uses “exists behind `<FLAG>` (default false)” unless context records the flag advanced. Separate a short “Default path today” (legacy generate) from “V2 / enrich paths”.
**Why:** Juniors otherwise enable flags casually; Slice 8 still open.
**Alternatives:** Document only the legacy path (rejected — hides real modules); document V2 as default (rejected — false).

### D3 — `system.md` structure
**Choice:** Keep durable sections; extend diagram/layout/HTTP/stubs/rollup for v8.3; add post-save enrich branch; link blueprint + `docs/v8.2/` ADRs; keep Progress as one-line rollup → context.
**Why:** Matches prior `refresh-system-md` decision that system.md is architecture, not a changelog.
**Alternatives:** Append a giant “v8 changelog” (rejected — drifts); merge v8.2 ops into system.md (rejected — wrong audience).

### D4 — Documentation means index + manual pages
**Choice:** Treat `documentation.md` and `docs/manual/01`–`06` as one refresh unit (orientation, layers, module map, imports, how-to-change, maintenance). Update through-step to **post-P7 / v8.3**.
**Why:** Index alone would contradict module map; maintenance cadence already binds them.
**Alternatives:** Index-only (rejected — leaves 03/05 lying); rewrite p2guide (rejected — out of scope).

### D5 — `lld.md` additive patterns only
**Choice:** Add a small “v8.3 patterns” subsection (flag dual-path, findings, run ownership, sibling media/stays, offline judge vs request path). Fix any row that still contradicts context. Leave step 0.x historical essays intact unless factually wrong.
**Why:** User asked for lld update without a full pattern-catalog rewrite.
**Alternatives:** Full rewrite (rejected — scope); skip lld (rejected — user in-scope).

### D6 — Context pointer bump only
**Choice:** Update context’s manual “Last refreshed / Through …” pointer and living/history table to name the v8.3 blueprint; do not rewrite Progress or Implemented modules in this change.
**Why:** Context is already current on product facts; this change is the overdue architecture/manual sync.
**Alternatives:** Large context rewrite (rejected — unrelated churn).

## Risks / Trade-offs

- **[Risk] Docs invent endpoints or default-on flags → Mitigation:** contradiction checklist vs context Live endpoints + Implemented modules; FE_guide for DTO names only.
- **[Risk] Manual becomes a third Progress SSOT → Mitigation:** snapshot bullets + links; no step table clone.
- **[Risk] Overselling Slice 9 / reasoning → Mitigation:** ADR-013 / flags / “not stops” / “outside generate” called out in system + recipes.
- **[Trade-off] Larger manual edit than “documentation.md only” → Acceptable:** required for honesty under existing developer-manual specs.

## Migration Plan

1. Update `system.md` in place.
2. Refresh `documentation.md` + `manual/01`–`06`.
3. Additive `lld.md` patterns + contradiction fixes.
4. Pointer bump in `docs/context.md`.
5. Grep checklist: no “P7 + V6.1” as current end-state; no default-on V2 claims; stubs match context.
6. Rollback = revert the doc files (no runtime).

## Open Questions

None that block planning: through-step label **post-P7 / v8.3** is assumed; Slice 8 remains “in progress” per context.
