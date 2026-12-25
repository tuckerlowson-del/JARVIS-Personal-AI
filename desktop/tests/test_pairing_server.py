from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import WSMsgType
from aiohttp.test_utils import TestClient, TestServer

from jarvis_agent.audit import AuditStore
from jarvis_agent.config import AgentConfig
from jarvis_agent.security import issue_pairing_code
from jarvis_agent.server import JarvisServer


class PairingServerTests(unittest.IsolatedAsyncioTestCase):
    async def test_pairing_code_created_after_service_start_is_read_and_consumed(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "config.json"
            with patch.dict(os.environ, {"JARVIS_CONFIG": str(config_path)}):
                config = AgentConfig.load()
                audit = AuditStore(Path(directory) / "audit.sqlite3")
                server = JarvisServer(config, audit)
                client = TestClient(TestServer(server.application))
                await client.start_server()
                try:
                    code = issue_pairing_code(config)
                    response = await client.post("/v1/pair", json={"code": code, "device_name": "Test phone"})
                    body = await response.json()
                    self.assertEqual(response.status, 200)
                    self.assertEqual(body["host_device_id"], config.device_id)
                    self.assertTrue(body["token"])
                    self.assertIn(body["device_id"], config.paired_devices)
                    replay = await client.post("/v1/pair", json={"code": code, "device_name": "Test phone"})
                    self.assertEqual(replay.status, 401)
                finally:
                    await client.close()
                    audit.close()

    async def test_paired_device_authenticates_and_uses_rpc(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "config.json"
            with patch.dict(os.environ, {"JARVIS_CONFIG": str(config_path)}):
                config = AgentConfig.load()
                audit = AuditStore(Path(directory) / "audit.sqlite3")
                server = JarvisServer(config, audit)
                client = TestClient(TestServer(server.application))
                await client.start_server()
                try:
                    code = issue_pairing_code(config)
                    response = await client.post("/v1/pair", json={"code": code, "device_name": "Test phone"})
                    paired = await response.json()
                    socket = await client.ws_connect("/v1/socket")
                    await socket.send_json({
                        "protocol_version": 1,
                        "type": "auth",
                        "id": "auth",
                        "sent_at": time.time(),
                        "device_id": paired["device_id"],
                        "token": paired["token"],
                        "device_name": "Test phone",
                    })
                    authenticated = await socket.receive_json()
                    self.assertEqual(authenticated["type"], "authenticated")
                    await socket.send_json({
                        "protocol_version": 1,
                        "type": "request",
                        "id": "status-1",
                        "sent_at": time.time(),
                        "method": "system.status",
                        "params": {},
                    })
                    result = await socket.receive_json(timeout=10)
                    self.assertEqual(result["id"], "status-1")
                    self.assertTrue(result["ok"])
                    self.assertIn("cpu_percent", result["result"])
                    await socket.close()
                finally:
                    await client.close()
                    audit.close()

    async def test_revoking_connected_device_closes_its_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            config_path = Path(directory) / "config.json"
            with patch.dict(os.environ, {"JARVIS_CONFIG": str(config_path)}):
                config = AgentConfig.load()
                audit = AuditStore(Path(directory) / "audit.sqlite3")
                server = JarvisServer(config, audit)
                client = TestClient(TestServer(server.application))
                await client.start_server()
                try:
                    code = issue_pairing_code(config)
                    pair_response = await client.post("/v1/pair", json={"code": code, "device_name": "Test phone"})
                    paired = await pair_response.json()
                    socket = await client.ws_connect("/v1/socket")
                    await socket.send_json({
                        "protocol_version": 1, "type": "auth", "id": "auth", "sent_at": time.time(),
                        "device_id": paired["device_id"], "token": paired["token"],
                    })
                    self.assertEqual((await socket.receive_json())["type"], "authenticated")
                    await socket.send_json({
                        "protocol_version": 1, "type": "request", "id": "revoke-1", "sent_at": time.time(),
                        "method": "devices.revoke", "params": {"device_id": paired["device_id"]},
                    })
                    response = await socket.receive_json(timeout=10)
                    self.assertTrue(response["ok"])
                    self.assertEqual(response["result"]["device_id"], paired["device_id"])
                    closed = await socket.receive(timeout=10)
                    self.assertEqual(closed.type, WSMsgType.CLOSE)
                finally:
                    await client.close()
                    audit.close()
