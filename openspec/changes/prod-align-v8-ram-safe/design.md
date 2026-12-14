## Context

See proposal.md — Why. Live Oracle (`ubuntu@68.233.97.146`) already runs `guideagent-api-1` from `wandr-api:prod` (`89fcc51`), ~53 MiB idle, behind **cloudflared** → `127.0.0.1:8000`. Caddy image exists but is not running. Host has ~954 MiB RAM and ~2 GiB swap (~450 MiB swap already used). VPS repo is on `dev03` @ `89fcc51` with a local compose diff publishing loopback. No GHCR docker login on the box today. Local development is on `v8` with newer migrations and routers.

Existing specs: `production-deployment-blueprint`, `production-ops-scripts`, `production-runtime-packaging`. This design implements their deltas for a tunnel-fronted 1 GB cutover.

## Goals / Non-Goals

**Goals:**

- Ship a `v8` (or equivalent SHA) production image built off-box onto Oracle without OOM.
- Migrate hosted Postgres, recreate **api only**, verify public health, retain rollback image, then prune.
- Make ops scripts and docs match the live tunnel topology.

**Non-Goals:**

- Enabling v8 feature flags on this cutover.
- Changing cloudflared ingress/credentials.
- Frontend deploy or parent `infra/` scaffolding.
- Building images on the VPS; starting Caddy; mandatory GHCR (tarball path is the default until login exists).
- Qdrant reindex unless smoke/readiness proves collection/dim mismatch.

## Decisions

### 1. Image ship path: `docker save` / `load` first

**Choice:** Build on laptop or GitHub Actions (`workflow_dispatch` with `skip_ssh_deploy=true`), transfer a tarball (or pull after GHCR login), `docker load` on the VPS, tag as `wandr-api:<sha>` and `wandr-api:prod`.

**Why:** VPS has no GHCR credentials today; previous cutover used a local `wandr-api:prod` tag. Build elsewhere avoids pip/compile memory spikes on 1 GB.

**Alternatives:** GHCR pull-only (better long-term; blocked until `docker login`); build on VPS (rejected — RAM).

### 2. Default deploy target: `api` only

**Choice:** Change `ops/deploy.sh` to `compose up -d api` by default. Gate Caddy behind an explicit opt-in (env/flag/profile, e.g. `WANDR_ENABLE_CADDY=1` or compose profile `proxy`).

**Why:** Bare `up -d` would start Caddy, wasting RAM and conflicting with the documented-but-unused proxy path. Tunnel already terminates TLS.

**Alternatives:** Keep full `up -d` and document “never run it” (fragile); remove Caddy from compose entirely (loses optional direct-TLS path).

### 3. Preserve VPS loopback publish

**Choice:** Commit or document the VPS-needed `ports: ["127.0.0.1:8000:8000"]` for tunnel hosts (replace `expose`-only default in tracked compose, or use an override file / documented local edit that deploy must not clobber).

**Why:** Tunnel config points at `http://127.0.0.1:8000`. Losing the bind breaks production even if the container is healthy on the Docker network.

**Alternatives:** Change cloudflared to Docker DNS name (more coupling); keep uncommitted VPS-only diff forever (drift risk — prefer a documented, reproducible compose shape).

### 4. Migrate before long-running cutover; abort on failure

**Choice:** `ops/migrate.sh` with the **new** image against hosted `DATABASE_URL` while the old API can still run (one-off `--rm`). Only then retag/recreate `api`. If migrate fails, do not cut traffic.

**Why:** Matches existing ops contract; new `v8` migrations (planner_runs, media columns, etc.) must land before new code assumes schema.

**Alternatives:** Stop API first to free RAM (optional if migrate OOMs — fallback); migrate after cutover (risk of crash loops).

### 5. Prune only after green smoke

**Choice:** After `ops/health.sh` against `https://api.explorai.online/api/v1/health` succeeds, remove superseded API images / dangling layers. Keep current + last-good rollback tag until the next successful cutover.

**Why:** ~1.9 GB reclaimable images already on disk; pruning mid-cutover removes rollback.

### 6. Flags stay off

**Choice:** Do not add or flip `LOCATION_V2_*`, `MEDIA_ENRICH_*`, etc. in `.env.production` during this change.

**Why:** Slice 8 / system.md still treat production flag enablement as a separate evidence-gated step. Code align ≠ behavior align.

## Risks / Trade-offs

| Risk | Mitigation |
|------|------------|
| `docker load` / layer decompress spikes RAM + swap | Free reclaimable images first (`docker image prune` of unused junk, not the running tag); load one image; avoid parallel heavy jobs; watch `free -m` |
| Accidental `compose up -d` starts Caddy | Script default `up -d api`; docs + profile gate |
| Git pull on VPS overwrites loopback compose edit | Encode loopback in tracked compose or override file before pull; verify `ss`/`docker ps` ports after |
| Migration fails against hosted DB | Abort cutover; keep old API; fix schema/env; no downgrade assumed |
| Brief downtime on recreate | Accept for MVP single-worker; smoke immediately; rollback via prior image |
| OpenAPI grows but flags off → 404 on new routes | Expected; FE/prod flag rollout is a follow-up |
| No GHCR login blocks CI SSH deploy | Out of scope for mandatory path; tarball remains supported |

## Migration Plan

1. **Prep (laptop/CI):** Build `wandr-api:<sha>` from `v8` (prod Dockerfile / `requirements-prod.txt`). Optionally push GHCR with SSH deploy skipped.
2. **Prep (VPS, low risk):** Confirm cloudflared active; note current image id; reclaim clearly unused images (not `wandr-api:prod` / running id); ensure free disk.
3. **Ship:** `scp` tarball → `docker load` → tag `wandr-api:<sha>` and leave old `wandr-api:prod` digest available under another tag if retagging.
4. **Migrate:** `WANDR_IMAGE=wandr-api:<sha> ./ops/migrate.sh` (or equivalent). Stop on non-zero.
5. **Cutover:** Point `WANDR_IMAGE` / `wandr-api:prod` at new digest; `./ops/deploy.sh` → **api only**; confirm `127.0.0.1:8000` still published.
6. **Smoke:** `./ops/health.sh` on public URL; optional destinations search + one generate SSE.
7. **Prune:** Remove superseded API images; keep last-good.
8. **Docs/scripts in repo:** Update blueprint, `vps.md`, `deploy.sh` default, compose optional-proxy + loopback; brief context checkpoint.

**Rollback:** Retag/run previous digest as `wandr-api:prod`, `up -d api`, health. Do not Alembic downgrade unless a separate emergency plan is written.

## Open Questions

- Prefer committing loopback `ports` into `docker-compose.prod.yml` vs a `docker-compose.prod.tunnel.yml` override — decide at apply time; both satisfy specs if documented.
- Whether to add GHCR login on the VPS in the same apply pass (optional enhancement; not required for acceptance).
