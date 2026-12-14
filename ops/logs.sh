#!/usr/bin/env bash
# Tail production compose logs.
# Usage: ./ops/logs.sh [service...]
# Default: api only (Caddy is optional on tunnel-fronted hosts)

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
source "$SCRIPT_DIR/lib.sh"

require_env_file
if [[ $# -gt 0 ]]; then
  compose logs -f --tail=100 "$@"
else
  compose logs -f --tail=100 api
fi
