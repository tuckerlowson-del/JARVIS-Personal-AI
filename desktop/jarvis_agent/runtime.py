"""Application services and RPC dispatch; authorization is enforced here."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import socket
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Awaitable, Callable

import aiohttp

from . import PROTOCOL_VERSION, __version__
from .applications import discover_applications, discover_games, launch_application, launch_game, visible_windows
from .audio import SystemAudioStream
from .audit import AuditStore
from .capabilities import discover_capabilities, system_status
from .config import AgentConfig, KNOWN_CAPABILITIES
from .filesystem import ScopedFiles
from .input_control import RemoteInput
from .orchestrator import Orchestrator
from .permissions import ApprovalManager, PermissionPolicy
from .provider import OpenAICompatibleProvider
from .streaming import ScreenStream


class PublicResolver(aiohttp.abc.AbstractResolver):
    """Resolve public pages while refusing private or link-local DNS answers."""

    def __init__(self) -> None:
        self._resolver = aiohttp.resolver.DefaultResolver()

    async def resolve(self, host: str, port: int = 0, family: int = socket.AF_UNSPEC):
        answers = await self._resolver.resolve(host, port, family)
        if not answers or any(not ipaddress.ip_address(item["host"]).is_global for item in answers):
            raise OSError("The URL resolves to a local or non-public address")
        return answers

    async def close(self) -> None:
        await self._resolver.close()

MAC_PATTERN = re.compile(r"^(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}$")
FLATPAK_ID = re.compile(r"^[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2,}$")
SENSITIVE_TEXT = re.compile(r"(?:api[_ -]?key|password|passphrase|token|secret|private key)", re.IGNORECASE)


class RpcError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class DesktopRuntime:
    def __init__(self, config: AgentConfig, audit: AuditStore) -> None:
        self.config = config
        self.audit = audit
        self.files = ScopedFiles(config.approved_directories)
        self.approvals = ApprovalManager()
        self.policy = PermissionPolicy(config, self.approvals)
        self.input = RemoteInput()
        self.stream = ScreenStream(config.low_resource, config.stream_fps_limit)
        self.audio = SystemAudioStream()
        self.event_sender: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None
        self.provider = OpenAICompatibleProvider(config.ai_base_url, config.ai_model)
        self.orchestrator = Orchestrator(self.provider, self.dispatch)
        self._public_http_session: aiohttp.ClientSession | None = None

    def set_event_sender(self, sender: Callable[[str, dict[str, Any]], Awaitable[None]] | None) -> None:
        self.event_sender = sender
        self.approvals.set_event_sender(sender)

    async def publish(self, topic: str, payload: dict[str, Any]) -> None:
        if self.event_sender:
            await self.event_sender(topic, payload)

    async def dispatch(self, method: str, params: dict[str, Any]) -> Any:
        if not isinstance(params, dict):
            raise RpcError("invalid_params", "Params must be an object")
        try:
            if method in {"system.status", "capabilities.get", "apps.list", "games.list", "games.active", "tasks.list", "approvals.list", "memory.list", "memory.export", "devices.list"}:
                pass
            elif method == "settings.capabilities":
                return await self._change_capabilities(params)
            else:
                await self.policy.authorize(method, params)

            if method == "system.status":
                result = system_status()
                result["stream"] = self.stream.status()
                result["paired_device_count"] = len(self.config.paired_devices)
                return result
            if method == "capabilities.get":
                result = discover_capabilities()
                result["host_name"] = __import__("socket").gethostname()
                result["wake_on_lan_configured"] = bool(self.config.wol_mac)
                result["granted_capabilities"] = sorted(self.config.capabilities)
                result["ai_provider_configured"] = self.provider.configured
                return result
            if method == "apps.list":
                return {"applications": discover_applications()[:500]}
            if method == "apps.launch":
                result = launch_application(self._str(params, "app_id", 128))
                await asyncio.sleep(0.2)
                result["verified"] = __import__("psutil").pid_exists(result["pid"])
                self.audit.record("application", "launch", "success" if result["verified"] else "unverified", {"app_id": result["id"]})
                return result
            if method == "games.list":
                return {"games": discover_games()[:500]}
            if method == "games.active":
                return {"windows": visible_windows()[:100]}
            if method == "games.launch":
                result = launch_game(self._str(params, "game_id", 128))
                await asyncio.sleep(0.2)
                result["verified"] = __import__("psutil").pid_exists(result["pid"])
                self.audit.record("game", "launch", "success" if result["verified"] else "unverified", {"game_id": result["id"]})
                return result
            if method == "browser.open":
                from .security import validate_public_url
                safe = validate_public_url(self._str(params, "url", 2048))
                await self._ensure_public_host(safe.host)
                process = subprocess.Popen(["xdg-open", safe.value], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, shell=False, start_new_session=True)
                await asyncio.sleep(0.15)
                opened = __import__("psutil").pid_exists(process.pid)
                self.audit.record("browser", "open", "success" if opened else "unverified", {"host": safe.host})
                return {"url": safe.value, "opened": opened}
            if method == "browser.fetch":
                return await self._browser_fetch(self._str(params, "url", 2048))
            if method == "files.list":
                return {"entries": self.files.list(self._str(params, "path", 2048))}
            if method == "files.search":
                return {"matches": self.files.search(self._str(params, "root", 2048), self._str(params, "query", 128), int(params.get("limit", 100)))}
            if method == "files.read":
                target = self._str(params, "path", 2048)
                value = self.files.read_text(target)
                self.audit.record("files", "read", "success", {"path": target, "bytes": len(value.encode("utf-8"))})
                return {"path": target, "content": value}
            if method == "files.create":
                result = self.files.create_text(self._str(params, "path", 2048), self._str(params, "content", 2 * 1024 * 1024))
                self.audit.record("files", "create", "success", {"path": result["path"], "bytes": result["bytes"]})
                return result
            if method == "files.copy":
                result = self.files.copy(self._str(params, "source", 2048), self._str(params, "destination", 2048))
                self.audit.record("files", "copy", "success", {"source": result["source"], "destination": result["destination"]})
                return result
            if method == "files.move":
                result = self.files.move(self._str(params, "source", 2048), self._str(params, "destination", 2048))
                self.audit.record("files", "move", "success", {"source": result["source"], "destination": result["destination"]})
                return result
            if method == "files.delete":
                result = self.files.delete(self._str(params, "path", 2048))
                self.audit.record("files", "delete", "success", {"path": result["path"]})
                return result
            if method == "control.start":
                return self.input.start()
            if method == "control.stop":
                return self.input.stop()
            if method == "input.send":
                return self.input.send(self._str(params, "action", 32), params)
            if method == "stream.start":
                if not self.event_sender:
                    raise RuntimeError("No authenticated client is connected")
                resolution = params.get("resolution")
                quality = params.get("quality")
                if resolution is not None and not isinstance(resolution, str):
                    raise ValueError("Stream resolution must be a string preset")
                if quality is not None and (not isinstance(quality, int) or isinstance(quality, bool)):
                    raise ValueError("Stream quality must be a JPEG quality preset")
                return self.stream.start(str(params.get("profile", "standard")), self.publish, resolution, quality)
            if method == "stream.stop":
                await self.stream.stop_async()
                return self.stream.status()
            if method == "audio.start":
                if not self.event_sender:
                    raise RuntimeError("No authenticated client is connected")
                return await self.audio.start(self.publish)
            if method == "audio.stop":
                return await self.audio.stop()
            if method == "tasks.create":
                return await self.tasks.create(self._str(params, "text", 4000))
            if method == "tasks.list":
                return {"tasks": self.tasks.list()}
            if method == "tasks.cancel":
                return await self.tasks.cancel(self._str(params, "task_id", 128))
            if method == "approvals.list":
                return {"approvals": self.approvals.list_pending()}
            if method == "approvals.respond":
                approval_id = self._str(params, "approval_id", 128)
                digest = self._str(params, "action_digest", 128)
                approved = params.get("approved") is True
                accepted = self.approvals.respond(approval_id, approved, digest)
                if not accepted:
                    raise RpcError("approval_stale", "Approval is expired or does not match the exact action")
                self.audit.record("approval", "respond", "approved" if approved else "rejected", {"approval_id": approval_id})
                return {"accepted": True, "approved": approved}
            if method == "devices.list":
                return {"devices": [
                    {"device_id": device_id, "name": item.get("name", "Android device"), "created_at": item.get("created_at"), "last_seen": item.get("last_seen")}
                    for device_id, item in self.config.paired_devices.items()
                ]}
            if method == "devices.revoke":
                device_id = self._str(params, "device_id", 128)
                if device_id not in self.config.paired_devices:
                    raise KeyError("Paired device not found")
                del self.config.paired_devices[device_id]
                self.config.save()
                self.audit.record("security", "device_revoke", "success", {"device_id": device_id})
                return {"device_id": device_id, "revoked": True}
            if method == "memory.list":
                self._require_memory()
                return {"items": self.audit.memory_list()}
            if method == "memory.set":
                self._require_memory()
                key = self._str(params, "key", 80)
                value = self._str(params, "value", 2000)
                if SENSITIVE_TEXT.search(key) or SENSITIVE_TEXT.search(value):
                    raise ValueError("JARVIS memory cannot store credentials or secrets")
                self.audit.memory_set(key, value)
                self.audit.record("memory", "set", "success", {"key": key})
                return {"key": key, "stored": True}
            if method == "memory.delete":
                self._require_memory()
                key = self._str(params, "key", 80)
                deleted = self.audit.memory_delete(key)
                self.audit.record("memory", "delete", "success", {"key": key})
                return {"key": key, "deleted": deleted}
            if method == "memory.export":
                self._require_memory()
                return {"items": self.audit.memory_list()}
            if method == "system.package_install":
                package_id = self._str(params, "package_id", 200)
                if not FLATPAK_ID.fullmatch(package_id):
                    raise ValueError("Enter a fully qualified Flathub application ID")
                return await self._install_flathub(package_id)
            if method == "wol.send":
                return self._send_wol()
            if method == "tasks._run_text":
                return await self.orchestrator.handle(self._str(params, "text", 4000), params.get("cancel_event") or asyncio.Event())
            raise RpcError("method_not_found", f"Unknown RPC method: {method}")
        except RpcError:
            raise
        except PermissionError as exc:
            raise RpcError("permission_denied", str(exc)) from None
        except KeyError as exc:
            raise RpcError("not_found", str(exc).strip("'")) from None
        except FileNotFoundError as exc:
            raise RpcError("not_found", str(exc)) from None
        except (ValueError, TypeError) as exc:
            raise RpcError("invalid_params", str(exc)) from None
        except Exception as exc:
            self.audit.record("runtime", method, "failed", {"error": exc.__class__.__name__})
            raise RpcError("execution_failed", str(exc)[:500]) from None

    @property
    def tasks(self):
        from .tasks import TaskManager
        if not hasattr(self, "_tasks"):
            self._tasks = TaskManager(self.audit, self._run_task, self.publish)
        return self._tasks

    async def _run_task(self, text: str, cancelled: asyncio.Event) -> Any:
        return await self.orchestrator.handle(text, cancelled)

    async def _change_capabilities(self, params: dict[str, Any]) -> dict[str, Any]:
        enable = params.get("enable", [])
        disable = params.get("disable", [])
        if not isinstance(enable, list) or not isinstance(disable, list) or not all(isinstance(item, str) for item in enable + disable):
            raise ValueError("enable and disable must be lists of capability names")
        if set(enable + disable) - KNOWN_CAPABILITIES:
            raise ValueError("The request contains an unknown capability")
        if set(enable) & set(disable):
            raise ValueError("A capability cannot be enabled and disabled in the same request")
        self.config.capabilities.update(enable)
        self.config.capabilities.difference_update(disable)
        self.config.save()
        self.audit.record("permissions", "update", "success", {"enabled": enable, "disabled": disable})
        return {"capabilities": sorted(self.config.capabilities)}

    @staticmethod
    def _str(params: dict[str, Any], name: str, max_length: int) -> str:
        value = params.get(name)
        if not isinstance(value, str) or len(value) > max_length:
            raise ValueError(f"'{name}' must be text up to {max_length} characters")
        return value

    def _require_memory(self) -> None:
        if not self.config.memory_enabled:
            raise PermissionError("User-controlled memory is disabled")

    async def _browser_fetch(self, raw_url: str) -> dict[str, Any]:
        from .security import validate_public_url
        safe = validate_public_url(raw_url)
        await self._ensure_public_host(safe.host)
        timeout = aiohttp.ClientTimeout(total=12, connect=4)
        connector = aiohttp.TCPConnector(resolver=PublicResolver())
        async with aiohttp.ClientSession(timeout=timeout, trust_env=False, connector=connector) as session:
            async with session.get(safe.value, allow_redirects=False, headers={"User-Agent": "JARVIS/0.1 (public page reader)"}) as response:
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.headers.get("Location", "")
                    redirect = urllib.parse.urljoin(safe.value, location)
                    target = validate_public_url(redirect)
                    await self._ensure_public_host(target.host)
                    raise ValueError(f"The page redirected to {target.host}; open it in the browser instead")
                if response.status >= 400:
                    raise RuntimeError(f"Public page returned HTTP {response.status}")
                content_type = response.headers.get("Content-Type", "")
                if not any(kind in content_type for kind in ("text/plain", "text/html", "application/json", "application/xml")):
                    raise ValueError("Only bounded public text pages can be fetched")
                raw = await response.content.read(1_048_577)
                if len(raw) > 1_048_576:
                    raise ValueError("Public page is larger than 1 MiB")
                encoding = response.charset or "utf-8"
                body = raw.decode(encoding, errors="replace")
                return {"url": safe.value, "status": response.status, "content_type": content_type, "text": body[:16000]}

    @staticmethod
    async def _ensure_public_host(host: str) -> None:
        try:
            addresses = await asyncio.to_thread(socket.getaddrinfo, host, None, type=socket.SOCK_STREAM)
        except OSError:
            raise ValueError("The public host could not be resolved") from None
        if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
            raise ValueError("The URL resolves to a local or non-public address")

    def _send_wol(self) -> dict[str, Any]:
        if not self.config.wol_mac or not MAC_PATTERN.fullmatch(self.config.wol_mac):
            raise PermissionError("Wake-on-LAN is not configured. Set the MAC address locally after checking hardware support.")
        mac = bytes.fromhex(self.config.wol_mac.replace(":", ""))
        packet = b"\xff" * 6 + mac * 16
        import socket as sockets
        sock = sockets.socket(sockets.AF_INET, sockets.SOCK_DGRAM)
        try:
            sock.setsockopt(sockets.SOL_SOCKET, sockets.SO_BROADCAST, 1)
            sock.sendto(packet, (self.config.wol_broadcast, 9))
        finally:
            sock.close()
        self.audit.record("power", "wake_packet", "sent", {"broadcast": self.config.wol_broadcast})
        return {"state": "wake_request_sent", "message": "Wake packet sent; JARVIS has not confirmed the PC woke."}

    async def _install_flathub(self, package_id: str) -> dict[str, Any]:
        flatpak = __import__("shutil").which("flatpak")
        if not flatpak:
            raise FileNotFoundError("Flatpak is not installed on this desktop")
        remotes = await asyncio.create_subprocess_exec(
            flatpak, "remotes", "--user", "--columns=name",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        output, _ = await asyncio.wait_for(remotes.communicate(), timeout=10)
        if remotes.returncode != 0 or "flathub" not in output.decode("utf-8", errors="replace").splitlines():
            raise ValueError("A user-scoped Flathub remote must already be configured; JARVIS will not add one automatically")
        process = await asyncio.create_subprocess_exec(
            flatpak, "install", "--user", "--noninteractive", "--assumeyes", "flathub", package_id,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=600)
        except TimeoutError:
            process.kill()
            await process.wait()
            raise TimeoutError("The approved Flatpak install exceeded ten minutes and was stopped") from None
        if process.returncode != 0:
            detail = (stderr or stdout).decode("utf-8", errors="replace")[-1000:].strip()
            raise RuntimeError(f"Flatpak installation failed: {detail or 'no package-manager details'}")
        verify = await asyncio.create_subprocess_exec(
            flatpak, "info", "--user", package_id,
            stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(verify.wait(), timeout=10)
        except TimeoutError:
            verify.kill()
            await verify.wait()
            raise RuntimeError("Flatpak did not confirm the application was installed") from None
        if verify.returncode != 0:
            raise RuntimeError("Flatpak completed without confirming the application was installed")
        self.audit.record("software", "install", "success", {"source": "flathub", "package_id": package_id})
        return {"package_id": package_id, "source": "flathub", "installed": True}
