## Context

See `proposal.md` for why this close-out exists. The instrumentation change already persists `generation_time_ms`, `run_context`, and `llm_cost_estimate`, and it already has a simulated suite in `tests/resilience/` plus `scripts/run_drills.py`. Prompt text is still assembled at each call site. `src/planner/reasoning/critic.py` and `experience_reasoner.py` wrap payloads in their own `<untrusted>` tags. `src/places/service.py` interpolates `place.name`, `place.category`, and `place.tags` straight into the enrich prompt. `src/planner/graph/nodes/agent.py` sends retrieved place text through `chat_with_tools` twice (auto, then required). `parse_preferences` sends the user's own request and stays unwrapped.

Gateway entry points today: `chat_completion` from parse preferences, write narrative, place enrich, experience reasoner, critic, and the offline judge; `chat_with_tools` from the agent node (two calls). No other `src/` caller turned up in a call-site search. The architecture guard has to keep that list honest.

`docs/v8.2/drill_log.md` still marks the provider-outage and SSE rows pending. Darjeeling `--replay` exits 1 with `replay_miss` on clean HEAD. No new external service is introduced. The hygiene helper is pure: no timeout, no retry, no network.

## Goals / Non-Goals

**Goals:**

- One pure helper owns delimiter, neutralization, control-character stripping, truncation, and the instruction sentence.
- Every gateway call site is declared. Untrusted sites use that helper. The two reasoning sites drop their private tags.
- Live drill evidence and a green Darjeeling replay are produced by running the existing tools, not by editing the log or the fixtures by hand.
- The security review and rollout checklist change only where a citation or a hold is earned.

**Non-Goals:**

- Wrapping inside `chat_completion` / `chat_with_tools` so every string is treated as untrusted. The gateway cannot tell a user request from a place summary.
- A second delimiter format kept "for the reasoning layer."
- Hand-written replay fixtures, `--update-baseline`, or a guessed drill outcome.
- Cache-key, baseline measurement, or fallback-model work.

## Decisions

### 1. Pure helper beside the gateway, applied by the caller

Put `wrap_untrusted(text) -> str` in `src/core/llm/` (new module, imported by call sites, not by `travel_engine/`). It returns the instruction sentence plus exactly one data block. Control characters are removed first. Any occurrence of the delimiter inside the text is neutralized before the block is closed. Length uses `UNTRUSTED_TEXT_MAX_CHARS` from `get_settings()`; the truncated form ends with a visible marker defined next to the helper. Delimiter and instruction sentence live in `config.py` as settings with fixed defaults, so feature code does not invent a second copy.

Call sites pass only the untrusted span. Instructions they already own stay outside the block.

Alternative: sanitize inside the gateway for every message. Rejected. `parse_preferences` would be wrapped, which the spec forbids, and the gateway would have to guess which fields are data.

Alternative: leave the reasoning `<untrusted>` tags and wrap everyone else differently. Rejected. Two formats means a delimiter collision test cannot cover both, and the spec requires one shared helper.

### 2. Call-site registry is the architecture guard

`tests/architecture/` owns a registry of `(module, qualifier, carries_untrusted)`. A scan of `src/` for `chat_completion(` and `chat_with_tools(` fails when a hit is missing from the registry. Declared untrusted sites, and the tests that pin them:

| Site | Untrusted | Where the helper runs |
|---|---|---|
| `parse_preferences` | no — user's own request | not applied; registry records the reason |
| `build_agent_messages` / agent `chat_with_tools` (both calls) | yes — retrieved places | helper wraps place name, summary, and tags in the message builder so both calls see the same block |
| `write_narrative` | yes — scheduled place text | helper on that span |
| `places` enrich | yes — name, category, OSM tags | helper on that span; vocab list stays instruction text |
| experience reasoner | yes | replace the private tags with the helper |
| critic | yes | replace the private tags with the helper |
| offline judge | yes — case and itinerary text | helper on that span |

Each untrusted row has a test that renders the prompt and asserts one block, the instruction sentence, neutralization, and the truncation marker. The agent row asserts the messages passed into both `chat_with_tools` calls.

