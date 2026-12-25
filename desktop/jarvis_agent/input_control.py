"""Narrow X11 input adapter used only inside an explicit remote session."""

from __future__ import annotations

import re
import shutil
import subprocess
from typing import Any

from .capabilities import display_size

SAFE_KEYS = {
    "Escape", "Return", "Tab", "space", "BackSpace", "Delete", "Home", "End",
    "Page_Up", "Page_Down", "Up", "Down", "Left", "Right", "Control_L",
    "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R", "Super_L", "Super_R",
    "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12",
}
KEY_CHAR = re.compile(r"^[A-Za-z0-9]$")


class RemoteInput:
    def __init__(self) -> None:
        self.active = False

    def start(self) -> dict[str, Any]:
        if not shutil.which("xdotool") or not display_size():
            raise RuntimeError("X11 input automation is unavailable")
        self.active = True
        return {"active": True, "session": "x11-user-session"}

    def stop(self) -> dict[str, Any]:
        self.active = False
        return {"active": False}

    def _run(self, args: list[str]) -> None:
        if not self.active:
            raise PermissionError("Start an explicit remote-control session first")
        result = subprocess.run(["xdotool", *args], capture_output=True, timeout=3, check=False)
        if result.returncode:
            raise RuntimeError("X11 input command failed")

    def send(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        size = display_size()
        if not size:
            raise RuntimeError("X11 screen dimensions are unavailable")
        width, height = size
        if action == "move":
            x, y = self._coordinate(params.get("x"), width), self._coordinate(params.get("y"), height)
            self._run(["mousemove", "--sync", str(x), str(y)])
            return {"action": action, "x": x, "y": y}
        if action == "click":
            x, y = self._coordinate(params.get("x"), width), self._coordinate(params.get("y"), height)
            button = params.get("button", "left")
            buttons = {"left": "1", "middle": "2", "right": "3"}
            if button not in buttons:
                raise ValueError("Mouse button must be left, middle, or right")
            self._run(["mousemove", "--sync", str(x), str(y)])
            self._run(["click", buttons[button]])
            return {"action": action, "x": x, "y": y, "button": button}
        if action == "scroll":
            direction = params.get("direction")
            if direction not in {"up", "down", "left", "right"}:
                raise ValueError("Scroll direction is invalid")
            clicks = min(max(int(params.get("clicks", 1)), 1), 10)
            button = {"up": "4", "down": "5", "left": "6", "right": "7"}[direction]
            for _ in range(clicks):
                self._run(["click", button])
            return {"action": action, "direction": direction, "clicks": clicks}
        if action == "key":
            key = str(params.get("key", ""))
            if key not in SAFE_KEYS and not KEY_CHAR.fullmatch(key):
                raise ValueError("The requested key is not in the safe input set")
            self._run(["key", "--clearmodifiers", key])
            return {"action": action, "key": key}
        if action == "type":
            text = str(params.get("text", ""))
            if len(text) > 500 or "\x00" in text:
                raise ValueError("Text input must be at most 500 characters")
            self._run(["type", "--clearmodifiers", "--delay", "1", "--", text])
            return {"action": action, "characters": len(text)}
        raise ValueError("Unknown input action")

    @staticmethod
    def _coordinate(value: Any, bound: int) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value < bound:
            raise ValueError("Pointer coordinate is outside the desktop")
        return value
