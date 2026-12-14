#!/usr/bin/env bash
# Pull (if registry image) and recreate API only by default.
# Never runs docker build on the VPS — ship a prebuilt image (load or registry pull).
#
# Usage: ./ops/deploy.sh [git-sha-or-tag]
# Env: WANDR_ENV_FILE, WANDR_IMAGE, WANDR_GHCR_OWNER
#      WANDR_ENABLE_CADDY=1 — also start the optional on-box proxy (compose profile "proxy")
#
# After a green ./ops/health.sh, prune superseded images (keep running + last-good):
#   see ops/prune.md

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPT_DIR/lib.sh"

require_env_file

TAG="${1:-}"
if [[ -n "$TAG" ]]; then
  export WANDR_IMAGE
  WANDR_IMAGE="$(image_from_tag "$TAG")"
fi

if [[ -f "$DEPLOY_CURRENT_TAG_FILE" ]]; then
  cp "$DEPLOY_CURRENT_TAG_FILE" "$DEPLOY_PREVIOUS_TAG_FILE"
fi
echo "${TAG:-local}" >"$DEPLOY_CURRENT_TAG_FILE"

IMAGE="$(resolve_image)"
echo "==> deploy: image=$IMAGE"

# Never docker build here — image must already exist (docker load) or be pullable.
if [[ "$IMAGE" == ghcr.io/* ]]; then
  compose pull api
fi

# Default: api only (tunnel-fronted / 1GB hosts). Opt in to Caddy with WANDR_ENABLE_CADDY=1.
if [[ "${WANDR_ENABLE_CADDY:-}" == "1" ]]; then
  echo "==> deploy: api + caddy (profile proxy)"
  compose --profile proxy up -d api caddy
else
  echo "==> deploy: api only (set WANDR_ENABLE_CADDY=1 to start on-box proxy)"
  compose up -d api
fi

compose ps
echo "==> deploy: done (stamp: $DEPLOY_CURRENT_TAG_FILE)"
echo "==> deploy: keep prior image until health is green; then see ops/prune.md"
