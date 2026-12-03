## 0. Blockers and decisions (before code)

- [ ] 0.1 Obtain a real Groq API key. Do not write it into any tracked file. Confirm the provider from the dashboard. The `.env` value previously under `GORQ_API_KEY` is an xAI key, not a Groq key.
- [ ] 0.5 Replace the xAI key. The `.env` value (now `XAI_API_KEY`) was rejected by xAI on 2026-11-27 ("Incorrect API key provided"). Get a valid key from the xAI console and keep it out of tracked files. Then add the xAI entry to `LLM_FALLBACK_MODELS` and run the live check (5.1).
- [ ] 0.2 Confirm a Gemini chat model that supports tool calls with the current `GEMINI_API_KEY`. Record the model id (not the key) in design.md.
- [ ] 0.3 Confirm the exact Groq model id that supports tool calls. Record it in design.md.
- [ ] 0.4 Decide per-model prices for the Groq and Gemini models, or confirm they stay unpriced (excluded from the spend cap). Also confirm the price for the Token Harbor `:free` entry (0 per million, design decision 7).
- [x] 0.6 Owner: enable free models in the Token Harbor dashboard (Data & privacy). Record the decision in design.md. Until this is done, `:free` calls return 403. (Confirmed by owner 2026-11-27; a live `:free` chat call and a tool call both succeeded afterwards.)
- [ ] 0.7 Owner: decide and add the user-facing privacy text. Free Token Harbor routes may retain prompts and responses for training. Trip requests and preferences pass through this route.
- [ ] 0.8 Owner: confirm that Token Harbor's jurisdiction restriction does not apply to this deployment. Terms say the service is restricted in certain jurisdictions and do not name them.

## 1. Settings

- [x] 1.1 Replace the dead `LLM_MODEL_FALLBACKS` string with an ordered fallback chain setting in `src/config.py`: entries with model, key setting name, optional API base, optional prices, and a supports-tools flag.
- [x] 1.2 Add a validator that fails startup on a malformed entry and names the entry without printing any key value.
- [x] 1.3 Add `GROQ_API_KEY` to settings. Empty means the Groq entry is disabled.
- [x] 1.4 Update `.env.example` with the new keys and no secret values. Note the misspelling fix (`GORQ_API_KEY` to `GROQ_API_KEY`) in the comment.
- [x] 1.5 Startup log names each disabled entry, never a key value.
- [x] 1.6 Add `TOKEN_HARBOR_KEY` to settings. The `.env` line `Token_harbor_key` matches it case-insensitively, so do not rename the `.env` line. Add a commented entry to `.env.example`.
- [ ] 1.7 Add the Token Harbor entry (`openai/deepseek-v4.1-flash:free`, `api_base` `https://tokenharbor.ai/v1`, `api_key_setting` `TOKEN_HARBOR_KEY`, `supports_tools` true) to the documented example in `.env.example`. Do not enable it in `.env` until 0.6 and 0.8 are done.

## 2. Gateway

- [x] 2.1 In `src/core/llm/client.py`, send each attempt its own model's key and API base. Keep the global `LLM_API_BASE` for the primary only.
- [x] 2.2 Failover on the listed failure classes after the same-model retry budget. No failover on bad request or content policy. (Reopened for 403 and reclosed by 2.6.)
- [x] 2.3 Return the resolved model on `ChatCompletionResult` and `LLMToolResponse`.
- [x] 2.4 `chat_with_tools` skips fallback entries without the supports-tools flag.
- [x] 2.5 Replay mode never calls a fallback provider. Fixture key includes the model.
- [x] 2.6 Add `litellm.PermissionDeniedError` (403) to the failover classes in `src/core/llm/client.py`, and classify provider failures by HTTP status too (401, 403, 408, 429, 500, 502, 503, 504), because LiteLLM may raise a generic `APIError` with only `status_code` set. Keep `BadRequestError` and `ContentPolicyViolationError` out.
- [x] 2.7 Startup id check (`check_free_route_ids` in `src/core/llm/client.py`, awaited in the lifespan before the startup log): for each entry whose model ends in `:free`, call the provider's model list with that entry's key. Disable the entry and log a warning if the id is absent or the lookup fails. Never log the key.

## 3. Recording and cost

- [x] 3.1 Evaluation row `llm_model` and the Langfuse generation use the resolved model.
- [x] 3.2 Run context records a fallback flag and joins the soft-fallback set so DEGRADED applies.
- [x] 3.3 Cost uses per-model prices. A fallback without prices gets no cost estimate and counts as unpriced in the spend cap.

## 4. Tests

- [x] 4.1 Failover on connection error, 5xx, timeout, rate limit, auth error, each reaching the fallback.
- [x] 4.2 No failover on bad request; error returned unchanged.
- [x] 4.3 Per-model key and base sent on each attempt; primary base never sent to a fallback.
- [x] 4.4 Resolved model recorded; primary answer sets no fallback flag.
- [ ] 4.5 Unpriced fallback has no cost estimate and is excluded from the cap sum; priced fallback is counted.
- [x] 4.6 Tool-calling skips unmarked fallbacks.
- [x] 4.7 Empty key disables the entry; startup log names it without the value.
- [x] 4.8 Malformed entry stops startup and the message contains no key value.
- [ ] 4.9 Outage drill: LLM primary down, fallback answers, run ends DEGRADED with the fallback recorded, within the generation ceiling.
- [ ] 4.10 403 from the primary falls through to the next fallback; a 403 from every model raises `llm_unavailable`.
- [x] 4.11 Startup id check disables an absent `:free` id and keeps a listed one, using a mocked model list (`tests/core/test_llm_free_route_check.py`, 14 tests).

## 5. Verification

- [ ] 5.1 Live check per fallback model with a single small call, recorded as an artifact without any key.
- [x] 5.2 Architecture tests pass; `litellm` is imported only in `src/core/llm/client.py`.
- [ ] 5.3 `openspec validate llm-provider-fallback --strict` passes.
- [ ] 5.4 Full suite run; known environment failures listed separately.
- [ ] 5.5 Live check for the Token Harbor entry after 0.6: one `:free` call with `deepseek-v4.1-flash:free`, recorded as an artifact without the key. Only run after 0.6, 0.7 and 0.8.
