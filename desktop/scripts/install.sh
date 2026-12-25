#!/usr/bin/env bash
set -euo pipefail
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Python 3 is required. No system packages were installed." >&2
  exit 1
fi

"$PYTHON" -m venv --system-site-packages "$ROOT/.venv"
VENV_PYTHON="$ROOT/.venv/bin/python"
if ! "$VENV_PYTHON" -c 'import aiohttp, cryptography, PIL, psutil' >/dev/null 2>&1; then
  if "$VENV_PYTHON" -m pip --version >/dev/null 2>&1; then
    "$VENV_PYTHON" -m pip install --disable-pip-version-check -r "$ROOT/requirements.txt"
  else
    echo "Missing Python modules. Install the project dependencies in a user environment, then rerun this script:" >&2
    echo "  python3 -m pip install --user -r '$ROOT/requirements.txt'" >&2
    echo "The installer did not run sudo or change system packages." >&2
    exit 1
  fi
fi

mkdir -p "$HOME/.config/systemd/user"
UNIT="$HOME/.config/systemd/user/jarvis-desktop.service"
cat > "$UNIT" <<EOF
[Unit]
Description=JARVIS Desktop Agent
After=graphical-session.target network-online.target

[Service]
Type=simple
WorkingDirectory=$ROOT
Environment=PYTHONPATH=$ROOT
Environment=PYTHONUNBUFFERED=1
ExecStart=$VENV_PYTHON -m jarvis_agent run
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=%h/.config/jarvis -%h/Documents -%h/Downloads -%h/Desktop

[Install]
WantedBy=default.target
EOF

systemctl --user import-environment DISPLAY WAYLAND_DISPLAY XDG_SESSION_TYPE XDG_CURRENT_DESKTOP XAUTHORITY DBUS_SESSION_BUS_ADDRESS 2>/dev/null || true
systemctl --user daemon-reload
systemctl --user enable --now jarvis-desktop.service
echo "JARVIS Desktop Agent installed as a user service."
echo "Run: $ROOT/scripts/jarvis-agent doctor"
echo "Run: $ROOT/scripts/jarvis-agent pair"
