"""Lightweight optional X11 JARVIS capsule and visible automation pointer."""
from __future__ import annotations

import os
import shutil
import subprocess
import tkinter as tk
from tkinter import ttk


class JarvisOverlay:
    def __init__(self) -> None:
        if not os.environ.get("DISPLAY"):
            raise RuntimeError("JARVIS overlay requires an active X11 desktop session")
        if not shutil.which("xdotool"):
            raise RuntimeError("Install xdotool to enable the JARVIS pointer indicator")
        self.root = tk.Tk()
        self.root.title("JARVIS")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg="#071321")
        self.root.geometry("+24+80")
        self.visible = True
        self.pointer_enabled = True
        self.drag_origin: tuple[int, int, int, int] | None = None

        self.shell = tk.Frame(self.root, bg="#0b1c30", highlightthickness=1, highlightbackground="#28baff")
        self.shell.pack(fill="both", expand=True)
        self.grip = tk.Label(self.shell, text="✦  JARVIS", fg="#d9f5ff", bg="#0b1c30",
                             font=("Sans", 10, "bold"), padx=12, pady=9, cursor="fleur")
        self.grip.pack(side="left")
        self.cursor_button = tk.Button(self.shell, text="Cursor ON", command=self.toggle_cursor,
                                       fg="#70d9ff", bg="#102b43", activebackground="#174768",
                                       activeforeground="white", relief="flat", padx=8, pady=5)
        self.cursor_button.pack(side="left", padx=3, pady=4)
        self.hide_button = tk.Button(self.shell, text="×", command=self.root.withdraw,
                                     fg="#d9f5ff", bg="#0b1c30", activebackground="#174768",
                                     activeforeground="white", relief="flat", padx=8)
        self.hide_button.pack(side="left", padx=(2, 6), pady=4)
        for widget in (self.grip, self.shell):
            widget.bind("<ButtonPress-1>", self.begin_drag)
            widget.bind("<B1-Motion>", self.drag)

        self.pointer = tk.Toplevel(self.root)
        self.pointer.overrideredirect(True)
        self.pointer.attributes("-topmost", True)
        self.pointer.configure(bg="#ff00ff")
        try:
            self.pointer.attributes("-transparentcolor", "#ff00ff")
        except tk.TclError:
            self.pointer_enabled = False
            self.cursor_button.configure(text="Cursor N/A")
        self.pointer.geometry("30x30+0+0")
        self.canvas = tk.Canvas(self.pointer, width=30, height=30, bg="#ff00ff",
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.canvas.create_oval(3, 3, 27, 27, outline="#25c8ff", width=2)
        self.canvas.create_oval(11, 11, 19, 19, fill="#25c8ff", outline="")
        self.pointer.withdraw()
        self.root.after(90, self.track_pointer)
        self.root.mainloop()

    def begin_drag(self, event: tk.Event) -> None:
        self.drag_origin = (event.x_root, event.y_root, self.root.winfo_x(), self.root.winfo_y())

    def drag(self, event: tk.Event) -> None:
        if self.drag_origin:
            sx, sy, ox, oy = self.drag_origin
            self.root.geometry(f"+{ox + event.x_root - sx}+{oy + event.y_root - sy}")

    def toggle_cursor(self) -> None:
        self.pointer_enabled = not self.pointer_enabled
        self.cursor_button.configure(text="Cursor ON" if self.pointer_enabled else "Cursor OFF")
        if not self.pointer_enabled:
            self.pointer.withdraw()

    def track_pointer(self) -> None:
        if self.pointer_enabled and self.root.state() != "withdrawn":
            try:
                output = subprocess.run(["xdotool", "getmouselocation", "--shell"],
                                        capture_output=True, text=True, timeout=0.25, check=True).stdout
                values = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
                x, y = int(values["X"]), int(values["Y"])
                self.pointer.geometry(f"30x30+{x - 15}+{y - 15}")
                self.pointer.deiconify()
                self.pointer.lift()
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                self.pointer.withdraw()
        self.root.after(90, self.track_pointer)


def main() -> None:
    JarvisOverlay()


if __name__ == "__main__":
    main()
