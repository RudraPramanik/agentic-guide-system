#!/usr/bin/env bash
# Show docker compose service status for production stack.
# Usage: ./ops/status.sh
# On tunnel-fronted hosts only `api` is expected; a stopped Caddy is OK.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPT_DIR/lib.sh"

require_env_file
echo "==> status: api is required; caddy is optional (profile proxy / WANDR_ENABLE_CADDY=1)"
compose ps
if ! compose ps --status running --services 2>/dev/null | grep -qx api; then
  # Fallback for older compose: look at full ps output
  if ! compose ps | grep -E '[[:space:]]api[[:space:]]' | grep -qi 'up'; then
    echo "error: api service is not running" >&2
    exit 1
  fi
fi
echo "==> status: api is up"
