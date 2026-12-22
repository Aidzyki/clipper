#!/usr/bin/env bash
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Error: python3 is required for the Clipper TUI installer." >&2
    exit 1
fi

exec python3 "$DIR/scripts/installer_tui.py" "$@"
