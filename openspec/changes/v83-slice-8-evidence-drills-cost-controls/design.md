## Context

See `proposal.md` for motivation. The constraints that shape the approach, each verified in the current tree:

- `PlannerService.generate` (`src/planner/service.py`) never measures wall time. `EvaluationService.record_generation` reads `state["generation_time_ms"] or 0`, and no code writes that key.
- `_generation_trace_metadata` reads `run_id`, `location_strategy`, `llm_provider`, `llm_fallback_reason` from state, and nothing writes them. The router owns `run_id` and does not pass it to `generate`. `search_area["strategy"]` already exists in state when the V2 location path ran.
- `generate` handles `TimeoutError` and `GraphRecursionError` only. The router calls `task.cancel()` on disconnect, so a `CancelledError` skips `record_evaluation`.
- `TripEvaluation` has no run context, no cost column, and no standalone `created_at` index (only `(destination_id, created_at)`).
- The planner cache key (`src/planner/cache.py`) includes destination, normalized input, days, base coords, an optional location suffix, and an optional reasoning suffix. It does not include `TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED` or `CANONICAL_TRIP_V2_ENABLED`. With a one-hour TTL, a flag-on result can be served after the flag is turned off, so the kill-switch is not a complete rollback through the cache. **The owner deferred the cache fix to a later spec** (see D4). This change records the gap and holds the affected flags instead of fixing it.
- `get_settings()` is `lru_cache`d, and the compiled planner graph is a process singleton. Any in-process flag toggling must account for both.
- LLM replay fixtures under `evals/replay/` are keyed by the prompt content. Any prompt change invalidates the matching fixtures.
- The LLM gateway has no fallback model. Soft fallbacks that exist today are default preferences and the template narrative. A fallback model is planned as its own change, so run-context and trace fields stay nullable and additive for it.
- `PlaceMedia.url` is an unvalidated `str`. The spec already requires `http` or `https`, but nothing enforces it, and no host policy exists.
- The `Dockerfile` runs one worker. `docker-compose.prod.yml` supplies env from `.env.production`.
- There is no `scripts/` aggregator. The previous Slice 8 measurement read the database through an uncommitted helper. Building one is owned by the baseline change.

## Scope split (owner decisions)

This change is the **evidence foundation**: it fixes what gets recorded so that later changes can measure it. Three neighbours own the rest, and drafted text for them is parked in `deferred/README.md`:

- **Baseline change (next spec):** measurement aggregator, measured cells, tolerances, coherence and feasibility in the eval report, gate checker, Slice 4 comparison, and the cap derivation. It needs the run context and cost recorded here.
- **Cache change (later spec):** the planner cache key flag fingerprint.
- **Fallback model change (soon):** an approved fallback model and its fallback reason. This change adds no fallback model and leaves the fields it will use nullable.

## Goals / Non-Goals

**Goals:**
- Every generation, including cancelled and timed-out ones, records a measured duration, a run context, and an optional cost, so later measurement is possible.
- Drills are reproducible by anyone (CI plus operator runner), and each drill leaves a cited evidence artifact.
- Known gaps are recorded honestly (planner cache rollback) instead of being claimed as resolved.
- Security items close only with test evidence; the spend cap is an explicit, off-by-default operator setting.

**Non-Goals:**
- No change to `travel_engine/` internals, tool registry, or SSE event names.
- No new package. No new provider SDK import. No new HTTP route (so no cancel route).
- No measurement tooling, tolerances, gate checker, or Slice 4 comparison (baseline change).
- No planner cache key change (cache change).
- No fallback model (fallback model change).
- No automatic flag advancement.
- No dashboard infrastructure beyond Langfuse and evaluation rows.

## Decisions

### D1. Timing and cancel recording live in `PlannerService`, with an injectable clock

`generate` takes a monotonic timestamp on entry and stamps `generation_time_ms` onto the final state on every path before `record_evaluation`: success, clarification, the synthetic timeout final, the recursion final, and the cancel final. The clock is a constructor argument defaulting to `time.monotonic`, so tests use a controlled clock and never sleep.

