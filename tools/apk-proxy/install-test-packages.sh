#!/usr/bin/env bash
# Compatibility entrypoint for historical test workflow.
set -euo pipefail
exec "$(dirname "$0")/install-packages.sh" "$@"
