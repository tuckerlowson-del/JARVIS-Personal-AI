"""Bounded X11 JPEG stream for legacy hardware without an H.264 encoder."""

from __future__ import annotations

import asyncio
import io
import struct
import time
from collections import deque
from typing import Any, Awaitable, Callable

from PIL import Image, ImageGrab


class StreamingUnavailable(RuntimeError):
    pass


class ScreenStream:
    def __init__(self, low_resource: bool = True, fps_limit: int = 12) -> None:
        self.low_resource = low_resource
        self.fps_limit = min(max(int(fps_limit), 1), 60)
        self._task: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._send: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None
        self.profile = "standard"
        self.target_fps = 30
        self.resolution = (640, 360)
        self.quality = 45 if low_resource else 60
        self._times: deque[float] = deque(maxlen=120)
        self._bytes: deque[tuple[float, int]] = deque(maxlen=120)

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(
        self,
        profile: str,
        send: Callable[[str, dict[str, Any]], Awaitable[None]],
        resolution: str | None = None,
        quality: int | None = None,
    ) -> dict[str, Any]:
        if profile not in {"standard", "high"}:
            raise ValueError("Stream profile must be 'standard' or 'high'")
        resolutions = {"360p": (640, 360), "540p": (960, 540)}
        if resolution is not None and resolution not in resolutions:
            raise ValueError("Stream resolution must be '360p' or '540p'")
        if quality is not None and (isinstance(quality, bool) or quality not in {30, 45, 60}):
            raise ValueError("JPEG quality must be 30, 45, or 60")
        if self.active:
            self.stop()
        self._stop = asyncio.Event()
        self._send = send
        self.profile = profile
        self.target_fps = 30 if profile == "standard" else 60
        self.resolution = resolutions[resolution] if resolution else ((640, 360) if profile == "standard" else (960, 540))
        self.quality = quality if quality is not None else (45 if self.low_resource else 60)
        self._times.clear()
        self._bytes.clear()
        self._task = asyncio.create_task(self._run(), name="jarvis-screen-stream")
        return self.status()

    def stop(self) -> None:
        self._stop.set()
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = None

    async def stop_async(self) -> None:
        task = self._task
        self.stop()
        if task:
            await asyncio.gather(task, return_exceptions=True)

    def status(self) -> dict[str, Any]:
        now = time.monotonic()
        current = [item for item in self._times if now - item <= 5]
        byte_count = sum(size for timestamp, size in self._bytes if now - timestamp <= 5)
        span = max(0.2, min(5.0, now - current[0])) if len(current) > 1 else 1.0
        return {
            "active": self.active,
            "profile": self.profile,
            "target_fps": self.target_fps,
            "actual_fps": round(max(0, len(current) - 1) / span, 2),
            "resolution": {"width": self.resolution[0], "height": self.resolution[1]},
            "jpeg_quality": self.quality,
            "bitrate_kbps": round(byte_count * 8 / 5 / 1000, 2),
            "encoder": "jpeg-cpu",
            "hardware_encoder": False,
            "low_resource_cap_fps": self.fps_limit,
        }

    async def _run(self) -> None:
        if not __import__("os").environ.get("DISPLAY"):
            raise StreamingUnavailable("An active X11 DISPLAY is required for screen capture")
        interval = 1 / min(self.target_fps, self.fps_limit)
        try:
            while not self._stop.is_set():
                started = time.monotonic()
                try:
                    image = await asyncio.to_thread(ImageGrab.grab, all_screens=True)
                    image = image.convert("RGB")
                    image.thumbnail(self.resolution, Image.Resampling.BILINEAR)
                    output = io.BytesIO()
                    image.save(output, format="JPEG", quality=self.quality, optimize=False, progressive=False)
                    frame = output.getvalue()
                except Exception as exc:
                    raise StreamingUnavailable(f"X11 screen capture failed: {exc.__class__.__name__}") from exc
                timestamp_ms = int(time.time() * 1000)
                if self._send:
                    await self._send("stream.frame", {"binary": b"JVS1" + struct.pack(">Q", timestamp_ms) + frame})
                now = time.monotonic()
                self._times.append(now)
                self._bytes.append((now, len(frame)))
                if len(self._times) % 24 == 0 and self._send:
                    await self._send("stream.stats", self.status())
                await asyncio.sleep(max(0.0, interval - (time.monotonic() - started)))
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if self._send:
                try:
                    await self._send("stream.error", {"code": "capture_failed", "message": str(exc)[:200]})
                except Exception:
                    pass
