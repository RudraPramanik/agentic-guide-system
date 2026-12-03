# ADR-017 — Legacy (flag-off) path retirement

- **Status:** accepted (keep both)
- **Date:** 2026-11-19
- **Slice:** 8.5

## Context

v8.3 behavior changes ship behind kill-switches. Slice 8 asks whether legacy flag-off paths may be deleted. Golden suite expansion and fixtures-only gates are green on size; live latency/cost baselines and Darjeeling `--replay` ×2 are not yet fully reclaimed in this apply session. FE already filters `stop_status` for canonical payloads.

## Decision

**Keep both paths** for every V2 flag (`LOCATION_V2`, `TRAVEL_ENGINE_V2`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2`, `CANONICAL_TRIP_V2`, `LODGING_V1`, `MEDIA_ENRICH`). Do not delete flag-off branches in Slice 8. Defaults remain false until a signed rollout stage advances them.

`REASONING_LAYER_ENABLED` stays off per ADR-013.

## Alternatives

1. **Retire legacy immediately** — rejected: Slice 4 exit unclaimed; several §4 cells unmeasured; drills pending; replay miss open.
2. **Retire after gradual soak** — deferred; requires this ADR to be superseded with comparison evidence.

## Consequences

- Kill-switches remain the rollback for drills and incidents.
- Dual-path maintenance cost continues until a future ADR with golden + human evidence supersedes this one.
- No migration deletes the legacy generate path.

## Rollback

N/A (decision is to retain rollback). To reverse a mistaken deletion (must not happen under this ADR): restore from git.

## Evidence citations

- `docs/v8.2/golden_inventory.md` — 44 cases / 4 destinations
- `docs/v8.2/baseline_metrics.md` — unmeasured latency/cost cells
- `docs/v8.2/rollout_checklist.md` — all flags off
- `docs/v8.2/adr/013-reasoning-layer-ship.md` — reasoning stay-off
