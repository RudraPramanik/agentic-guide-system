## 1. Preflight inventory

- [x] 1.1 Re-read `docs/context.md`, `AGENT.md`, and `docs/steps/wandr_blueprint_version8.md` §9 rows 8.1–8.5, §14, §15, and §18 before editing. Confirm checked tasks in `openspec/changes/v83-slice-8-evidence-drills-cost-controls/tasks.md` are left as-is.
- [x] 1.2 Inventory the warning and error codes actually emitted by `parse_preferences`, `write_narrative`, `search_places`, `build_route`, and evaluation recording, plus the keys merged into gateway `token_usage`. Write the list in the PR description.
- [x] 1.3 Compare that list to `build_run_context`. Add a missing real soft-fallback code (additive, nullable) or drop a code with no emitter. If the map already matches, record that and do not reopen duration, cancel-row, media URL, or cost-column work.

## 2. Untrusted-text helper

- [x] 2.1 Add settings for the delimiter, the instruction sentence, and `UNTRUSTED_TEXT_MAX_CHARS`, with defaults, in `src/config.py` and `.env.example`. No secrets and no currency amounts.
- [x] 2.2 Add a pure `wrap_untrusted` in `src/core/llm/` that strips control characters, neutralizes the delimiter, truncates with a visible marker, and returns the instruction sentence plus exactly one data block. Unit-test collision, truncation, control characters, and "exactly one block."
- [x] 2.3 Confirm `travel_engine/` does not import the helper (`python -m pytest tests/architecture -q` stays green for the purity guards).

## 3. Call sites

- [x] 3.1 Wrap retrieved place name, summary, and tags in the agent message builder so both `chat_with_tools` calls in `agent.py` see the same block. Test the rendered messages.
- [x] 3.2 Wrap scheduled place text in `write_narrative`. Test the rendered prompt. Leave `parse_preferences` unwrapped.
- [x] 3.3 Wrap name, category, and OSM tags in place enrich. Keep the vocabulary list outside the data block. Test the rendered prompt.
- [x] 3.4 Replace the private `<untrusted>` tags in the experience reasoner and the critic with `wrap_untrusted`. Test both rendered prompts.
- [x] 3.5 Wrap case and itinerary text in the offline judge. Test the rendered prompt. The judge stays off the request path.

## 4. Guards

- [x] 4.1 Add the architecture registry of every `chat_completion(` and `chat_with_tools(` site under `src/`, with `parse_preferences` declared out of scope and a reason. A new undeclared site fails the test.
- [x] 4.2 Add the catalog test: a place summary tells the model to add a venue that is not in the retrieved catalog, the stubbed model tries to schedule it, and the saved trip has no stop for that venue. No live provider call.
- [x] 4.3 Check sibling boxes 5.3, 5.4, and 5.5 on `v83-slice-8-evidence-drills-cost-controls` only after 2.2, 3.1–3.5, 4.1, and 4.2 pass.

## 5. Replay re-record (operator)

- [x] 5.1 **[operator]** Run `python scripts/run_evals.py --destination darjeeling --record` against the active model. Do not hand-edit fixtures. Do not pass `--update-baseline`.
- [x] 5.2 **[operator]** Run `python scripts/run_evals.py --destination darjeeling --replay` twice. Both must exit 0 with the same per-case verdicts and reasons. Paste both outputs. A `replay_miss` or a non-quarantined pass-rate drop leaves this task open.
- [x] 5.3 **[operator]** Run the other destination suites `--fixtures-only` and compare them with the stored baseline. A pass-rate drop leaves this task open.
- [x] 5.4 Check sibling box 1.8 and 5.6 only after 5.2 and 5.3 pass.

## 6. Live drills (operator)

- [x] 6.1 **[operator]** On a disposable database, run migration up, down, and up through `scripts/run_drills.py` (or the alembic sequence it wraps). `--database-url` must be the disposable suffix. Refuse `ENVIRONMENT=production`. Do not read or write `.env`.
- [x] 6.2 **[operator]** Run live Qdrant, OSRM, Nominatim, and LLM outage drills. Commit each evidence file under `evals/drills/`. A 500, a ceiling breach, or a missing named fallback is a failed artifact, not a pass.
- [x] 6.3 **[operator]** Run live SSE disconnect/reconnect and client-abort cancel with run tracking on for that process only. Do not add a cancel route. Confirm token usage stops growing after the in-flight call on cancel.
- [x] 6.4 **[operator]** Run each V2 flag on-then-off with the planner cache isolated. Record that this proves flag logic only.
- [x] 6.5 Rewrite `docs/v8.2/drill_log.md` from the artifacts: path, simulated vs live, client abort as the cancel signal, and the shared-cache rollback gap. A scenario that was not run stays pending. Check sibling boxes 4.7 and 4.8 only for rows that have artifacts.

## 7. Review and rollout record

- [x] 7.1 Update `docs/v8.2/security_review_slice8.md`: mark prompt delimitation met only with the tests from 4.1 and 4.2, and the media URL item met only with the existing free-provider URL tests. Leave every other §15 item open with an owner. State the hold on `MEDIA_ENRICH_ENABLED` beyond internal.
- [x] 7.2 Update `docs/v8.2/rollout_checklist.md` from the drill artifacts, the security citations, and the planner-cache hold. Do not advance any flag. Keep `REASONING_LAYER_ENABLED=false`.
- [x] 7.3 Leave `docs/v8.2/slice4_exit_status.md` unclaimed, and do not edit `docs/v8.2/adr/017-legacy-path-retirement.md`. Check sibling boxes 5.7, 7.1, 7.2, and 7.3 when 7.1–7.3 are done.

## 8. Close-out

- [x] 8.1 Run `python -m pytest tests/ -q`, `python -m pytest tests/architecture -q`, the resilience suite, and Darjeeling `--replay` twice. Confirm no snapshot, SSE event-name, or GeoJSON contract change. Paste results.
- [x] 8.2 Write the blueprint §19 completion note for this change with those commands and results. Do not claim a gate that has no artifact. Name baselines, the planner cache fingerprint, and the fallback model as the following changes.
- [x] 8.3 Update `docs/context.md` (Last updated, Next step, the Slice 8 progress row, stubs). State which drills passed live, which stayed pending, that latency and cost cells are still unmeasured, that the cache gap is open, and that Slice 4 exit is unclaimed. Note the parent-vault follow-ups: a `symptoms.md` row for `generation_capacity_reached` and the frontend copy for it, as separate changes.
- [x] 8.4 Run `openspec validate --changes v83-slice-8-closeout --strict` and the same for `v83-slice-8-evidence-drills-cost-controls`. Check sibling boxes 8.1–8.4 only when their commands have been pasted. Do not archive either change in this task.