A new `except asyncio.CancelledError` branch builds a final state from `last_known_state` (aborted marker, `generation_cancelled` error, elapsed time), then runs `record_evaluation` shielded and bounded by `asyncio.timeout` with an explicit settings-driven limit, then re-raises. Write failures are logged and never mask the cancellation. The router is unchanged except for passing `run_id`.

Alternatives considered:
- *Measure in the router.* Rejected: it would miss the CLI and eval-runner callers, and the router must not own evaluation timing.
- *Write the evaluation row from the router's `finally`.* Rejected: it splits one lifecycle across two layers and breaks `AGENT.md` ("evaluation records every generation").
- *Time with `time.time()`.* Rejected: wall-clock adjustments can produce negative or inflated durations.

### D2. One pure `build_run_context`, two typed columns, one migration

A pure function in `src/evaluation/` turns `(settings, state, terminal_status, price)` into the run-context dict. Both the evaluation write and `_generation_trace_metadata` call it, so a trace and a row cannot disagree.

Schema, one additive Alembic revision:
- `run_context JSONB NULL`. `NULL` marks a legacy row, which is how the aggregator excludes pre-change rows. No default, because a default would hide legacy rows.
- `llm_cost_estimate NUMERIC NULL`. Typed, because the cap sums it. `NULL` means unknown.
- An index on `created_at` for the day-window sum and the aggregator's window reads.

Sources of each context field:
- `run_id`: new optional `run_id` argument to `generate`, set by the router. Absent when tracking is off.
- `location_strategy`: `state["search_area"]["strategy"]` when present.
- `llm_provider`: the segment before the first `/` of the configured model route. Omitted when the model has no provider prefix; never guessed.
- `soft_fallbacks`: a named mapping from the warning and error codes the nodes already emit to fallback reasons. Task 1.x inventories the real codes first; only codes that exist are mapped.
- `validator_finding_codes`: from `v2_findings` (already written by `validate_itinerary`).
- `flags_in_effect`, `routing_mode`, `terminal_status`: from settings and the existing outcome mapper.

Alternatives considered:
- *Many typed columns.* Rejected: schema churn for every new dimension, and most fields are descriptive.
- *Langfuse-only metadata.* Rejected: the aggregator and the cap must work with keys unset, and traces are not queryable for gates.
- *Backfill legacy rows.* Rejected: the values are not recoverable, and guessing them is the failure this change exists to remove.

### D3. Cost is computed with `Decimal`, in the gateway package, from optional settings

`LLM_PRICE_INPUT_PER_MILLION` and `LLM_PRICE_OUTPUT_PER_MILLION` are `Decimal | None` settings, with an empty env value mapped to `None` by a validator. A pure `compute_cost(usage, prices)` in `src/core/llm/` returns `None` when either price or either token count is missing. `Decimal` avoids float drift in sums. The price basis is stored in `run_context` at write time.

Provider SDKs are not imported. Prices are operator input because the current model has no committed price source, and inventing one is what the specs prohibit. A deliberate zero price is valid (free tier) and distinct from unset.

Alternative considered: use LiteLLM's built-in cost map. Rejected: it needs the SDK in a second module, does not know the NIM-hosted model prices, and would silently report zero or nothing for unknown models.

### D4. Deferred: planner cache flag fingerprint (cache change)

The owner moved the cache key change to a later spec so the cache design can be discussed first. This change does not touch `src/planner/cache.py`. The gap is real and is handled honestly here:

- The drill suite proves flag on-then-off with the planner cache isolated, and labels that result as flag logic only (spec: `resilience-drill-log`).
- The drill log and `docs/v8.2/rollout_checklist.md` state the gap, name the affected flags (`TRAVEL_ENGINE_V2_ENABLED`, `VALIDATOR_V2_ENFORCE`, `READINESS_V2_ENABLED`, `CANONICAL_TRIP_V2_ENABLED`), and hold them beyond internal use.
- Operator mitigation until the fix lands is documented, not assumed: with an empty `REDIS_URL` the cache is in-memory and a restart clears it; with Redis the stale entries live until `PLANNER_CACHE_TTL_SECONDS` expires or an operator removes them. Task 4.x verifies the actual cache key prefix before the mitigation is written down.

