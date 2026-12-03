# legacy-path-retirement Specification

## Purpose

Requires an ADR-backed decision on whether legacy flag-off paths may be retired, so retirement never happens by deleting kill-switches without measured comparison.

## Requirements

### Requirement: Legacy retirement needs a comparison ADR
Retiring a legacy (flag-off) code path for location, travel engine, validator, readiness, canonical trip, lodging, or media MUST require an ADR under `docs/v8.2/adr/` that records the flag-off versus flag-on comparison on the golden suite (and human review when quality claims are made), latency and cost deltas against measured baselines, rollback steps, and the decision. Automatic deletion of the legacy path without that ADR is forbidden. A valid ADR outcome is "keep both paths."

#### Scenario: No ADR means flags stay dual-path
- **WHEN** no retirement ADR exists for `TRAVEL_ENGINE_V2_ENABLED`
- **THEN** the flag-off path remains available and the flag default may stay false

#### Scenario: ADR may decide keep both
- **WHEN** flag-on quality is not worse but ops still wants a kill-switch
- **THEN** the ADR may decide to keep both paths and MUST NOT require deleting the legacy branch