### 3. Injected venue is a catalog test, not a live model call

The structural rule is already "a stop id must come from retrieval." The end-to-end test uses the existing planner test doubles: a place summary tells the model to add a venue that is not in the catalog, and the stubbed model tries to schedule that name. The saved trip (or the tool result that would feed it) contains no stop for that venue. No live provider. This sits beside the delimiter tests; the delimiter is not treated as a substitute for the catalog check.

### 4. Inventory before new prompt code

Before editing call sites, list the warning and error codes actually emitted by `parse_preferences`, `write_narrative`, `search_places`, `build_route`, and evaluation recording, and list the keys the gateway puts in `token_usage`. Compare that list to `build_run_context`. If a real soft-fallback code is missing from the map, add it in this change (additive, nullable). If the map names a code with no emitter, drop it. Do not invent codes. This is the unfinished preflight of the instrumentation change (its tasks 0.3 and 0.4), limited to a mismatch fix. Checked instrumentation (duration, cancel row, media URL validator, cost columns) is not reopened when the inventory matches.

### 5. Operator evidence uses the tools already in tree

Live drills go through `scripts/run_drills.py` with an explicit disposable `--database-url`, `ENVIRONMENT` not `production`, and no read or write of `.env`. Artifacts land in `evals/drills/`. The drill log is rewritten from those files. A scenario the operator cannot run stays pending and its task stays open. A failed scenario is recorded as fail with the artifact.

Darjeeling fixtures change only via `python scripts/run_evals.py --destination darjeeling --record`, then `--replay` twice. Other destinations run `--fixtures-only`. Pass rate is compared to the stored baseline. `--update-baseline` is not part of the command sequence.

Simulated tests in `tests/resilience/` stay the CI form. Their pass does not edit a live row to pass.

### 6. Docs move only with the evidence they cite

`security_review_slice8.md` gains test paths for prompt hygiene after those tests exist, and cites the existing media URL tests for the media item. Other §15 rows stay open with the owner already written there. `rollout_checklist.md` records the cache hold and the media-enrich hold and does not flip a flag. `slice4_exit_status.md` keeps the exit unclaimed. ADR-017 is not edited. `docs/context.md` is last and only states what the commands actually printed, including which drills were live versus still pending.

### 7. Sibling task list

This change is the apply surface. When a task here finishes an item still unchecked on `v83-slice-8-evidence-drills-cost-controls` (1.8, 4.7, 4.8, 5.3–5.7, 7.1–7.3, 8.1–8.4), check that sibling box in the same change so the two lists do not diverge. Do not uncheck or rewrite the sibling's completed sections.

## Risks / Trade-offs

- [Re-record shifts fixture bytes and a case fails for a real product reason] → Stop. Do not `--update-baseline`. The task stays open and the report names the case.
- [Operator cannot run live drills in this session] → Leave the rows pending. Do not paste a simulated result into a live row. Close-out of `docs/context.md` says which rows are still open.
- [OSRM live outage exceeds the generation ceiling, as the simulated drill already observed on Windows] → Record fail, file the gap (per-leg retry, no circuit breaker). Do not raise the ceiling in this change.
- [Delimiter in a place name breaks a downstream JSON prompt] → Neutralization is the point of the helper; the collision test covers it. Enrichment still parses model JSON, not the prompt.
- [Wrapping judge and narrative changes token counts] → Acceptable. Cost stays null when prices are unset. No backfill of old rows.
- [Two OpenSpec changes describe prompt hygiene] → This change is the one that implements it. The sibling spec stays as the earlier draft; behavior text matches it, plus the single-helper rule and the concrete site list.

## Migration Plan

No schema migration. Deploy is a normal API rollback: revert the helper and the call sites. Replay fixtures recorded for the new prompts are part of the same merge as the helper; reverting the code without reverting those fixtures brings back `replay_miss`, and reverting both restores the previous replay. Flag defaults do not change, so rollback does not include a flag dance. Production media enrich stays off either way.

## Open Questions

None that change the specs or the task breakdown. Whether a later baseline change measures the extra tokens from delimiting is that change's job.
