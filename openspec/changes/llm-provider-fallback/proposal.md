## Why

When the primary LLM provider fails (connection error, 5xx, auth failure, or repeated timeouts), generation today never tries a second model. It drops straight to deterministic node defaults, so the itinerary is generic and marked as fallback. The `.env` already carries a second model list (`LLM_MODEL_FALLBACKS`), a Gemini key, an xAI key (`Token_harbor_key` is a separate Token Harbor key), but no code reads them: `src/config.py` does not declare `LLM_MODEL_FALLBACKS`, and `extra="ignore"` drops it silently. The current `LLM_MODEL_FALLBACKS` entries are both NVIDIA models, so they do not protect against a provider outage. Two providers outside NVIDIA are needed for real protection.

## What Changes

- Add an ordered provider fallback chain to the LLM gateway in `src/core/llm/client.py`: primary `LLM_MODEL`, then fallback models from settings. The fallbacks are configured in `LLM_FALLBACK_MODELS`. Proposed order, to be confirmed before enabling: Token Harbor free route (`openai/deepseek-v4.1-flash:free`, key `TOKEN_HARBOR_KEY`), xAI (`xai/grok-4.3`, key `XAI_API_KEY`), Groq (`groq/...`, key `GROQ_API_KEY`), Gemini (`gemini/...`, key `GEMINI_API_KEY`). Only entries with a live key are active.
- Token Harbor's free routes are `:free` model ids. They require enabling free models in the Token Harbor dashboard and accepting its data-sharing terms (prompts may be retained and used for training). Their ids rotate, so the gateway checks each configured `:free` id against the provider's model list at startup and disables an entry whose id is absent. Free routes also have per-account rate caps and a rolling allowance; exhaustion returns 403.
- Each fallback entry carries its own model id, API key and API base. The global `LLM_API_BASE` (the NVIDIA endpoint) is no longer sent to non-NVIDIA models. **BREAKING** for any operator who relied on `LLM_API_BASE` being applied to every model: it now applies to the primary model only.
- Fail over to the next model on: connection errors, 5xx, timeouts, rate limits and 403 permission denied (after the existing retry budget for the model in question). A 403 from an exhausted or disabled free route must fall through to the next fallback; without this, a free-route outage fails the generation. Do not fail over on 4xx request errors that a different model would repeat, such as invalid request or content filter.
- Record the model that actually answered. The evaluation row's `llm_model` and the trace span use the resolved model, not `LLM_MODEL`, and the run context notes when a fallback answered.
- Cost: a fallback model is priced only if it has its own price entry. Otherwise its spend is recorded as unpriced, so the daily spend cap counts it as unknown and logs it, never as zero.
- Fix the misspelled `GORQ_API_KEY` in `.env`. Its value starts with `xai-` (an xAI key), so it is renamed to `XAI_API_KEY`. Groq needs its own key under `GROQ_API_KEY`.
- Add a settings entry for the fallback chain so the order and models are configured through `get_settings()`, not hard-coded.

## Capabilities

### New Capabilities
- `llm-provider-fallback`: ordered model and provider fallback in the LLM gateway, per-model endpoint and key, failure classes that trigger fallback, recording of the model that answered, and cost recording for fallback models.

### Modified Capabilities
- `llm-chat-with-tools`: the tenacity retry contract (`Timeout` / `RateLimitError` retried on the same model) gains a fallback step after the retry budget is exhausted, and the tool-calling path must only use fallback models that support tool calls.
- `security-cost-controls`: the daily spend cap's cost source must account for fallback models (priced per model or counted as unpriced), without changing the cap's fail-open and soft-bound rules.

## Impact

- Code: `src/core/llm/client.py` (gateway), `src/config.py` (fallback settings, per-model keys and bases), `src/evaluation/run_context.py` (resolved model), `src/core/llm/cost.py` (per-model prices), `src/planner/runs/service.py` (`llm_model` on run records), `.env.example` (new keys, no secret values).
- Dependencies: LiteLLM is already in use; no new package expected. Groq and Gemini are reached through LiteLLM provider routes (`groq/...`, `gemini/...`).
- Configuration: each fallback stays inactive until its key is accepted by the provider. The xAI key in `.env` was rejected on 2026-11-27. The Token Harbor free route needs free models enabled in its dashboard and a privacy disclosure to users. The Groq entry needs a real `gsk_` key.
- Tests: fallback on each failure class, no fallback on 4xx, per-model base and key, resolved model recorded, unpriced fallback excluded from cost sum. Outage drills in `tests/resilience/` extend to cover the LLM fallback.

## Non-goals

- No change to the embedding path (`EMBEDDING_MODEL`, `gemini/gemini-embedding-2`); it keeps its own key rules.
- No cancel route and no change to the planner cache key.
- No change to the default `LLM_MODEL`.
- No secret values written into the repo or into OpenSpec artifacts. Key rotation, if needed, is an operator action.
