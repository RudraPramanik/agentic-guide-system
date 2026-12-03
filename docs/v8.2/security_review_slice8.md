# Security review — Slice 8.4 (§15)

Review date: 2026-11-19. Status: **partial** — controls cited below; open items listed at the end. A control without a path/test citation stays open.

| §15 control | Evidence | Status |
|---|---|---|
| Untrusted retrieved text not treated as instructions | `wrap_untrusted` in `src/core/llm/hygiene.py`. Call-site registry `tests/architecture/test_llm_call_sites.py`. Delimiter tests `tests/core/test_untrusted_text.py`. Rendered prompts `tests/planner/test_untrusted_prompts.py`. Injected venue is not a stop: `tests/planner/test_untrusted_catalog.py`. `parse_preferences` is declared out of scope (the traveler's own request). | met |
| Tool allowlists (registry) | `src/planner/tools` registry + phase gates; architecture tests under `tests/architecture/` | met (cite registry + arch tests) |
| Pydantic validation on tool args | Tool schemas / envelopes in planner tools | met |
| Ownership on trips | `assert_can_access` + guest `wandr_session` vs `Trip.session_id` (`src/trips/`) | met |
| Ownership on planner runs | Run GET ownership aligned with trips (Slice 1) | met — re-verify in drill |
| Geometry validation / radius clamp | Location search-area builder clamps radius (`src/location_intelligence/`) | met for V2 path when flag on |
| SSRF posture on provider URLs | Media URLs: https-only, no userinfo, dot-bounded host allowlist. Tests: `tests/geo/test_media_url_policy.py` (including `evil-wikimedia.org.attacker.example`). Meeting this item does not advance `MEDIA_ENRICH_ENABLED`; the flag stays default false and is held beyond internal. | met for the media URL control; flag held |
| Wikimedia User-Agent | `WIKIMEDIA_USER_AGENT` via settings when configured | met when setting present |
| No agent DB/shell/SQL/arbitrary code | AGENT.md + architecture: tools cannot open shell; routers → services | met |
| Production rate limiting not process-local | `RedisRateLimiter` when `REDIS_URL` set (`src/core/middleware/rate_limit.py`) | **config fault if multi-worker + empty REDIS_URL** |
| Fail-open on Redis errors | Existing middleware contract | met (intentional) |

## Production Redis posture (task 4.2)

- Multi-worker API hosts **must** set a non-empty `REDIS_URL` so `get_rate_limiter()` selects `RedisRateLimiter`.
- Empty `REDIS_URL` → in-memory limiter (process-local). That is acceptable for single-worker local/dev only. It is a **configuration fault** for multi-worker production and must not be described as production-complete shared rate limiting.
- Transient Redis errors remain fail-open per existing middleware contract (unchanged).

## Cost cap (task 4.3)

Cost-per-trip is still **unmeasured**. No hard-coded currency amount was added, and no cap value ships as a default.

The enforcement mechanism is now implemented (`src/evaluation/cost_cap.py`, wired in `src/planner/router.py`). It is **off** unless `DAILY_SPEND_CAP_ENABLED` is true and both `DAILY_SPEND_CAP` and the two `LLM_PRICE_*_PER_MILLION` values are set. Enabled but incomplete logs `spend_cap_misconfigured` at startup and enforces nothing.

Behavior and its limits, stated plainly:

- **Soft bound, not a hard ceiling.** Admission compares spend recorded so far with the cap. A generation's cost is written when it ends, so generations already in flight, and any admitted between the check and their own row being written, can push the day's spend past the cap. The overshoot is bounded by concurrent generations times the cost of one, and the planner rate limit bounds concurrency. A hard ceiling would need a reservation made before the call; that is a different design and is not in this change.
- **Fail open on lookup error.** If the spend query fails, the generation is allowed and `spend_cap_lookup_failed` is logged. The choice favors availability: a database fault must not turn into a full outage of generation, and the planner rate limit still bounds spend during that fault. The cost is that the cap does not hold while the lookup is failing.
- **Unpriced rows are excluded**, not counted as zero. Their number is logged once per UTC day (`spend_cap_unpriced_rows_excluded`). Spend from rows with no cost estimate (for example a provider outage that returned no usage) is therefore invisible to the cap.
- **Only fresh generations are refused.** Cache hits and idempotent replays cost nothing new and are never refused.
- **Day boundary is UTC.** The refusal carries `retry_after_seconds` until the next UTC midnight; the client contract is in `docs/FE_guide.md` §16 (`generation_capacity_reached`).
- **The recommended cap value is not set here.** It is derived from measured cost per trip in the baseline change, so this document gives no amount.

## Open items

1. Prompt delimitation — met 2026-12-02. Citations in the table above. Not reopened here.
2. Media URL allowlist — met by `tests/geo/test_media_url_policy.py`. **Hold:** `MEDIA_ENRICH_ENABLED` stays default false and does not move past internal on the rollout board because this citation exists. A live host review before any beta enablement stays an operator step (owner: backend).
3. Daily LLM spend cap — mechanism implemented and off by default; the cap value is blocked until cost-per-trip is measured (baseline change). Owner: backend.
4. Confirm multi-worker prod deploy actually has `REDIS_URL` set (ops verify). Owner: ops.
