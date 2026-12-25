"""Desktop-side permission checks and exact one-action approvals."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from .config import AgentConfig
from .security import approval_digest


APPROVAL_REQUIRED = {"files.delete", "system.package_install", "system.shutdown", "process.terminate", "settings.change"}
METHOD_CAPABILITY = {
    "apps.launch": "apps.launch",
    "games.launch": "games.launch",
    "browser.open": "browser.open",
    "browser.fetch": "browser.fetch",
    "files.list": "files.list",
    "files.search": "files.search",
    "files.read": "files.read",
    "files.create": "files.create",
    "files.copy": "files.copy",
    "files.move": "files.move",
    "files.delete": "files.delete",
    "stream.start": "stream.view",
    "audio.start": "stream.view",
    "control.start": "input.control",
    "input.send": "input.control",
    "tasks.create": "tasks.create",
    "memory.set": "memory.set",
    "memory.delete": "memory.delete",
    "wol.send": "wol.send",
}


class PermissionDenied(PermissionError):
    pass


@dataclass
class PendingApproval:
    approval_id: str
    method: str
    params: dict[str, Any]
    action_digest: str
    expires_at: float
    event: asyncio.Event
    approved: bool | None = None


class ApprovalManager:
    def __init__(self) -> None:
        self.pending: dict[str, PendingApproval] = {}
        self._send_event: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None

    def set_event_sender(self, sender: Callable[[str, dict[str, Any]], Awaitable[None]] | None) -> None:
        self._send_event = sender

    async def request(self, method: str, params: dict[str, Any], timeout: float = 90.0) -> str:
        import secrets

        approval_id = secrets.token_urlsafe(12)
        digest = approval_digest(method, params)
        approval = PendingApproval(approval_id, method, params, digest, time.time() + timeout, asyncio.Event())
        self.pending[approval_id] = approval
        if self._send_event:
            await self._send_event("approval.request", {
                "approval_id": approval_id,
                "method": method,
                "params": params,
                "action_digest": digest,
                "expires_at": approval.expires_at,
            })
        try:
            await asyncio.wait_for(approval.event.wait(), timeout)
        except TimeoutError:
            self.pending.pop(approval_id, None)
            raise PermissionDenied("Approval expired")
        self.pending.pop(approval_id, None)
        if not approval.approved:
            raise PermissionDenied("User rejected the action")
        return approval_id

    def respond(self, approval_id: str, approved: bool, digest: str) -> bool:
        pending = self.pending.get(approval_id)
        if pending is None or time.time() > pending.expires_at:
            return False
        if not __import__("hmac").compare_digest(pending.action_digest, digest):
            return False
        pending.approved = approved
        pending.event.set()
        return True

    def list_pending(self) -> list[dict[str, Any]]:
        now = time.time()
        for key in [key for key, item in self.pending.items() if item.expires_at < now]:
            self.pending.pop(key, None)
        return [{
            "approval_id": item.approval_id,
            "method": item.method,
            "params": item.params,
            "action_digest": item.action_digest,
            "expires_at": item.expires_at,
        } for item in self.pending.values()]


class PermissionPolicy:
    def __init__(self, config: AgentConfig, approvals: ApprovalManager) -> None:
        self.config = config
        self.approvals = approvals

    async def authorize(self, method: str, params: dict[str, Any]) -> None:
        if method in APPROVAL_REQUIRED:
            await self.approvals.request(method, params)
            return
        capability = METHOD_CAPABILITY.get(method)
        if capability and capability not in self.config.capabilities:
            raise PermissionDenied(f"Capability '{capability}' is disabled in JARVIS settings")

    async def authorize_delete(self, params: dict[str, Any]) -> None:
        await self.approvals.request("files.delete", params)
