"""User-scoped configuration with atomic, restrictive writes."""

from __future__ import annotations

import json
import ipaddress
import os
import secrets
import socket
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_CAPABILITIES = {
    "system.status",
    "capabilities.get",
    "apps.list",
    "games.list",
    "tasks.list",
    "approvals.list",
    "memory.list",
    "memory.export",
}
KNOWN_CAPABILITIES = {
    "apps.launch",
    "games.launch",
    "browser.open",
    "browser.fetch",
    "files.list",
    "files.search",
    "files.read",
    "files.create",
    "files.copy",
    "files.move",
    "stream.view",
    "input.control",
    "tasks.create",
    "memory.set",
    "memory.delete",
    "wol.send",
}


def default_bind_host() -> str:
    """Choose the private address used for the default route, never a public IP."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("192.0.2.1", 9))
        address = probe.getsockname()[0]
        return address if ipaddress.ip_address(address).is_private else "127.0.0.1"
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


def config_path() -> Path:
    explicit = os.environ.get("JARVIS_CONFIG")
    if explicit:
        return Path(explicit).expanduser()
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "jarvis" / "config.json"


@dataclass
class AgentConfig:
    bind_host: str = field(default_factory=default_bind_host)
    port: int = 47825
    device_id: str = field(default_factory=lambda: secrets.token_urlsafe(18))
    capabilities: set[str] = field(default_factory=lambda: set(DEFAULT_CAPABILITIES))
    approved_directories: list[str] = field(
        default_factory=lambda: [
            str(Path.home() / "Documents"),
            str(Path.home() / "Downloads"),
            str(Path.home() / "Desktop"),
        ]
    )
    tls_cert: str = ""
    tls_key: str = ""
    relay_url: str = ""
    relay_enabled: bool = False
    pairing_hash: str = ""
    pairing_expires_at: float = 0.0
    paired_devices: dict[str, dict[str, Any]] = field(default_factory=dict)
    wol_mac: str = ""
    wol_broadcast: str = "255.255.255.255"
    low_resource: bool = True
    stream_fps_limit: int = 12
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4.1-mini"
    memory_enabled: bool = True

    @classmethod
    def load(cls, path: Path | None = None) -> "AgentConfig":
        target = path or config_path()
        if not target.exists():
            config = cls()
            config.save(target)
            return config
        raw = json.loads(target.read_text(encoding="utf-8"))
        allowed = set(cls.__dataclass_fields__)
        normalized = {key: value for key, value in raw.items() if key in allowed}
        normalized["capabilities"] = set(normalized.get("capabilities", DEFAULT_CAPABILITIES))
        bind_host = normalized.get("bind_host")
        try:
            bind_address = ipaddress.ip_address(bind_host)
            if bind_address.is_unspecified or bind_address.is_multicast or bind_address.is_link_local or not (bind_address.is_private or bind_address.is_loopback):
                normalized["bind_host"] = default_bind_host()
        except (ValueError, TypeError):
            normalized["bind_host"] = default_bind_host()
        port = normalized.get("port", 47825)
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("Configured port must be between 1 and 65535")
        return cls(**normalized)

    def save(self, path: Path | None = None) -> None:
        target = path or config_path()
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        data = asdict(self)
        data["capabilities"] = sorted(self.capabilities)
        fd, tmp_name = tempfile.mkstemp(prefix=".config-", dir=target.parent, text=True)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
            os.chmod(target, 0o600)
        finally:
            try:
                os.unlink(tmp_name)
            except FileNotFoundError:
                pass

    def set_capabilities(self, values: list[str]) -> list[str]:
        unknown = set(values) - KNOWN_CAPABILITIES
        if unknown:
            raise ValueError(f"Unknown capability: {sorted(unknown)[0]}")
        self.capabilities.update(values)
        self.save()
        return sorted(self.capabilities)

    def revoke_capabilities(self, values: list[str]) -> list[str]:
        unknown = set(values) - KNOWN_CAPABILITIES
        if unknown:
            raise ValueError(f"Unknown capability: {sorted(unknown)[0]}")
        self.capabilities.difference_update(values)
        self.save()
        return sorted(self.capabilities)
