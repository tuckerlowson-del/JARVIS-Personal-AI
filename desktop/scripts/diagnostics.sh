#!/usr/bin/env bash
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
"$ROOT/scripts/jarvis-agent" doctor
systemctl --user --no-pager status jarvis-desktop.service 2>&1 || true
