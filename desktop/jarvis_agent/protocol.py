"""Small protocol validation helpers shared by WebSocket handlers and tests."""

from __future__ import annotations

import json
import math
import time
from typing import Any

from . import PROTOCOL_VERSION

MAX_MESSAGE_BYTES = 1_048_576
MAX_ID_LENGTH = 128
MAX_METHOD_LENGTH = 128
MAX_TIMESTAMP_AGE_SECONDS = 300


class ProtocolError(ValueError):
    """An inbound message does not follow protocol v1."""


def validate_envelope(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProtocolError("Message must be a JSON object")
    if isinstance(value.get("protocol_version"), bool) or value.get("protocol_version") != PROTOCOL_VERSION:
        raise ProtocolError("Unsupported protocol version")
    message_type = value.get("type")
    if message_type not in {"request", "auth"}:
        raise ProtocolError("Inbound message type is not allowed")
    allowed = {"protocol_version", "type", "id", "sent_at", "token", "device_id", "device_name"} if message_type == "auth" else {"protocol_version", "type", "id", "sent_at", "method", "params"}
    if set(value) - allowed:
        raise ProtocolError("Message contains unsupported fields")
    if not {"protocol_version", "type", "id", "sent_at"}.issubset(value):
        raise ProtocolError("Message is missing a required field")
    message_id = value.get("id")
    if not isinstance(message_id, str) or not 1 <= len(message_id) <= MAX_ID_LENGTH:
        raise ProtocolError("Invalid message id")
    if message_type == "request":
        method = value.get("method")
        params = value.get("params", {})
        if not isinstance(method, str) or not 1 <= len(method) <= MAX_METHOD_LENGTH:
            raise ProtocolError("Invalid method")
        if not isinstance(params, dict):
            raise ProtocolError("Request params must be an object")
    elif not isinstance(value.get("token"), str) or not 1 <= len(value["token"]) <= 256:
        raise ProtocolError("Invalid authentication token")
    if message_type == "auth" and (not isinstance(value.get("device_id"), str) or not 16 <= len(value["device_id"]) <= 64):
        raise ProtocolError("Invalid device id")
    sent_at = value.get("sent_at")
    try:
        timestamp = float(sent_at)
    except (TypeError, ValueError, OverflowError):
        raise ProtocolError("Message timestamp is invalid or expired") from None
    if isinstance(sent_at, bool) or not isinstance(sent_at, (int, float)) or not math.isfinite(timestamp) or abs(time.time() - timestamp) > MAX_TIMESTAMP_AGE_SECONDS:
        raise ProtocolError("Message timestamp is invalid or expired")
    if "device_name" in value and (not isinstance(value["device_name"], str) or len(value["device_name"]) > 64):
        raise ProtocolError("Invalid device name")
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (ValueError, TypeError, UnicodeError):
        raise ProtocolError("Message contains an invalid JSON value") from None
    if len(encoded) > MAX_MESSAGE_BYTES:
        raise ProtocolError("Message too large")
    return value
