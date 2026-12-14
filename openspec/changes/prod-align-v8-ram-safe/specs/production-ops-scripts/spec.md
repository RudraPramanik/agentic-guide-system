## ADDED Requirements

### Requirement: Deploy never builds images on the VPS
`ops/deploy.sh` and related ops helpers MUST NOT invoke `docker build` on the VPS. Images MUST already exist locally (after `docker load` or registry pull) or be referenced as a prebuilt registry tag.

#### Scenario: Deploy refuses to compile on-box
- **WHEN** an operator runs `ops/deploy.sh` on the production VPS
- **THEN** the script does not run `docker build` and only pulls (when a registry image is configured) and/or recreates services from an existing image

### Requirement: Deploy defaults to api-only on tunnel-fronted hosts
`ops/deploy.sh` MUST recreate the `api` service by default (for example `docker compose … up -d api`) so an unused on-box proxy is not started. Starting optional proxy services MUST require an explicit opt-in (flag, profile, or documented argument), not a bare full-stack `up -d`.

#### Scenario: Default deploy does not start Caddy
- **WHEN** `ops/deploy.sh` runs with a valid env and image on a tunnel-fronted host
- **THEN** the `api` container is recreated with the target image and the Caddy service is not started unless the operator explicitly opts in

### Requirement: Prior image retained until health smoke succeeds
Deploy tooling MUST record the previous and current image tags/digests (deploy stamp files) and MUST NOT instruct operators to delete the previous API image until `ops/health.sh` (or equivalent public health check) succeeds for the new cutover.

#### Scenario: Stamp files support rollback
- **WHEN** `ops/deploy.sh` runs successfully
- **THEN** previous and current image identifiers are available for `ops/rollback.sh` without rebuilding

### Requirement: Post-cutover prune is documented and deferred
Ops docs/scripts MUST document reclaiming superseded local Docker images only after successful public health smoke. Prune MUST NOT remove the currently running image or the last known-good rollback image in the same step as cutover.

#### Scenario: Prune after green health
- **WHEN** public health returns 200 for the new image and the operator follows prune guidance
- **THEN** unused older API images may be removed while the running and last-good rollback images remain

## MODIFIED Requirements

### Requirement: Ops scripts exist for production lifecycle
The repository SHALL provide executable scripts under `ops/` for: `migrate.sh`, `deploy.sh`, `health.sh`, `status.sh`, `logs.sh`, `rollback.sh`, and `backup.sh`. Each script MUST use `docker-compose.prod.yml` (API required; on-box TLS proxy optional) and MUST NOT start local PostGIS, Qdrant, or Redis containers.

#### Scenario: Operator lists available ops commands
- **WHEN** an operator lists `ops/`
- **THEN** all seven lifecycle scripts are present and executable

### Requirement: Deploy pulls image and restarts compose stack
`ops/deploy.sh` MUST accept an optional image tag or digest (default: local `wandr-api:prod` or registry image set via env). When a registry image is configured it MAY run `docker compose -f docker-compose.prod.yml pull` for `api`. It MUST recreate the `api` service with `up -d api` by default and MUST NOT run `docker build` on the VPS. It MUST NOT require starting Caddy for a successful deploy on tunnel-fronted hosts.

#### Scenario: Deploy restarts API and proxy
- **WHEN** `ops/deploy.sh` runs with valid env and image available and the operator has explicitly opted into the on-box proxy
- **THEN** `docker compose -f docker-compose.prod.yml` reports API and Caddy running

#### Scenario: Deploy recreates API without requiring proxy
- **WHEN** `ops/deploy.sh` runs with valid env and image available on a tunnel-fronted host (default path)
- **THEN** `docker compose -f docker-compose.prod.yml` reports the `api` service running on the configured publish/expose ports and does not require Caddy to be started

### Requirement: Health script smoke-checks production API
`ops/health.sh` MUST call `GET /api/v1/health` against the configured public API base URL (from env or argument) and exit 0 only on HTTP 200. It MUST NOT require an on-box Caddy container to be running when TLS is terminated externally (e.g. Cloudflare Tunnel). It MAY optionally check TLS reachability to the public hostname.

#### Scenario: Healthy API passes smoke
- **WHEN** the API is reachable at the public hostname (via tunnel or proxy) and health returns 200
- **THEN** `ops/health.sh` exits 0

#### Scenario: Down API fails smoke
- **WHEN** the API is unreachable or health is non-200
- **THEN** `ops/health.sh` exits non-zero

### Requirement: Rollback redeploys previous image tag
`ops/rollback.sh` MUST redeploy a previously recorded image tag (from a deploy stamp file or explicit argument) by recreating `api` with that image, without running Alembic downgrade unless explicitly documented as out of scope. Rollback MUST NOT require starting Caddy on tunnel-fronted hosts.

#### Scenario: Rollback to prior tag
- **WHEN** `ops/rollback.sh <previous-tag>` runs and the image exists locally or in registry
- **THEN** compose restarts `api` with the prior image and `health.sh` can be run afterward

### Requirement: Status and logs wrap compose observability
`ops/status.sh` MUST print compose service status for the prod stack with emphasis on `api`. `ops/logs.sh` MUST tail API logs via `docker compose logs` with a sensible default follow mode; Caddy logs are optional and only relevant when that service is running.

#### Scenario: Operator inspects running stack
- **WHEN** `ops/status.sh` runs on a tunnel-fronted host with only `api` up
- **THEN** output shows the `api` container is up and does not treat a stopped Caddy service as a hard failure
