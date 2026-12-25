#!/usr/bin/env bash
set -euo pipefail
UNIT="$HOME/.config/systemd/user/jarvis-desktop.service"
systemctl --user disable --now jarvis-desktop.service 2>/dev/null || true
if [[ -f "$UNIT" ]]; then
  rm "$UNIT"
fi
systemctl --user daemon-reload
echo "JARVIS Desktop Agent service removed. Local configuration and audit history were kept."
echo "To remove them, review and delete ~/.config/jarvis manually."
