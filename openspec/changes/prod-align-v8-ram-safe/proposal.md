## Why

Production at `https://api.explorai.online` still runs a ~2‑month‑old API image (`wandr-api:prod` / `89fcc51` on branch `dev03`) while local `v8` is many commits ahead (locations/media/runs surface, newer Alembic migrations). The Oracle VPS has only ~1 GB RAM (swap already in use), so a naive `docker build` or full `compose up -d` (which would also start unused Caddy) risks OOM/thrash. Docs still describe Caddy as the TLS edge, but live traffic is Cloudflare Tunnel → `127.0.0.1:8000`.

## What Changes

- Align production API with local `v8` via a **RAM-safe cutover**: build the image **elsewhere**, ship it to the VPS (`docker save`/`load` by default; GHCR pull optional later), run Alembic from the new image, recreate **`api` only**, smoke, then prune old images.
- Encode concrete guardrails for the 1 GB box: never build on the VPS; never start Caddy on this host; keep `127.0.0.1:8000` for cloudflared; keep prior image until smoke passes; leave v8 feature flags at current prod defaults (off) for this cutover.
- Update operator docs (`blueprint_production.md`, `vps.md`) so the live topology (cloudflared + api-only) and ship-image workflow are first-class, not “Caddy required.”
- Adjust `ops/deploy.sh` (and related compose/ops guidance) so default deploy targets **`api` only** on this topology, and document post-cutover image prune + rollback stamp behavior.
- **Non-goals:** no feature-flag enablement; no FE deploy; no Qdrant reindex unless smoke proves needed; no parent `infra/` invent; no secrets committed; no change to cloudflared config unless required to keep loopback publish.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `production-deployment-blueprint`: Operator SOP MUST document the live Cloudflare Tunnel + loopback API topology, off-box image build/ship, api-only recreate, RAM guardrails, and prune-after-smoke — and MUST NOT require starting Caddy on this VPS for a normal update.
- `production-ops-scripts`: Deploy/rollback/status lifecycle MUST support api-only recreate (default for tunnel-fronted hosts), MUST NOT `docker build` on the VPS, MUST preserve a prior image stamp until smoke succeeds, and MUST document safe post-cutover image prune.
- `production-runtime-packaging`: Prod compose MUST allow API loopback publish for tunnel fronting and MUST treat Caddy as optional (not required when an external tunnel terminates TLS).

## Impact

- **Scope:** BE-only (`guideagent`). Ops scripts, `docker-compose.prod.yml` (optional profile / documented api-only usage), operator docs. Not a numbered `docs/steps/step*.md` product build step.
- **Runtime:** One production cutover of the API container on Oracle; hosted PostGIS migrations via `ops/migrate.sh`; public health at `api.explorai.online`.
- **Docs:** `docs/steps/blueprint_production.md`, `docs/vps.md`; brief checkpoint note in `docs/context.md` / `docs/app/system.md` if deploy status changes.
- **AGENT.md:** unchanged. No new packages, endpoints, or Settings keys required for the cutover. Flags stay off. `get_settings()` remains the only app env path.
- **Risks:** brief API downtime during recreate; migration failure must abort before cutting traffic to a bad image; disk/RAM spikes during `docker load` — mitigate by pruning reclaimable junk first and never overlapping build+run on the box.
