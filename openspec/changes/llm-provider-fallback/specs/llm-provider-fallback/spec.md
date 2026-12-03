## Purpose

Keeps trip generation working when the primary LLM provider fails by trying configured fallback models in order, each with its own endpoint and key, and records which model answered and what it cost.

## ADDED Requirements

### Requirement: Ordered fallback chain from settings
The project SHALL read an ordered list of fallback model entries from settings. Each entry SHALL name a model, the setting that holds its API key, and optionally an API base and per-token prices. The chain SHALL be validated at startup, and a malformed entry SHALL stop startup with a message that names the entry and does not print any key value.

#### Scenario: Valid chain loads in order
- **WHEN** the settings define two valid fallback entries
- **THEN** the gateway tries the primary model first, then the entries in the configured order

#### Scenario: Malformed entry fails startup
- **WHEN** a fallback entry names a key setting that is not defined
- **THEN** startup fails and the error names the entry, without any secret value

### Requirement: Per-model endpoint and key
Each attempt SHALL send the API key and API base of the model being tried. The global LLM API base SHALL apply only to the primary model.

#### Scenario: Fallback does not reach the primary endpoint
- **WHEN** the primary model fails and a fallback on a different provider is tried
- **THEN** the fallback attempt is sent to that provider's own base and key, not the primary's base

### Requirement: Failover on provider-side failures only
The gateway SHALL move to the next model when the current model fails with a timeout, rate limit (after its same-model retry budget), service unavailable, internal server error, connection error, authentication error, or permission denied (HTTP 403). The gateway SHALL NOT move to the next model on a bad request or content policy rejection, because another model would give the same result.

#### Scenario: Exhausted free route falls through
- **WHEN** the primary model's free route answers 403 because its allowance is spent or free models are disabled
- **THEN** the gateway tries the next fallback model and returns its answer

#### Scenario: Connection error falls back
- **WHEN** the primary model's endpoint refuses the connection
- **THEN** the gateway tries the first fallback model and returns its answer

#### Scenario: Bad request does not fall back
- **WHEN** the primary model rejects the request as invalid
- **THEN** the gateway returns the error without calling any fallback model

#### Scenario: All models fail
- **WHEN** the primary model and every fallback model fail with failover-class errors
- **THEN** the gateway raises the existing `llm_unavailable` error, and the planner applies its named soft fallbacks as it does today

### Requirement: Record the model that answered
The gateway SHALL report the model that produced the answer. The evaluation row, the trace span and the run context SHALL use that model, not the configured primary, and SHALL mark the run as having used a fallback.

#### Scenario: Fallback answer is recorded
- **WHEN** a generation is answered by the first fallback model
- **THEN** the evaluation row's model is the fallback model, and the run context records that a fallback answered

#### Scenario: Primary answer is unchanged
- **WHEN** the primary model answers
- **THEN** the recorded model is the primary and no fallback flag is set

### Requirement: Fallback spend is priced only with its own rates
A fallback model SHALL be priced only with prices configured for that model. A fallback model without its own prices SHALL be recorded as unpriced, so the daily spend cap excludes its spend and logs the count, and it SHALL NOT be priced with the primary model's rates.

#### Scenario: Unpriced fallback is not priced at the primary rate
- **WHEN** a fallback model with no configured prices answers a generation
- **THEN** the evaluation row has no cost estimate for that generation

#### Scenario: Priced fallback uses its own rates
- **WHEN** a fallback model with its own prices answers a generation
- **THEN** the cost estimate is computed from that model's prices

### Requirement: Tool-calling uses only tool-capable fallbacks
Tool-calling generation SHALL use only fallback entries marked as supporting tool calls. An entry without that mark SHALL be skipped for tool calls and SHALL remain available for plain completions.

#### Scenario: Unmarked fallback is skipped for tool calls
- **WHEN** the primary model fails during a tool-calling request and the next entry does not support tools
- **THEN** the gateway skips that entry and tries the next tool-capable entry, or raises `llm_unavailable` if none remains

### Requirement: Disabled entries are never called
A fallback entry whose key setting is empty SHALL be treated as disabled. It SHALL NOT be called, and startup SHALL log which entries are disabled, without printing any key value.

#### Scenario: Empty Groq key disables the Groq entry
- **WHEN** the Groq key setting is empty
- **THEN** the Groq entry is skipped and the startup log names it as disabled

### Requirement: Free-route model ids are checked at startup
For a fallback entry whose model id ends in `:free`, startup SHALL check that the id is listed by the provider for that entry's key. An entry whose id is absent, or whose check fails, SHALL be disabled and the startup log SHALL name it, without printing any key value.

#### Scenario: Rotated free id disables its entry
- **WHEN** the configured `:free` id is no longer in the provider's model list at startup
- **THEN** the entry is disabled, the warning names it, and no call is made to it

#### Scenario: Listed free id stays enabled
- **WHEN** the configured `:free` id is listed for the key at startup
- **THEN** the entry stays enabled in the chain
