from __future__ import annotations

import os
import tempfile
import time
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis_agent.config import AgentConfig
from jarvis_agent.protocol import ProtocolError, validate_envelope
from jarvis_agent.security import consume_pairing_code, issue_pairing_code, token_digest, validate_public_url


class ProtocolTests(unittest.TestCase):
    def test_valid_request(self):
        value = {"protocol_version": 1, "type": "request", "id": "abc", "sent_at": time.time(), "method": "system.status", "params": {}}
        self.assertEqual(validate_envelope(value), value)

    def test_rejects_unknown_protocol_version(self):
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 2, "type": "request", "id": "abc", "sent_at": time.time(), "method": "system.status", "params": {}})

    def test_rejects_non_object_params_and_unknown_inbound_type(self):
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 1, "type": "request", "id": "abc", "sent_at": time.time(), "method": "system.status", "params": []})
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 1, "type": "response", "id": "abc", "sent_at": time.time()})

    def test_rejects_unknown_fields_and_malformed_auth(self):
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 1, "type": "request", "id": "abc", "sent_at": time.time(), "method": "system.status", "params": {}, "shell": "id"})
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 1, "type": "auth", "id": "auth", "sent_at": time.time()})

    def test_rejects_stale_timestamps(self):
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 1, "type": "request", "id": "old", "sent_at": time.time() - 301, "method": "system.status"})
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 1, "type": "request", "id": "nan", "sent_at": float("nan"), "method": "system.status"})
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": 1, "type": "request", "id": "huge", "sent_at": 10**1000, "method": "system.status"})
        with self.assertRaises(ProtocolError):
            validate_envelope({"protocol_version": True, "type": "request", "id": "bool", "sent_at": time.time(), "method": "system.status"})


class PairingTests(unittest.TestCase):
    def test_code_is_single_use_and_expires(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            config = AgentConfig()
            with patch.dict(os.environ, {"JARVIS_CONFIG": str(path)}):
                code = issue_pairing_code(config, now=1000)
                self.assertNotEqual(config.pairing_hash, code)
                self.assertEqual(config.pairing_hash, token_digest(code))
                self.assertFalse(consume_pairing_code(config, "wrong", now=1001))
                self.assertTrue(consume_pairing_code(config, code, now=1001))
                self.assertFalse(consume_pairing_code(config, code, now=1002))
                issue_pairing_code(config, now=2000)
                self.assertFalse(consume_pairing_code(config, "anything", now=2301))

    def test_public_url_rejects_local_and_credential_urls(self):
        with self.assertRaises(ValueError):
            validate_public_url("http://127.0.0.1/private")
        with self.assertRaises(ValueError):
            validate_public_url("https://name:password@example.com/")
        self.assertEqual(validate_public_url("https://example.com/hello").host, "example.com")
