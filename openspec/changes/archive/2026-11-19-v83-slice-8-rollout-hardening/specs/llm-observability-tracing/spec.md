## ADDED Requirements

### Requirement: Generation traces carry Slice 8 operator metadata
When both Langfuse keys are configured, the parent generation trace MUST record the following metadata fields when the corresponding values exist on the generate path: `run_id`, flags in effect, location strategy, routing mode, validator finding codes, model, provider, fallback reason, prompt or rubric versions when those versions are already tracked, token totals, retry count, and terminal status. Absent optional values MUST be omitted or explicitly null — never replaced with fabricated defaults. Tracer failures remain fail-soft.

#### Scenario: Flag-off generate still records flags and terminal status
- **WHEN** a generate completes with tracing active and all V2 flags false
- **THEN** the parent trace metadata includes the false flags and the terminal status

#### Scenario: Fallback reason recorded when provider falls back
- **WHEN** the LLM path uses an approved fallback model
- **THEN** the trace metadata includes the fallback reason and the actual model used