The drafted design (suffix derived from an itinerary-affecting flag tuple, empty when all flags are off, plus a guard test that classifies every boolean flag) is parked in `deferred/README.md`.

### D5. Deferred: measurement aggregator (baseline change)

The owner decided baseline setup is the next spec. This change contributes only what that spec needs as input: the persisted `run_context` (flags, routing mode, model route, provider, terminal status), a measured `generation_time_ms` on every terminal path, and a typed cost column. The partition key `(routing_mode, flags, model)` is computable from these fields. The aggregator, minimum-sample rule, agreement and tolerance rules, `measured_cells.json`, and the eval-report coherence and feasibility wiring are parked in `deferred/README.md`. The live sample size is decided there from product goal and scope; this change fixes no number.

### D6. Drills: deterministic CI suite plus a process-scoped operator runner

CI layer (`tests/resilience/`, marked): each outage test points the dependency endpoint setting at a guaranteed-closed local port, obtained by binding an ephemeral socket and closing it (no hardcoded port), clears `get_settings` cache, and runs the real client code so the real timeout, tenacity retry, and fallback path execute. Timeouts and retry counts for the test are set through the same settings, and the live runner uses the real values.

Operator layer (`scripts/run_drills.py`): starts the API as a subprocess on an ephemeral port with an environment overlay. Process environment overrides the env file, so the operator's `.env` is never read for overrides and never edited. Safety: it never takes `DATABASE_URL` from `.env`, requires an explicit `--database-url`, and refuses a database name that does not end with a disposable suffix (named constants), and refuses `ENVIRONMENT=production`. It drives HTTP with `httpx` and writes evidence JSON to `evals/drills/`.

Evidence schema: drill id, UTC date, git sha, operator, environment class, form (`simulated` or `live`), per-assertion observed values, outcome. The drill log markdown cites the artifact path.

Flag on-then-off drill: runs the same suite flag-on then flag-off in a fresh process per leg, with the planner cache isolated, so the flag-off leg can be compared to the flag-off baseline. An in-process test toggles with `get_settings.cache_clear()` to prove the compiled graph singleton does not leak. This proves flag logic only. Because the cache key fix is deferred (D4), the log entry says so and the planner cache gap stays open.

SSE drill: with run tracking on, disconnect mid-generation, assert terminal `cancelled` / `client_disconnect`, no trip, then reconnect with the same `Idempotency-Key` and assert trip count stays one. Cancel drill: after disconnect, token usage stops growing after the in-flight call.

Alternatives considered:
- *Mock the clients.* Rejected for the drill layer: a mock never exercises the real timeout and retry path, which is the thing being proven. Mocks stay in the existing unit tests.
- *Docker chaos tooling.* Rejected: a new dependency and a heavier setup than a closed port provides.

### D7. Spend cap is admission control in the router's fresh path, backed by a small service

After the cache lookup and run resolution, and only on the fresh-generation branch, the router asks a `CostCapService(db)` for a decision. The service sums `llm_cost_estimate` over rows since the UTC day start (typed column, indexed). A pure `decide(spent, cap)` makes the comparison and is unit-tested separately.

On refusal the stream yields one terminal `error` frame with `code=generation_capacity_reached` and `retry_after_seconds` (seconds to the next UTC midnight, from an injectable clock). The run, when tracked, is finished as failed with that failure code. Because the response has already started, this is an SSE terminal frame, matching how `generation_timeout` and `missing_terminal` are reported, and it cannot break the HTTP envelope. Cache hits and idempotent replays return before this point, so they are never refused.

The lookup fails open with a warning, consistent with the limiter contract, because the 10/min planner limit still bounds spend during a database fault. Unpriced rows today are excluded from the sum and their count is logged once per day.

