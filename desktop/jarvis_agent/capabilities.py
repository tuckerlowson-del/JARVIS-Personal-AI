"""Runtime discovery for the actual Linux desktop and optional integrations."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

import psutil


def _command_output(args: list[str], timeout: float = 2.0) -> str:
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)
        return result.stdout.strip() if result.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def display_size() -> tuple[int, int] | None:
    output = _command_output(["xrandr", "--current"])
    for line in output.splitlines():
        if " connected" in line:
            for token in line.split():
                if "+" in token and "x" in token:
                    width, _, rest = token.partition("x")
                    height = rest.split("+", 1)[0]
                    try:
                        return int(width), int(height)
                    except ValueError:
                        continue
    return None


def graphics_adapter() -> str | None:
    output = _command_output(["lspci", "-nnk"])
    lines = output.splitlines()
    for index, line in enumerate(lines):
        if "VGA compatible controller" in line or "3D controller" in line or "Display controller" in line:
            details = [line.strip()]
            if index + 1 < len(lines) and "Kernel driver in use" in lines[index + 1]:
                details.append(lines[index + 1].strip())
            return " | ".join(details)
    return None


def installed_encoder_report() -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {"available": False, "hardware_h264": False, "software_h264": False}
    output = _command_output([ffmpeg, "-hide_banner", "-encoders"], timeout=3.0)
    encoders = [line.strip().split()[1] for line in output.splitlines() if line.strip().startswith("V") and len(line.strip().split()) > 1]
    return {
        "available": True,
        "encoders": encoders,
        "hardware_h264": any(any(term in name.lower() for term in ("vaapi", "qsv", "nvenc", "amf")) for name in encoders),
        "software_h264": any("264" in name.lower() for name in encoders),
        "ffmpeg_path": ffmpeg,
    }


def audio_report() -> dict[str, Any]:
    pactl = shutil.which("pactl")
    if not pactl:
        return {"available": False, "sources": []}
    output = _command_output([pactl, "list", "short", "sources"], timeout=3.0)
    sources = []
    for line in output.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            sources.append(parts[1][:128])
    return {"available": bool(sources), "sources": sources[:32]}


def wake_on_lan_report() -> dict[str, Any]:
    ethtool = shutil.which("ethtool")
    if not ethtool:
        return {"detectable": False, "interfaces": []}
    interfaces = []
    for name, stats in psutil.net_if_stats().items():
        if name == "lo" or not stats.isup:
            continue
        output = _command_output([ethtool, name], timeout=2.0)
        supported = next((line.split(":", 1)[1].strip() for line in output.splitlines() if line.strip().startswith("Supports Wake-on:")), "")
        enabled = next((line.split(":", 1)[1].strip() for line in output.splitlines() if line.strip().startswith("Wake-on:")), "")
        interfaces.append({"name": name, "supported_modes": supported[:32], "enabled_mode": enabled[:32]})
    return {"detectable": bool(interfaces), "interfaces": interfaces[:16]}


def discover_capabilities() -> dict[str, Any]:
    session_type = os.environ.get("XDG_SESSION_TYPE", "unknown").lower()
    x11 = bool(os.environ.get("DISPLAY")) and session_type in {"x11", "unknown"}
    wayland = bool(os.environ.get("WAYLAND_DISPLAY")) or session_type == "wayland"
    resolution = display_size() if x11 else None
    release = {}
    try:
        release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines() if "=" in line)
    except OSError:
        pass
    audio = audio_report()
    return {
        "os": platform.platform(),
        "distribution": release.get("PRETTY_NAME", "unknown").strip('"'),
        "desktop": os.environ.get("XDG_CURRENT_DESKTOP", "unknown"),
        "session_type": session_type,
        "cpu": platform.processor() or "unknown",
        "logical_cpus": os.cpu_count() or 1,
        "memory_total_bytes": psutil.virtual_memory().total,
        "graphics": graphics_adapter(),
        "screen": {"width": resolution[0], "height": resolution[1]} if resolution else None,
        "x11_capture": x11 and bool(shutil.which("xrandr")),
        "wayland_portal_capture": wayland and bool(shutil.which("xdg-desktop-portal")),
        "input_automation": x11 and bool(shutil.which("xdotool")),
        "window_management": x11 and bool(shutil.which("wmctrl")),
        "audio_capture": bool(shutil.which("ffmpeg") and audio["available"]),
        "audio_devices": audio["sources"],
        "encoder": installed_encoder_report(),
        "wake_on_lan_configured": False,
        "tailscale": bool(shutil.which("tailscale")),
        "wake_on_lan": wake_on_lan_report(),
        "temperature_sensors": bool(getattr(psutil, "sensors_temperatures", lambda: {})()),
    }


def system_status() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path.home()))
    temperatures = {}
    try:
        for group, sensors in psutil.sensors_temperatures().items():
            for sensor in sensors:
                if sensor.current is not None:
                    temperatures[f"{group}:{sensor.label or sensor.name}"] = sensor.current
    except (AttributeError, OSError):
        pass
    battery = None
    try:
        item = psutil.sensors_battery()
        if item:
            battery = {"percent": item.percent, "charging": item.power_plugged, "seconds_left": item.secsleft}
    except (AttributeError, OSError):
        pass
    net = psutil.net_if_stats()
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.15),
        "memory": {"total_bytes": vm.total, "available_bytes": vm.available, "percent": vm.percent},
        "disk": {"total_bytes": disk.total, "free_bytes": disk.free, "percent": disk.percent},
        "network": {name: {"up": info.isup, "speed_mbps": info.speed} for name, info in net.items()},
        "battery": battery,
        "temperatures_c": temperatures,
        "agent_pid": os.getpid(),
        "session_type": os.environ.get("XDG_SESSION_TYPE", "unknown"),
    }
