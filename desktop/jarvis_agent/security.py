"""Pairing, token hashing, approval binding, and URL safety helpers."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import secrets
import time
import urllib.parse
from dataclasses import dataclass
from typing import Any

from .config import AgentConfig


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def constant_token_match(candidate: str, expected_digest: str) -> bool:
    return hmac.compare_digest(token_digest(candidate), expected_digest)


def issue_pairing_code(config: AgentConfig, now: float | None = None) -> str:
    code = secrets.token_urlsafe(12)
    config.pairing_hash = token_digest(code)
    config.pairing_expires_at = (now or time.time()) + 300
    config.save()
    return code


def consume_pairing_code(config: AgentConfig, code: str, now: float | None = None) -> bool:
    current = now or time.time()
    if not config.pairing_hash or current > config.pairing_expires_at:
        return False
    if not constant_token_match(code, config.pairing_hash):
        return False
    config.pairing_hash = ""
    config.pairing_expires_at = 0
    config.save()
    return True


def issue_device_token() -> str:
    return secrets.token_urlsafe(32)


def approval_digest(method: str, params: dict[str, Any]) -> str:
    import json

    encoded = json.dumps({"method": method, "params": params}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SafeUrl:
    value: str
    host: str


def validate_public_url(raw: str) -> SafeUrl:
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only public http and https URLs are supported")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing credentials are not allowed")
    if parsed.port is not None and parsed.port not in {80, 443}:
        raise ValueError("Only standard public HTTP and HTTPS ports are supported")
    host = parsed.hostname.rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Local and private network addresses are not allowed")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address and (address.is_private or address.is_loopback or address.is_link_local or address.is_reserved):
        raise ValueError("Local and private network addresses are not allowed")
    return SafeUrl(raw, host)