The enforced cap is an explicit operator setting that defaults to off, and this change computes no cap amount. A recommended value derived from measured cost per trip, expected volume and headroom is owned by the baseline change, so the volume assumption stays a visible input instead of a runtime formula.

Alternatives considered:
- *Compute the cap at runtime from the baseline file.* Rejected: it hides the volume assumption and couples request handling to a doc artifact.
- *Fail closed on lookup errors.* Rejected: a database blip would take generation down for a cost guard, and the rate limiter already bounds exposure.
- *Pre-stream HTTP 429/503.* Rejected: it would block cache hits and replays (they resolve after the stream starts) and would add an HTTP shape the FE must handle before the flag can ship.
- *Per-user or per-IP caps.* Out of scope.

### D8. Untrusted text uses a deterministic delimiter, not a nonce

A pure helper in `src/core/llm/` wraps untrusted text in a fixed delimited block, removes control characters, neutralizes any occurrence of the delimiter marker, and truncates to a settings-driven limit with a visible marker. The system instruction gains one fixed sentence stating that delimited content is data.

A random per-call nonce would be harder to guess, but it makes prompts non-deterministic and breaks record/replay fixtures. A deterministic delimiter plus collision neutralization gives the property that matters (the block cannot be closed from inside) without that cost.

A guardrail test parses `src/` for calls to the two gateway entry points and compares them with a test-owned registry of call sites declaring whether each carries untrusted text. An undeclared site fails. Each declared untrusted site has a test showing the delimited prompt. Because prompts change, affected replay fixtures are re-recorded and the replay gate is re-run twice; baselines are not updated to hide a drop.

`parse_preferences` receives the user's own request and is declared out of scope in the registry, with the reason.

### D9. Media URL policy is a pure validator applied at write and at read

A pure validator accepts a URL only when it is `https`, has no userinfo, and its host matches the settings allowlist by exact match or by dot-bounded subdomain match (so `evil-wikimedia.org.attacker.example` and `wikimedia.org.attacker.example` fail). The facade applies it to every provider result before a `PlaceMedia` is built, and a rejected result falls through to the next provider. The media read path also filters already-cached items, because rows stored before this change may hold URLs that would now be rejected. The DTO validator enforces the scheme as defense in depth.

The default allowlist is verified against recorded provider responses during apply and starts with the hosts those responses actually use, not a guessed list. Only free providers (OSM image tag, Wikimedia, OpenTripMap) are in scope. A paid or referral and affiliate provider is a separate change and is not added or activated here. The backend never fetches image bytes, so this controls what the FE is told to load, which is the actual exposure. Rejections are logged with provider and reason, without the query string.

### D10. Production posture is a pure check run at startup

A pure function evaluates settings and returns named faults. Lifespan logs them. In production with an empty `REDIS_URL` it logs the process-local fault and continues, because one worker is valid today. `PRODUCTION_REQUIRE_SHARED_STATE` (default false) makes it fatal for operators who run more than one worker. The check does not try to detect worker count, which is unknowable from inside one process.

### D11. Deferred: rollout gate checker (baseline change)

The gate checker reads measured cells and tolerances, which do not exist until the baseline change. It is parked in `deferred/README.md`. Until then, `docs/v8.2/rollout_checklist.md` stays the human record, and this change only updates it with the drill evidence and the planner cache hold.

### D12. Deferred: Slice 4 flag A/B comparison (baseline change)

The comparison needs derived tolerances, so it is parked with D11. Slice 4 exit stays unclaimed in `docs/v8.2/slice4_exit_status.md`.

### D13. Deliberate deviation: recording fixes have no kill-switch

Blueprint rules want every behavior change behind a kill-switch. Timing capture, run-context persistence, and cancel recording are record-keeping that `AGENT.md` already mandates ("evaluation records every generation"), they are additive, and the cancel write is bounded and fail-soft. A flag for them would add a state in which evaluation is knowingly incomplete. Revert is the rollback. The cache-key change is flag-off-neutral by construction. The cap is off by default. This is stated here so a reviewer can object.

