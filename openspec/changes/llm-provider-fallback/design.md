## Context

`chat_completion` and `chat_with_tools` in `src/core/llm/client.py` each call `litellm.acompletion` with one model (`settings.LLM_MODEL` unless the caller passes `model`), one `api_key` (`LLM_API_KEY`), and one `api_base` (`LLM_API_BASE`, the NVIDIA NIM URL). Retries use tenacity and only cover `litellm.Timeout` and `litellm.RateLimitError`, on the same model. Every other failure is wrapped as `WandrLLMError(code="llm_unavailable")`, which the planner nodes turn into named soft fallbacks. `_chat_completion_inner` already returns the resolved model. `LLM_PRICE_INPUT_PER_MILLION` and `LLM_PRICE_OUTPUT_PER_MILLION` are single global prices. `LLM_REPLAY_MODE` (record/replay) keys fixtures by request. The spend cap sums `llm_cost_estimate` from evaluation rows and excludes unpriced rows. See proposal.md for why.

## Goals / Non-Goals

**Goals:**
- Try the next configured model when the current one fails for a provider-side reason.
- Give each model its own key and API base, so a fallback never reaches the wrong endpoint.
- Record the model that answered, and never price a model with another model's rates.

**Non-Goals:**
- Circuit breaker or health checks across requests (per-call failover only; a later change can add state).
- Changing the planner's soft-fallback behaviour when every model fails.
- Automatic key rotation or secret storage changes.

## Decisions

1. **Chain in settings, not code.** `LLM_FALLBACK_MODELS` is an ordered list of model entries. Each entry has `model`, `api_key_setting` (name of the `Settings` field that holds its key; must end in `_KEY`), `api_base` (optional), optional `input_price_per_million` and `output_price_per_million` (set together or not at all), and `supports_tools`. Parsed and validated in `src/config.py`; a malformed entry or an unknown key setting fails at startup. The existing `LLM_MODEL_FALLBACKS` string is removed, because it is dead config today and its values point at a single provider.

   Alternative considered: LiteLLM's built-in `fallbacks=` / `litellm.Router`. Rejected for now: it would move routing outside `client.py`, which the guardrails forbid for direct model wiring, and it would bypass our `WandrLLMError` and tracing contracts. Revisit if the custom loop becomes hard to maintain.

2. **Per-model endpoint and key.** Each attempt passes that model's own `api_key` and `api_base`. The global `LLM_API_BASE` applies only to the primary `LLM_MODEL`, as it does today.

3. **Failover classes.** Fail over on `litellm.Timeout`, `litellm.RateLimitError` (after the same-model retry budget), `litellm.ServiceUnavailableError`, `litellm.InternalServerError`, `litellm.APIConnectionError`, `litellm.AuthenticationError` (a bad key for one provider is a provider-side failure for the caller), and `litellm.PermissionDeniedError` (HTTP 403). A 403 is how Token Harbor reports a free route that is disabled or whose allowance is spent, so it must fall through to the next fallback. Live probe on 2026-11-27: the `openai/` route raised a generic `APIError` with `status_code=403`, not `PermissionDeniedError`. The gateway therefore also classifies provider failures by HTTP status: 401, 403, 408, 429 and 500, 502, 503, 504. Status 400, 404 and 422 stay non-failover. Do not fail over on `litellm.BadRequestError`, `litellm.ContentPolicyViolationError`, or a parse failure in our code: another model would repeat the same result.

   Ordering within a call: same-model retries first (existing contract), then the next model once. A timeout therefore costs at most the configured timeout times the retry count before the fallback starts. Keep `LLM_TIMEOUT_SECONDS` in mind against `PLANNER_GENERATION_TIMEOUT_SECONDS`.

4. **Recording.** `_chat_completion_inner` already returns the resolved model. Callers receive it in `ChatCompletionResult` / `LLMToolResponse`, and the evaluation row's `llm_model` and the Langfuse generation use it. The run context adds `llm_fallback_used: true` plus the failing model's class, and `llm_fallback` joins the soft-fallback set so the existing DEGRADED path applies.

5. **Cost.** Prices are per model: `LLM_PRICE_*` applies to the primary model. A fallback entry may carry its own prices. A fallback with no price is recorded with `llm_cost_estimate` absent (unpriced), so the spend cap excludes it and logs it. It is never priced at the primary rate.

6. **Tool calling.** `chat_with_tools` uses the same chain. Each fallback entry used for tools must be marked as supporting tool calls (`supports_tools: true`). `chat_with_tools` sends no `response_format`, so the JSON response format is not a requirement here. An entry without that flag is skipped for tool calls but may still serve `chat_completion`. This keeps the phase-gated tool loop from silently losing tool calls.

