## 1. Ops scripts — api-only, no on-box build

- [x] 1.1 Update `ops/deploy.sh` to recreate `api` only by default (`compose up -d api`); do not start Caddy unless explicit opt-in
- [x] 1.2 Ensure deploy path never invokes `docker build` on the VPS; keep optional registry `pull` for `api` only when image is `ghcr.io/*`
- [x] 1.3 Confirm deploy stamp files still record previous/current tags for `ops/rollback.sh` (api-only recreate)
- [x] 1.4 Adjust `ops/status.sh` / `ops/logs.sh` / `ops/health.sh` docs or behavior so a stopped Caddy is not treated as failure on tunnel-fronted hosts
- [x] 1.5 Document post-cutover image prune (keep running + last-good) in `ops/` comments or a short ops note referenced by deploy

## 2. Compose packaging — loopback + optional proxy

- [x] 2.1 Decide and implement loopback publish for tunnel hosts (`127.0.0.1:8000:8000`) via tracked `docker-compose.prod.yml` and/or `docker-compose.prod.tunnel.yml` override — pick one and document it
- [x] 2.2 Gate Caddy behind a compose profile (or equivalent) so default api-only up does not start the proxy
- [x] 2.3 Verify `docker-compose.prod.yml` still has no PostGIS/Qdrant/Redis services

## 3. Operator docs

- [x] 3.1 Update `docs/steps/blueprint_production.md` with tunnel-fronted topology, RAM-safe build-elsewhere → ship → migrate → api-only → smoke → prune sequence, and “flags stay off” for routine cutovers
- [x] 3.2 Update `docs/vps.md` with cloudflared → `127.0.0.1:8000`, ~1 GB constraints, and links to the new update path
- [x] 3.3 Align any stale “Caddy required” wording in related ops docs without rewriting unrelated ADRs

## 4. Build & ship image (off-VPS)

- [x] 4.1 From laptop or GH Actions (`skip_ssh_deploy` if using workflow), build production image from target `v8` SHA using prod Dockerfile
- [x] 4.2 Tag image as `wandr-api:<sha>` (and prepare tarball via `docker save` unless GHCR login on VPS is configured in this pass)
- [x] 4.3 On VPS: note running image id; reclaim clearly unused non-rollback images if needed for disk/RAM headroom — do not remove current `wandr-api:prod` / running digest yet

## 5. Cutover on Oracle

- [x] 5.1 Transfer and `docker load` the new image (or registry pull if login added); keep prior digest tagged for rollback
- [x] 5.2 Run `ops/migrate.sh` with `WANDR_IMAGE` pointing at the new image; abort cutover on non-zero
- [x] 5.3 Point `wandr-api:prod` / `WANDR_IMAGE` at the new digest; run updated `ops/deploy.sh` (api-only); confirm `127.0.0.1:8000` publish and cloudflared still healthy
- [x] 5.4 Run `ops/health.sh` against `https://api.explorai.online/api/v1/health`; optionally smoke destinations search and one planner SSE
- [x] 5.5 On success only: prune superseded API images while retaining last-good rollback tag; on failure: rollback via prior image + api-only recreate

## 6. Checkpoint

- [x] 6.1 Update `docs/context.md` (and `docs/app/system.md` rollup if needed) with cutover SHA / date and note that v8 flags remain at prior prod defaults
- [x] 6.2 Confirm `.env.production` on VPS was not modified to enable kill-switch flags during this change
