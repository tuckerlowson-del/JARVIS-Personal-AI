"""TLS HTTP pairing endpoint and authenticated WebSocket RPC server."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import secrets
import ssl
import subprocess
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any

from aiohttp import WSMsgType, web

from . import PROTOCOL_VERSION
from .audit import AuditStore
from .config import AgentConfig, config_path
from .protocol import MAX_MESSAGE_BYTES, ProtocolError, validate_envelope
from .runtime import DesktopRuntime, RpcError
from .relay import RelayClient
from .security import consume_pairing_code, issue_device_token, token_digest

LOG = logging.getLogger("jarvis.agent")


def _config_dir() -> Path:
    return config_path().parent


def ensure_tls_certificate(config: AgentConfig) -> tuple[Path, Path]:
    cert = Path(config.tls_cert) if config.tls_cert else _config_dir() / "tls" / "agent-cert.pem"
    key = Path(config.tls_key) if config.tls_key else _config_dir() / "tls" / "agent-key.pem"
    if not cert.is_file() or not key.is_file():
        if not __import__("shutil").which("openssl"):
            raise RuntimeError("OpenSSL is required to create the direct-connection TLS certificate")
        cert.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        result = subprocess.run(
            ["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-sha256", "-days", "1095", "-keyout", str(key), "-out", str(cert), "-subj", "/CN=JARVIS-Desktop-Agent"],
            capture_output=True,
            timeout=25,
            check=False,
        )
        if result.returncode:
            raise RuntimeError("OpenSSL could not create the local TLS certificate")
        os.chmod(key, 0o600)
        os.chmod(cert, 0o644)
        config.tls_cert = str(cert)
        config.tls_key = str(key)
        config.save()
    return cert, key


def certificate_fingerprint(cert: Path) -> str:
    raw = ssl.PEM_cert_to_DER_cert(cert.read_text(encoding="ascii"))
    return hashlib.sha256(raw).hexdigest()


class JarvisServer:
    def __init__(self, config: AgentConfig, audit: AuditStore) -> None:
        self.config = config
        self.audit = audit
        self.runtime = DesktopRuntime(config, audit)
        self.sockets: set[web.WebSocketResponse] = set()
        self.sockets_by_device: dict[str, set[Any]] = defaultdict(set)
        self.senders: dict[Any, Any] = {}
        self.limits: dict[str, deque[float]] = defaultdict(deque)
        self.application = web.Application(client_max_size=MAX_MESSAGE_BYTES)
        self.application.router.add_get("/v1/health", self.health)
        self.application.router.add_get("/v1/fingerprint", self.fingerprint)
        self.application.router.add_post("/v1/pair", self.pair)
        self.application.router.add_get("/v1/socket", self.socket)
        self.certificate, self.private_key = ensure_tls_certificate(config)

    def tls_context(self) -> ssl.SSLContext:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(str(self.certificate), str(self.private_key))
        return context

    def rate_limited(self, remote: str) -> bool:
        now = time.monotonic()
        entries = self.limits[remote]
        while entries and now - entries[0] > 600:
            entries.popleft()
        if len(entries) >= 10:
            return True
        entries.append(now)
        return False

    async def health(self, _request: web.Request) -> web.Response:
        return web.json_response({"status": "online", "protocol_version": PROTOCOL_VERSION, "agent_version": "0.1.0"})

    async def fingerprint(self, _request: web.Request) -> web.Response:
        return web.json_response({"sha256": certificate_fingerprint(self.certificate), "note": "Verify this value against the fingerprint shown in the desktop session."})

    async def broadcast(self, topic: str, payload: dict[str, Any]) -> None:
        if not self.senders:
            return
        await asyncio.gather(*(sender(topic, payload) for sender in list(self.senders.values())), return_exceptions=True)

    async def pair(self, request: web.Request) -> web.Response:
        remote = request.remote or "unknown"
        if self.rate_limited(remote):
            return web.json_response({"error": "Too many pairing attempts"}, status=429)
        try:
            payload = await request.json()
        except (json.JSONDecodeError, web.HTTPBadRequest):
            return web.json_response({"error": "Invalid JSON"}, status=400)
        if not isinstance(payload, dict):
            return web.json_response({"error": "Invalid request"}, status=400)
        code = payload.get("code")
        name = payload.get("device_name", "Android device")
        if not isinstance(code, str) or len(code) > 64 or not isinstance(name, str) or len(name) > 64:
            return web.json_response({"error": "Invalid pairing request"}, status=400)
        # Reload so a code created with `jarvis-agent pair` is visible to an already-running service.
        current_config = AgentConfig.load()
        if not consume_pairing_code(current_config, code):
            return web.json_response({"error": "Pairing code is invalid, expired, or already used"}, status=401)
        self.config.pairing_hash = current_config.pairing_hash
        self.config.pairing_expires_at = current_config.pairing_expires_at
        self.config.paired_devices = current_config.paired_devices
        device_id = secrets.token_urlsafe(12)
        token = issue_device_token()
        self.config.paired_devices[device_id] = {"name": name.strip() or "Android device", "token_hash": token_digest(token), "created_at": time.time(), "last_seen": time.time()}
        self.config.save()
        self.audit.record("security", "device_pair", "success", {"device_id": device_id, "name": name[:64]})
        return web.json_response({"device_id": device_id, "host_device_id": self.config.device_id, "token": token, "relay_url": self.config.relay_url, "protocol_version": PROTOCOL_VERSION})

    async def socket(self, request: web.Request) -> web.StreamResponse:
        ws = web.WebSocketResponse(heartbeat=25, max_msg_size=MAX_MESSAGE_BYTES, receive_timeout=90)
        await ws.prepare(request)
        await self.serve_connection(ws)
        return ws

    async def serve_connection(self, ws: Any) -> None:
        send_lock = asyncio.Lock()

        async def send(topic: str, payload: dict[str, Any]) -> None:
            if ws.closed:
                return
            async with send_lock:
                if topic == "stream.frame" and isinstance(payload.get("binary"), bytes):
                    await ws.send_bytes(payload["binary"])
                else:
                    await ws.send_json({"protocol_version": PROTOCOL_VERSION, "type": "event", "id": secrets.token_urlsafe(6), "sent_at": time.time(), "topic": topic, "payload": payload})

        pending: set[asyncio.Task[Any]] = set()
        device_id: str | None = None
        try:
            try:
                first = await asyncio.wait_for(ws.receive(), 10)
            except TimeoutError:
                await ws.close(code=1008, message=b"Authentication timed out")
                return
            if first.type != WSMsgType.TEXT:
                await ws.close(code=1008, message=b"Authentication required")
                return
            try:
                auth = validate_envelope(json.loads(first.data))
            except (json.JSONDecodeError, ProtocolError):
                await ws.close(code=1008, message=b"Invalid authentication message")
                return
            if auth.get("type") != "auth" or not isinstance(auth.get("token"), str):
                await ws.close(code=1008, message=b"Authentication required")
                return
            paired = self._find_device(auth["token"], auth["device_id"])
            if not paired:
                self.audit.record("security", "socket_auth", "rejected", {})
                await ws.close(code=1008, message=b"Authentication failed")
                return
            device_id, device = paired
            self.sockets.add(ws)
            self.sockets_by_device[device_id].add(ws)
            self.senders[ws] = send
            self.runtime.set_event_sender(self.broadcast)
            device["last_seen"] = time.time()
            self.config.save()
            async with send_lock:
                await ws.send_json({"protocol_version": PROTOCOL_VERSION, "type": "authenticated", "id": "auth", "sent_at": time.time(), "device_id": device_id})
            self.audit.record("security", "socket_auth", "success", {"device_id": device_id})
            async for message in ws:
                if message.type == WSMsgType.TEXT:
                    latest_config = AgentConfig.load()
                    self.config.paired_devices = latest_config.paired_devices
                    if device_id not in self.config.paired_devices:
                        await ws.close(code=1008, message=b"Paired device revoked")
                        break
                    try:
                        value = validate_envelope(json.loads(message.data))
                        if value.get("type") != "request":
                            raise ProtocolError("Only requests are accepted after authentication")
                    except (json.JSONDecodeError, ProtocolError) as exc:
                        await send("protocol.error", {"message": str(exc)[:200]})
                        continue
                    task = asyncio.create_task(self._handle_request(ws, send_lock, value))
                    pending.add(task)
                    task.add_done_callback(pending.discard)
                elif message.type == WSMsgType.BINARY:
                    await send("protocol.error", {"message": "Client binary frames are not supported"})
                elif message.type in {WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR}:
                    break
        finally:
            self.sockets.discard(ws)
            self.senders.pop(ws, None)
            if device_id is not None:
                device_sockets = self.sockets_by_device.get(device_id)
                if device_sockets:
                    device_sockets.discard(ws)
                    if not device_sockets:
                        self.sockets_by_device.pop(device_id, None)
            if not self.sockets:
                self.runtime.stream.stop()
                self.runtime.input.stop()
                self.runtime.set_event_sender(None)
                await self.runtime.audio.stop()
            for task in list(pending):
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

    async def _handle_request(self, ws: web.WebSocketResponse, lock: asyncio.Lock, value: dict[str, Any]) -> None:
        request_id = value["id"]
        try:
            result = await self.runtime.dispatch(value["method"], value.get("params", {}))
            payload = {"protocol_version": PROTOCOL_VERSION, "type": "response", "id": request_id, "sent_at": time.time(), "ok": True, "result": result}
        except RpcError as exc:
            payload = {"protocol_version": PROTOCOL_VERSION, "type": "response", "id": request_id, "sent_at": time.time(), "ok": False, "error": {"code": exc.code, "message": str(exc)}}
        if not ws.closed:
            try:
                async with lock:
                    await ws.send_json(payload)
            except (ConnectionError, RuntimeError):
                return
        if payload.get("ok") and value.get("method") == "devices.revoke":
            target_id = payload.get("result", {}).get("device_id")
            for target in list(self.sockets_by_device.get(target_id, set())):
                if not target.closed:
                    await target.close(code=1008, message=b"Paired device revoked")

    def _find_device(self, token: str, device_id: str) -> tuple[str, dict[str, Any]] | None:
        token_hash = token_digest(token)
        item = self.config.paired_devices.get(device_id)
        if item and __import__("hmac").compare_digest(token_hash, item.get("token_hash", "")):
            return device_id, item
        return None


async def run_server(config: AgentConfig) -> None:
    audit_path = _config_dir() / "jarvis.sqlite3"
    audit = AuditStore(audit_path)
    server = JarvisServer(config, audit)
    runner = web.AppRunner(server.application, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, config.bind_host, config.port, ssl_context=server.tls_context())
    await site.start()
    print(f"JARVIS Desktop Agent listening at https://{config.bind_host}:{config.port}")
    print(f"TLS SHA-256 fingerprint: {certificate_fingerprint(server.certificate)}")
    print("Provider secrets and pairing tokens are not logged. Press Ctrl+C to stop.")
    relay_task: asyncio.Task[Any] | None = None
    if config.relay_enabled and config.relay_url:
        try:
            relay = RelayClient(config.relay_url, config.device_id, server.serve_connection)
            relay_task = asyncio.create_task(relay.run(), name="jarvis-relay-client")
            print("Secure outbound relay connection enabled.")
        except ValueError as exc:
            print(f"Relay configuration invalid: {exc}")
    try:
        await asyncio.Event().wait()
    finally:
        if relay_task:
            relay_task.cancel()
            await asyncio.gather(relay_task, return_exceptions=True)
        await server.runtime.stream.stop_async()
        await server.runtime.audio.stop()
        await runner.cleanup()
        audit.close()
