#!/usr/bin/env bash
set -euo pipefail

ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
VERSION="$(PYTHONPATH="$ROOT" python3 -c 'from jarvis_agent import __version__; print(__version__)')"
OUT="$ROOT/dist"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

mkdir -p "$OUT" "$STAGE/jarvis-desktop-agent"
cp -a "$ROOT/jarvis_agent" "$ROOT/scripts" "$ROOT/requirements.txt" "$STAGE/jarvis-desktop-agent/"
cp "$ROOT/../README.md" "$STAGE/jarvis-desktop-agent/README.md"
ARCHIVE="$OUT/jarvis-desktop-agent-$VERSION-linux-x86_64.tar.gz"
tar -czf "$ARCHIVE" -C "$STAGE" jarvis-desktop-agent
sha256sum "$ARCHIVE" > "$ARCHIVE.sha256"
printf 'Created %s\n' "$ARCHIVE"
cat "$ARCHIVE.sha256"
