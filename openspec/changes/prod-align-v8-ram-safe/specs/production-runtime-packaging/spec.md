## ADDED Requirements

### Requirement: API may publish on loopback for tunnel fronting
When production compose is used behind an external tunnel, the API service MUST be publishable on loopback only (e.g. `127.0.0.1:8000:8000`) so the tunnel can reach uvicorn without exposing the API on the public host interface. Documented production packaging MUST preserve this loopback bind for tunnel-fronted hosts.

#### Scenario: Tunnel can reach API on localhost
- **WHEN** production compose is configured for Cloudflare Tunnel (or equivalent) fronting
- **THEN** the API listens such that `127.0.0.1:8000` on the VPS reaches the container and the service is not required to bind `0.0.0.0:8000` on the host

### Requirement: On-box TLS proxy is optional
Production packaging MUST treat Caddy (or nginx) as an optional compose service. Hosts that terminate TLS externally MUST be able to run with the `api` service alone. Optional proxy services SHOULD be gated (compose profile or equivalent) so a default api-only deploy does not start them.

#### Scenario: Api-only stack is valid
- **WHEN** an operator starts only the `api` service from `docker-compose.prod.yml`
- **THEN** the production packaging still satisfies the single-worker API runtime requirements without requiring a local proxy container

## MODIFIED Requirements

### Requirement: Optional VPS compose is API and proxy only
If a production compose file is provided, it MUST include the API service and MAY include an optional TLS reverse proxy. It MUST NOT start Postgres, Qdrant, or Redis containers for production. The proxy service MUST NOT be mandatory when TLS is terminated outside the VPS.

#### Scenario: Prod compose has no data services
- **WHEN** production compose is inspected
- **THEN** there is no PostGIS/Qdrant/Redis service definition intended for prod use

#### Scenario: Proxy is not mandatory
- **WHEN** production compose is used on a tunnel-fronted host
- **THEN** operators can run without starting the proxy service
