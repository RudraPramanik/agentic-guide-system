## ADDED Requirements

### Requirement: Blueprint documents tunnel-fronted small-VPS updates
The production blueprint MUST document the live Oracle topology used for `api.explorai.online`: Cloudflare Tunnel (or equivalent) forwarding to the API on loopback, with hosted PostGIS/Qdrant/Redis. It MUST document a RAM-safe update path for ~1 GB VPS hosts: build the API image off the VPS, ship the image to the host, migrate, recreate the API service only, smoke via the public hostname, then prune superseded local images. It MUST state that starting an on-box TLS proxy (Caddy/nginx) is not required when the tunnel already terminates TLS.

#### Scenario: Operator updates API without on-box TLS proxy
- **WHEN** an operator follows the small-VPS update section of `docs/steps/blueprint_production.md`
- **THEN** they can cut over a new API image using tunnel + loopback publish without starting Caddy on the VPS

#### Scenario: Operator never builds on the 1 GB box
- **WHEN** an operator follows the RAM-safe update path
- **THEN** the documented steps forbid `docker build` on the VPS and prescribe off-box build plus image ship (`docker save`/`load` and/or registry pull)

### Requirement: Blueprint preserves prior image until smoke passes
The production blueprint MUST require retaining the previously running API image tag/digest on the VPS until public `GET /api/v1/health` succeeds for the new cutover, and MUST document rollback as recreating `api` with that prior image without Alembic downgrade.

#### Scenario: Failed smoke keeps rollback image
- **WHEN** a new image is loaded but public health smoke fails
- **THEN** the operator can restart `api` from the retained prior image without rebuilding

### Requirement: Cutover keeps feature flags at current production defaults
The production blueprint MUST state that a routine code-align cutover MUST NOT enable v8 kill-switch flags (`LOCATION_V2_ENABLED`, `MEDIA_ENRICH_ENABLED`, `LODGING_V1_ENABLED`, and other defaults-false flags in Settings) unless a separate explicit flag-rollout step is documented and approved.

#### Scenario: Code ship does not flip guidebook/V2 flags
- **WHEN** operators complete a RAM-safe `v8` image cutover using the blueprint
- **THEN** those flags remain at their pre-cutover production values (defaults false unless already set otherwise in `.env.production`)

## MODIFIED Requirements

### Requirement: Local compose remains development-only
The root `docker-compose.yml` (local PostGIS, Qdrant, Redis, and API) MUST remain documented as local development infra only and MUST NOT be prescribed as the production data plane.

#### Scenario: Blueprint separates dev and prod compose
- **WHEN** the blueprint describes containers on the VPS
- **THEN** it lists the API service as required, treats an on-box TLS proxy as optional when an external tunnel terminates TLS, and directs data stores to hosted URLs

### Requirement: Blueprint references ops script ordering
`docs/steps/blueprint_production.md` MUST document first-deploy and update order: ensure `.env.production` → ship/load new image (never build on small VPS) → `ops/migrate.sh` → optional Qdrant reindex only when dim/collection cutover requires it → api-only deploy → `ops/health.sh` → planner SSE smoke → prune superseded images after success. It MUST state that `.env` (local) and `.env.production` (VPS) are separate files.

#### Scenario: First deploy sequence is explicit
- **WHEN** an operator follows the updated blueprint
- **THEN** they run migration before cutting the long-running API to the new image and run health smoke after api-only deploy

#### Scenario: Update sequence is api-only on tunnel hosts
- **WHEN** an operator updates an existing tunnel-fronted deployment
- **THEN** the documented deploy step recreates `api` only and does not require starting Caddy

### Requirement: VPS operator notes link blueprint and ops
`docs/vps.md` MUST summarize VPS baseline steps already completed, record that production TLS fronting may be Cloudflare Tunnel to `127.0.0.1:8000`, and point to `docs/steps/blueprint_production.md` and `ops/` for application hosting (without embedding live secrets). It MUST call out ~1 GB RAM constraints: no on-box image builds; prefer api-only recreate; prune after successful smoke.

#### Scenario: Agent reads vps.md for deploy context
- **WHEN** a developer or Cursor agent opens `docs/vps.md`
- **THEN** they see next application-hosting steps, the tunnel-fronted topology note, RAM-safe update constraints, and links to ops scripts