7. **Provider routes.** Entries use LiteLLM provider routes: `xai/<model>` (key `XAI_API_KEY`, model `xai/grok-4.3`, a stable id rather than a `-latest` alias), `groq/<model>` (key `GROQ_API_KEY`), and `gemini/<model>`. The Gemini key is the same `GEMINI_API_KEY` used by embeddings, but chat is validated separately, because the embedding path succeeding does not prove chat works. The xAI entry is not enabled until its key is accepted: a live call on 2026-11-27 with the key from `.env` was rejected by xAI ("Incorrect API key provided"). The Groq entry stays disabled until `GROQ_API_KEY` holds a real Groq key.

   **Token Harbor entry.** Route `openai/deepseek-v4.1-flash:free` with `api_base` `https://tokenharbor.ai/v1` and key `TOKEN_HARBOR_KEY`. Per the provider docs, `/v1` is the OpenAI-compatible base (`/v1/chat/completions`), and the bare root `https://tokenharbor.ai` is the Anthropic-compatible base (`/v1/messages`). Both were probed live on 2026-11-27 with a tiny `:free` request: each authenticated and reached the account check, which returned "Free models are turned off for your account." The `openai/` route with `/v1` is chosen because it matches the OpenAI tool-call shape the gateway already sends. The `anthropic/` route with the root base is an equally verified alternative. The `.env` line is `Token_harbor_key`; settings match env names case-insensitively, so the field name is all that is needed. `supports_tools: true` (the model metadata reports `tool_call: true`). Verified live on 2026-11-27 with the read-only model list: `:free` ids were `deepseek-v4-flash:free`, `deepseek-v4.1-flash:free`, `mimo-v2.5:free`, `mimo-v2.6-flash:free`, all priced at 0. The account's free models were switched off, so `:free` calls would return 403 until enabled in the dashboard.

   **Startup id check.** For each entry whose route ends in `:free`, startup calls `GET /v1/models` with that entry's key and checks the model id. An absent id disables the entry and logs a warning naming the entry (no key value). A failed lookup (network or 401) also disables the entry for that process, so a bad key cannot silently stay in the chain.

   **Price for free routes.** The Token Harbor `:free` entry records prices of 0 per million tokens. Zero is a deliberate free-tier value (decision 5), not unknown. This depends on decision 0.4 being confirmed. A paid route on the same provider (for example `deepseek-v4.1-flash`, $0.30 input / $1.20 output per million) would need its own price entries.

8. **Replay.** In `record` mode each attempt's fixture key includes the model, so replayed runs reproduce the same fallback path. Replay of a fallback run must not call a live provider.

## Risks / Trade-offs

- **Quality drift.** A fallback model may produce a weaker plan. Mitigation: the run is marked DEGRADED and the model is recorded, so evaluation can separate fallback runs.
- **Latency.** A timeout on the primary delays the fallback by the timeout. Mitigation: keep the primary timeout bounded, and test the ceiling in the outage drills.
- **Unknown tool support.** Not every hosted model supports tool calls cleanly. Mitigation: the `supports_tools` flag, plus a live check per model before enabling it.
- **Cost undercount.** Unpriced fallback spend is excluded from the cap. Mitigation: logged per UTC day, and prices can be added per model.
- **Free-route data sharing.** Token Harbor's permanent free routes require sharing prompts and responses, which may be retained and used for training by the provider and its upstreams. Our prompts contain trip requests and preferences. Mitigation: enabling the free routes is a recorded owner decision (task 0.6), and user-facing privacy text must disclose it (task 0.7). A paid route can replace the free one without code changes.
- **Free-route rate caps and allowance.** Free accounts are capped at 60 requests per minute and 1,800 per hour, shared across all users of the backend, and the 7-day allowance is unpublished. A tool-loop generation makes several calls, so the cap is reached quickly under real traffic. Mitigation: the 403 failover (decision 3) moves to the next fallback, and the Token Harbor entry can be removed from the chain without a code change.
- **Rotating free lineup.** `:free` ids change over time. Mitigation: the startup id check (decision 7) disables an absent id rather than failing mid-generation.
- **Jurisdiction.** Token Harbor's terms say the service is restricted in certain jurisdictions and do not name them. Mitigation: owner confirmation before enabling the entry (task 0.8).
- **Config drift.** A key set for the wrong provider (as with `xai-` under `GORQ_API_KEY`) fails only at call time. Mitigation: a startup check logs the key prefix class per provider (never the value) when a fallback is enabled.
