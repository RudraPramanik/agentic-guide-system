## Why

v8.3 feature slices (0–7, 9) are implemented behind kill-switches, but none of that work is production-proven: the golden suite still misses §11.2 minima, several §4 / S0 baseline cells remain **unmeasured**, production Redis rate limiting and cost caps are not proven, and there is no signed stage gate for flipping V2 flags. Slice 8 (`docs/steps/wandr_blueprint_version8.md` §9 rows 8.1–8.5) exists to close that gap with measured evidence — not checklists filled by assumption.

## What Changes

- **Entry gate (hard):** expand the golden suite to the §11.2 S2 minimum (≥ 24 cases, ≥ 3 destinations, composition table covered or explicitly quarantined with owners) and fill every currently **unmeasured** S0 baseline cell that Slice 8 gates depend on (latency, tokens, cost, duplicate rate, feasibility, coherence, fallback rates) from real generate/replay evidence — never invented stand-ins.
- **8.1 Dashboards:** define and wire dashboards/queries that read **existing** Langfuse traces + `TripEvaluation` / run rows for location ambiguity, search-area mismatch, duplicates, validator findings by code, replan rate, abort rate, p50/p95, tokens/cost, geo/LLM fallback rates, duplicate-persist attempts. Missing fields are instrumented first; empty charts are a stop condition, not a pass.
- **8.2 Rollout:** document and execute staged rollout `internal → shadow → limited beta → gradual` for each V2 flag that product chooses to enable. Each stage advances only when §11.3 hard gates and §11.4 tolerance bands pass on the expanded suite. `REASONING_LAYER_ENABLED` stays off per ADR-013 unless §11.9 is separately met (out of scope to force-ship).
- **8.3 Drills:** run and log flag rollback, migration downgrade/upgrade, provider outage (Qdrant / OSRM / Nominatim / LLM), SSE disconnect/reconnect, and cancel. Pass = observed recovery matching the named fallback; fail = do not advance rollout.
- **8.4 Security + cost:** complete a §15 security review with evidence against real code paths; enforce production rate limiting on Redis (not process memory) when multi-worker; introduce a daily LLM spend cap only after cost/trip is measured and the cap is derived from that baseline × configured headroom — no hardcoded magic numbers.
- **8.5 Legacy retirement:** write an ADR comparing flag-off vs flag-on quality/cost; retirement is a documented decision, never automatic.
- **Close Slice 4 exit honesty:** record whether the expanded golden suite shows non-regression and improvement on ≥ 2 of {duplicate rate, schedule feasibility, coherence}. If not, leave the exit gate **unclaimed** and keep `TRAVEL_ENGINE_V2_ENABLED` / `VALIDATOR_V2_ENFORCE` at their safe stage — do not claim completion.
- Update `docs/context.md` with verified facts only after each subslice proves out.

## Capabilities

### New Capabilities

- `rollout-stage-gates`: Staged flag rollout, per-stage §11 gate evidence, and explicit non-advancement when gates fail.
- `ops-observability-dashboards`: Dashboard/query definitions populated from traces + evaluation rows for the Slice 8.1 metric set.
- `resilience-drill-log`: Drill procedures, evidence artifacts, and pass/fail criteria for rollback and outage scenarios.
- `security-cost-controls`: §15 security review deliverable plus measured daily LLM cost cap and production Redis rate-limit proof.
- `legacy-path-retirement`: ADR-backed decision on keeping vs retiring legacy (flag-off) paths.

### Modified Capabilities

- `eval-golden-harness`: Enforce §11.2 destination and composition minima (≥ 24 at Slice 8 entry for stage advance; track toward ≥ 40 for v8.3 DoD) with human-authored cases; no agent-only case acceptance.
- `s0-baseline-record`: Replace "unmeasured" cells required by Slice 8 / §4 with reproducible measured values from named commands and run artifacts.
- `llm-observability-tracing`: Require the §14 metadata fields on generation traces (`run_id`, flags in effect, location strategy, routing mode, validator finding codes, model/provider/fallback, tokens, retries, terminal status) when tracing is active.
- `rate-limit-middleware`: Production multi-worker deployments MUST use Redis-backed limiting; document and test the failure mode when `REDIS_URL` is empty in that posture.
- `eval-regression-gate`: Gate reporting must surface golden case-count / destination-count against §11.2 minima and refuse to treat an undersized suite as a green "full gate."

## Impact

- **Code / config:** tracing metadata enrichment; optional cost-cap settings via `get_settings()`; Redis production posture checks; scripts for metric export / drill helpers; golden cases under `evals/golden/**` plus fixtures/replay as needed.
- **Docs:** `docs/v8.2/` rollout checklist, drill log, security review, baseline_metrics updates, ADR for legacy retirement; `docs/context.md` next-step refresh.
- **APIs / SSE:** no **BREAKING** path or event-name changes (G8). Additive trace metadata only.
- **Flags:** defaults remain off until a signed stage says otherwise. ADR-013 reasoning stay-off preserved.
- **AGENT.md:** Router→Service→Repository; LLM only via gateway; no inventing endpoints; no hardcoded URLs/constants outside settings; evals reproducible; kill-switches tested.
- **Out of scope / non-goals:** shipping the reasoning layer; inventing Grafana/Prometheus stacks when Langfuse + evaluation rows suffice; booking/prices; FE product work (already has stop_status + 9.6); claiming Slice 4 / §11.9 / v8.3 DoD without measured proof; filling baseline cells with guessed numbers.
