"""Safe application and game discovery/launch through desktop entries."""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path
from typing import Any


FIELD_CODE = re.compile(r"%[fFuUdDnNickvm]")
SKIP_EXEC_ARGS = {"%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N", "%i", "%c", "%k", "%v", "%m"}


def _desktop_roots() -> list[Path]:
    data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    roots = [data_home / "applications", Path("/usr/local/share/applications"), Path("/usr/share/applications")]
    return [root for root in roots if root.is_dir()]


def _read_desktop(path: Path) -> dict[str, str] | None:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    in_entry = False
    values: dict[str, str] = {}
    for line in lines:
        if line.strip() == "[Desktop Entry]":
            in_entry = True
            continue
        if line.startswith("[") and line.endswith("]"):
            in_entry = False
        if in_entry and "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value.strip()
    if values.get("Type") != "Application" or values.get("NoDisplay", "false").lower() == "true":
        return None
    if values.get("Hidden", "false").lower() == "true" or values.get("Terminal", "false").lower() == "true":
        return None
    return values


def discover_applications() -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for root in _desktop_roots():
        for path in root.rglob("*.desktop"):
            item = _read_desktop(path)
            if not item or not item.get("Name") or not item.get("Exec"):
                continue
            key = path.name
            found.setdefault(key, {
                "id": key,
                "name": item["Name"][:128],
                "generic_name": item.get("GenericName", "")[:128],
                "categories": item.get("Categories", "").split(";"),
                "desktop_file": str(path),
            })
    return sorted(found.values(), key=lambda value: value["name"].casefold())


def _desktop_entry(app_id: str) -> tuple[Path, dict[str, str]]:
    if "/" in app_id or "\\" in app_id or not app_id.endswith(".desktop"):
        raise ValueError("Choose an application from the discovered list")
    for root in _desktop_roots():
        path = root / app_id
        if path.is_file():
            values = _read_desktop(path)
            if values:
                return path, values
    raise FileNotFoundError("The selected application is no longer installed")


def launch_application(app_id: str) -> dict[str, Any]:
    path, entry = _desktop_entry(app_id)
    try:
        raw = shlex.split(entry["Exec"], posix=True)
    except ValueError as exc:
        raise ValueError("The desktop entry has invalid launch arguments") from exc
    args: list[str] = []
    for arg in raw:
        if arg in SKIP_EXEC_ARGS:
            continue
        arg = FIELD_CODE.sub("", arg.replace("%%", "%"))
        if arg:
            args.append(arg)
    if not args:
        raise ValueError("The desktop entry has no launch executable")
    executable = args[0]
    if os.path.isabs(executable):
        if not Path(executable).exists():
            raise FileNotFoundError(f"Application executable is missing: {executable}")
    elif shutil.which(executable) is None:
        raise FileNotFoundError(f"Application executable is not on PATH: {executable}")
    process = subprocess.Popen(args, cwd=str(Path.home()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False, start_new_session=True)
    try:
        process.wait(timeout=0.35)
        if process.returncode:
            raise RuntimeError(f"Application exited immediately with code {process.returncode}")
    except subprocess.TimeoutExpired:
        pass
    return {"id": app_id, "name": entry["Name"], "pid": process.pid, "started": True}


def discover_games() -> list[dict[str, Any]]:
    entries = discover_applications()
    games = [entry for entry in entries if any("game" in category.lower() for category in entry["categories"]) or "steam" in entry["id"].lower()]
    steam_root = Path.home() / ".local/share/Steam/steamapps"
    for manifest in steam_root.glob("appmanifest_*.acf"):
        try:
            contents = manifest.read_text(encoding="utf-8", errors="replace")
            name_match = re.search(r'"name"\s+"([^"]{1,128})"', contents)
            app_match = re.search(r'"appid"\s+"(\d+)"', contents)
        except OSError:
            continue
        if name_match and app_match:
            games.append({"id": f"steam:{app_match.group(1)}", "name": name_match.group(1), "generic_name": "Steam game", "categories": ["Game"], "desktop_file": ""})
    return sorted({item["id"]: item for item in games}.values(), key=lambda value: value["name"].casefold())


def launch_game(game_id: str) -> dict[str, Any]:
    if game_id.startswith("steam:"):
        app_id = game_id.removeprefix("steam:")
        if not app_id.isdecimal() or shutil.which("steam") is None:
            raise FileNotFoundError("Steam or the selected game is not available")
        process = subprocess.Popen(["steam", "steam://rungameid/" + app_id], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False, start_new_session=True)
        return {"id": game_id, "pid": process.pid, "started": True}
    return launch_application(game_id)


def visible_windows() -> list[dict[str, Any]]:
    """Return visible X11 window metadata without reading window contents."""
    wmctrl = shutil.which("wmctrl")
    if not wmctrl:
        return []
    try:
        output = subprocess.run([wmctrl, "-lpG"], capture_output=True, text=True, timeout=2, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if output.returncode:
        return []
    windows: list[dict[str, Any]] = []
    psutil = __import__("psutil")
    for line in output.stdout.splitlines():
        fields = line.split(None, 8)
        if len(fields) < 9 or not fields[2].isdecimal():
            continue
        pid = int(fields[2])
        try:
            process_name = psutil.Process(pid).name()[:128]
        except (OSError, psutil.Error):
            process_name = "unknown"
        windows.append({"window_id": fields[0], "pid": pid, "process": process_name, "title": fields[8][:256]})
    return windows
