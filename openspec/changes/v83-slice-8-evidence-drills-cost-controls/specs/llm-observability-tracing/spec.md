## ADDED Requirements

### Requirement: Generation traces carry operator metadata from the persisted run context
When both Langfuse keys are configured, the parent generation trace MUST record the following metadata fields when the corresponding values exist on the generate path: `run_id`, flags in effect, location strategy, routing mode, validator finding codes, model, provider, soft-fallback reasons, prompt or rubric versions when those versions are already tracked, token totals, retry count, and terminal status. Each value MUST come from the same persisted run context that the evaluation row stores, so the trace and the evaluation row cannot disagree. The provider MUST be derived from the configured model route. A soft-fallback reason is a named degradation that already exists on the generate path (for example default preferences after a failed preference parse, or the template narrative after a failed narrative call); this requirement does not imply a fallback model. Absent optional values MUST be omitted or explicitly null — never replaced with fabricated defaults. Tracer failures remain fail-soft.

#### Scenario: Flag-off generate still records flags and terminal status
- **WHEN** a generate completes with tracing active and all V2 flags false
- **THEN** the parent trace metadata includes the false flags and the terminal status

#### Scenario: Run id appears when run tracking is on
- **WHEN** a generate runs with run tracking on and tracing active
- **THEN** the parent trace metadata includes that run's id and it equals the run id in the evaluation row's run context

#### Scenario: Soft fallback reason recorded when a degradation occurs
- **WHEN** the narrative falls back to the template path after a failed LLM call
- **THEN** the trace metadata and the evaluation run context both record that soft-fallback reason

#### Scenario: No fabricated fallback model
- **WHEN** no soft fallback occurred
- **THEN** the trace metadata contains no fallback reason and no fallback model

## REMOVED Requirements

### Requirement: Generation traces carry Slice 8 operator metadata
**Reason**: The requirement assumed an approved fallback model ("Fallback reason recorded when provider falls back"), but the gateway has no fallback model (automatic provider redundancy is deferred in blueprint §16). Several required fields were also never written to state, so the trace could not meet it.
**Migration**: Replaced by "Generation traces carry operator metadata from the persisted run context", which sources every field from the persisted run context and narrows fallback to soft fallbacks that exist today.
