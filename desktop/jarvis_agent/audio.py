"""Opt-in PulseAudio/PipeWire monitor capture for remote desktop audio."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from typing import Any, Awaitable, Callable


class AudioUnavailable(RuntimeError):
    pass


class SystemAudioStream:
    def __init__(self) -> None:
        self.process: asyncio.subprocess.Process | None = None
        self.reader: asyncio.Task[None] | None = None
        self.active = False

    @staticmethod
    def monitor_source() -> str:
        if not shutil.which("pactl"):
            raise AudioUnavailable("PipeWire/PulseAudio capture is unavailable")
        default = subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True, timeout=2, check=False)
        if default.returncode:
            raise AudioUnavailable("The default desktop audio output could not be read")
        sink = default.stdout.strip()
        if not sink:
            raise AudioUnavailable("No desktop audio output is configured")
        source = sink + ".monitor"
        sources = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True, timeout=2, check=False)
        if sources.returncode or not any(line.split("\t")[1:2] == [source] for line in sources.stdout.splitlines()):
            raise AudioUnavailable("The current audio output has no monitor source")
        return source

    async def start(self, send: Callable[[str, dict[str, Any]], Awaitable[None]]) -> dict[str, Any]:
        if self.active:
            return {"active": True, "sample_rate": 48000, "channels": 2}
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise AudioUnavailable("FFmpeg is not installed")
        source = await asyncio.to_thread(self.monitor_source)
        self.process = await asyncio.create_subprocess_exec(
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "pulse", "-i", source,
            "-ac", "2", "-ar", "48000", "-f", "s16le", "-acodec", "pcm_s16le", "pipe:1",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        if self.process.stdout is None:
            raise AudioUnavailable("FFmpeg did not create an audio stream")
        self.active = True

        async def pump() -> None:
            assert self.process and self.process.stdout
            try:
                while self.active:
                    chunk = await self.process.stdout.read(4096)
                    if not chunk:
                        break
                    await send("audio.frame", {"binary": b"JVA1" + chunk})
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                await send("audio.error", {"code": "capture_failed", "message": exc.__class__.__name__})
            finally:
                if self.active:
                    await send("audio.error", {"code": "capture_stopped", "message": "The host audio stream ended."})
                    await self.stop()

        self.reader = asyncio.create_task(pump(), name="jarvis-system-audio")
        await asyncio.sleep(0.2)
        if self.process.returncode is not None:
            await self.stop()
            raise AudioUnavailable("FFmpeg could not open the system audio monitor")
        return {"active": True, "sample_rate": 48000, "channels": 2, "format": "pcm_s16le"}

    async def stop(self) -> dict[str, Any]:
        reader, self.reader = self.reader, None
        process, self.process = self.process, None
        was_active = self.active
        self.active = False
        if process and process.returncode is None:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), 2)
            except TimeoutError:
                process.kill()
                await process.wait()
        if reader and reader is not asyncio.current_task() and not reader.done():
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
        return {"active": False, "stopped": was_active}