### D14. The service is the single evaluation writer; the graph node is removed

`PlannerService.generate` called `record_evaluation` after the graph, and the graph also ran a `record_evaluation` node before END. A successful run therefore wrote two `trip_evaluations` rows. Run-context, cost, and the spend cap all read those rows, so a doubled success path would double-count spend and skew every rate. The service call is the only one that also covers timeout, recursion, clarification, and cancel, so it stays and the graph node (edge `write_narrative → END`) is removed. `record_evaluation` remains a plain function the service calls. The planner-service spec already requires the service-level write.

One consequence of the additive migration: code that writes `run_context` fails soft (a logged `record_evaluation_failed`, no row) if it runs before the migration. Deploy the migration first, as the Migration Plan says; the order is load-bearing.

Known gap: a cancel that lands during the initial destination lookup, before the graph starts, writes no row. No tokens have been spent at that point.

## Risks / Trade-offs

- [Cancel cleanup delays disconnect handling, because the router awaits the task in `finally`] → The write is bounded by an explicit timeout setting, shielded, and fail-soft. A test cancels with a hung evaluation write and asserts the cancellation still completes within the bound.
- [Prompt delimiting changes model behavior on a small model and moves the golden pass rate] → Re-record, run the gate twice, and compare with the existing baseline. A drop blocks the change; the baseline is not updated to hide it.
- [Planner cache can serve a flag-on result after the flag is turned off] → Deferred to the cache change. Mitigated here by recording the gap, holding the affected flags beyond internal use, and labeling the on-then-off drill as flag logic only. The risk stays open and is not described as resolved.
- [Live drills need a disposable stack and, for the LLM drill, an operator key and real tokens] → Operator-gated tasks with explicit stops. A drill without an artifact is not a pass.
- [Fault-injection tests could be slow or flaky because retries add wait] → Retry and timeout values are set through settings in CI, the clock is injected, and a test asserts the bounded total. The live runner uses production values.
- [Cap lookup adds a query to the fresh-generate path] → Only runs when enforcement is active, uses an indexed day window, and fails open.
- [Overlapping generates can overshoot the cap] → Documented as a soft bound, limited by the planner rate limit.
- [Unpriced rows are excluded from spend, so an operator without prices has no real cap] → The cap is inactive and a startup fault is logged when enabled without prices; unknown cost is never counted as zero.
- [Run-context fields are shaped for a fallback model that does not exist yet] → Fields stay nullable and additive, nothing is fabricated, and the fallback model change adds its own reason values.

## Migration Plan

1. Merge the migration plus instrumentation and cost recording. Deploy the migration first: it is additive and nullable, so old code ignores the columns, but new code writing before the migration loses its evaluation rows (soft-fail). Rollback is code revert; downgrade drops the columns and loses only the new context.
2. Verify the migration with upgrade, downgrade, and upgrade on a disposable database (a drill artifact, not a claim).
3. Merge the drill suite and the operator runner. Run the live drills as operator-gated tasks.
4. Merge security closure (prompt delimiting after fixture re-record and gate pass; media URL policy and free-provider allowlist; posture check).
5. Merge the spend cap with enforcement off. Enabling it needs prices, an operator-chosen cap, and a frontend sibling for `generation_capacity_reached` copy; none of that blocks merge.
6. No flag default changes anywhere in this change.

## Resolved Questions

- **Explicit cancel route:** a last resort. Not added here. Considered later only if drill evidence shows client abort is insufficient.
- **Strict production posture:** non-fatal by default (log the fault and continue). `PRODUCTION_REQUIRE_SHARED_STATE` is an opt-in setting for operators who run more than one worker.
- **Live sample size:** not set here. It is decided from product goal and scope in the baseline change.
- **Media hosts:** free providers only. Referral or affiliate providers are a separate change and are not activated now.

## Open Questions

- Which planner cache design the cache change should use (flag fingerprint in the key, versioned prefix, or another approach). Owner will discuss it later.