"""Optional outbound WSS bridge with bounded exponential reconnect."""

from __future__ import annotations

import asyncio
import random
import urllib.parse
from typing import Any, Awaitable, Callable

import aiohttp


class RelayClient:
    def __init__(self, relay_base_url: str, device_id: str, serve_connection: Callable[[Any], Awaitable[None]]) -> None:
        parsed = urllib.parse.urlsplit(relay_base_url)
        if parsed.scheme != "wss" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("Relay URL must be a credential-free wss:// URL")
        base_path = parsed.path.rstrip("/")
        if not base_path.endswith("/v1/relay"):
            base_path += "/v1/relay"
        self.endpoint = urllib.parse.urlunsplit(("wss", parsed.netloc, f"{base_path}/{device_id}/host", "", ""))
        self.serve_connection = serve_connection
        self._stop = asyncio.Event()

    async def run(self) -> None:
        delay = 1.0
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=10, sock_read=None)
        async with aiohttp.ClientSession(timeout=timeout, trust_env=False) as session:
            while not self._stop.is_set():
                try:
                    async with session.ws_connect(self.endpoint, heartbeat=25, max_msg_size=1_048_576) as ws:
                        delay = 1.0
                        await self.serve_connection(ws)
                except asyncio.CancelledError:
                    raise
                except (aiohttp.ClientError, OSError, RuntimeError, TimeoutError) as exc:
                    print(f"JARVIS relay disconnected ({exc.__class__.__name__}); reconnecting with backoff.")
                try:
                    await asyncio.wait_for(self._stop.wait(), delay + random.random() * min(delay, 1.0))
                except TimeoutError:
                    delay = min(delay * 2, 60.0)

    def stop(self) -> None:
        self._stop.set()
