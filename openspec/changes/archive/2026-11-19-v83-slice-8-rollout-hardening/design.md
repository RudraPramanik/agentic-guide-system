## Context

See proposal.md for motivation. Feature slices 0–7 and 9 ship dark behind flags. `docs/v8.2/baseline_metrics.md` still marks latency, tokens, cost, duplicates, coherence, feasibility, and fallback rates as **unmeasured**. Golden inventory today is 19 JSON cases (12 Darjeeling itinerary_preference, 5 location, 2 retrieval) — below §11.2 S2 minima. Tracing is Langfuse/NoOp; rate limiting already has a Redis backend selected by `REDIS_URL`. ADR-013 keeps reasoning off. This design sequences Slice 8 so measurement and gates come before any production flag flip.

## Goals / Non-Goals

**Goals:**

- Close the honest entry gate: golden ≥ 24 / ≥ 3 destinations with composition gaps tracked; human-approved cases only.
- Measure every baseline cell Slice 8 depends on, with named commands and run artifacts.
- Instrument missing §14 trace fields from real generate state; build dashboards/queries on those fields.
- Execute and log drills; advance flags only with signed stage evidence.
- Derive any daily LLM cap from measured cost × settings headroom; prove Redis limiting for multi-worker prod.
- Record Slice 4 exit as claimed or explicitly unclaimed; write legacy-retirement ADR (keep-both is valid).

**Non-Goals:**

- Force-shipping `REASONING_LAYER_ENABLED`.
- Inventing Prometheus/Grafana if Langfuse + SQL/export scripts cover 8.1.
- Changing SSE event names or existing DTO contracts.
- Claiming v8.3 DoD (≥ 40 cases) in the first apply pass if S2 minima (24) land first — track 40 as a follow-on milestone inside the same change if capacity allows, else leave an open tracked gap.
- Hardcoding dollar caps, latency targets, or fake dashboard series.

## Decisions

### D1 — Entry gate is part of Slice 8, not a separate “optional” change
**Choice:** Treat §11.2 S2 minima + measured baseline cells as Phase 0 of this change.  
**Why:** Blueprint 8.2 stages are gated by §11 numbers; advancing without them is false completion.  
**Alternatives:** Separate golden-only change first — cleaner PRs, but this proposal already owns the gate; splitting is allowed later if apply is too large, without weakening the requirement.

### D2 — Prefer Langfuse + evaluation exports over a new metrics stack
**Choice:** Document Langfuse dashboards / saved views and a small export script over evaluation/run tables for panels Langfuse cannot express.  
**Why:** Tracer already exists; adding Prometheus would be a new dependency without product demand.  
**Alternatives:** Full Prometheus/Grafana — deferred unless Langfuse cannot answer a required panel after instrumentation.

### D3 — Instrument before charting
**Choice:** Audit which 8.1 fields already exist on traces/`TripEvaluation`/runs; add only missing metadata at the existing trace finalize seam; mark panels unavailable until data exists.  
**Why:** Empty charts with invented series violate the user’s no-shortcut rule and N10 (no silent fiction).  
**Alternatives:** Static mock dashboards — rejected.

### D4 — Cost cap formula lives in settings, inputs from baseline doc
**Choice:** Settings expose headroom factor and expected daily volume (or equivalent); cap = measured_cost_per_trip × volume × headroom. Enforcement reads the measured baseline value from a committed metrics artifact or settings field populated from that artifact — never a magic number in Python source. Until measured, enforcement stays disabled.  
**Why:** Matches “daily cap once baselines exist” and forbids invented currency constants.  
**Alternatives:** Hardcoded `$N/day` — rejected.

### D5 — Flag order for enablement attempts
**Choice:** Candidate order after Phase 0: `LOCATION_V2` → `TRAVEL_ENGINE_V2` (validator enforce only after shadow soak) → `READINESS_V2` → `CANONICAL_TRIP_V2` (FE already filters `stop_status`) → lodging/media. Reasoning never in this sequence.  
**Why:** Matches blueprint dependency (location constrains retrieval; engine before enforce; canonical after map contract).  
**Alternatives:** Flip all flags at once — rejected (no attribution, no rollback clarity).

### D6 — Slice 4 exit is evidence, not a checkbox
**Choice:** Run flag-off vs flag-on comparison on the expanded suite; claim exit only if ≥2 of {dupes, feasibility, coherence} improve and all hard gates hold. Otherwise document unclaimed.  
**Why:** context.md already refuses to claim the exit; Slice 8 must not erase that honesty.

### D7 — Drills are executable runbooks with artifacts
**Choice:** Each drill writes a dated section in `docs/v8.2/drill_log.md` plus any command output paths under `evals/runs/` or ops logs. Pass requires observed fallback.  
**Why:** Blueprint 8.3 verify = drill log; code inspection is not a pass.

## Risks / Trade-offs

- **[Risk] Expanding golden to 24 with quality takes calendar time** → Mitigation: composition-first cases; quarantine flaky ones with owners; do not lower assertion quality to hit the count.
- **[Risk] Live measurement of latency/cost is environment-sensitive** → Mitigation: record environment, model id, and two-run agreement; mark cells unmeasured if disagreement exceeds tolerance.
- **[Risk] Langfuse UI drift / account access** → Mitigation: export scripts remain the SSOT for CI-checkable panels; UI dashboards are operator convenience.
- **[Risk] Daily cap could strand users mid-day** → Mitigation: fail with a clear error code; ops runbook; cap disabled until measured; start conservative headroom.
- **[Risk] Scope sprawl into FE/product** → Mitigation: FE stop_status and 9.6 already done; this change stays guideagent + docs unless a contract bug is found (then halt and ADR).

## Migration Plan

1. Phase 0: golden expansion + baseline measurement (no flag changes).
2. Phase 1: trace metadata + dashboard/export wiring; panels unavailable until green.
3. Phase 2: security review + Redis prod posture + cost-cap settings (disabled until measured).
4. Phase 3: drills; fill drill log.
5. Phase 4: staged flag enablement with checklists; Slice 4 exit claim or explicit non-claim.
6. Phase 5: legacy retirement ADR (likely keep-both initially).

**Rollback:** every flag defaults off; cost cap setting off; dashboards are read-only; golden/baseline files revert via git; Alembic drills use disposable DB only.

## Open Questions

- Whether to push all the way to ≥ 40 cases in this change or stop at 24 with a tracked follow-on for v8.3 DoD (does not change stage-gate rules).
- Exact Langfuse saved-view layout vs export-only — decide during Phase 1 after field audit.
