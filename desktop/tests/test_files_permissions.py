from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from jarvis_agent.config import AgentConfig
from jarvis_agent.filesystem import FileScopeError, ScopedFiles
from jarvis_agent.permissions import ApprovalManager, PermissionDenied, PermissionPolicy
from jarvis_agent.security import approval_digest


class FileScopeTests(unittest.TestCase):
    def test_file_operations_stay_under_configured_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "allowed"
            root.mkdir()
            files = ScopedFiles([str(root)])
            first = root / "first.txt"
            self.assertTrue(files.create_text(str(first), "JARVIS test")["created"])
            self.assertEqual(files.read_text(str(first)), "JARVIS test")
            copied = root / "copy.txt"
            self.assertTrue(files.copy(str(first), str(copied))["verified"])
            moved = root / "moved.txt"
            self.assertTrue(files.move(str(copied), str(moved))["verified"])
            self.assertTrue(files.delete(str(moved))["deleted"])
            outside = Path(directory) / "outside.txt"
            outside.write_text("private", encoding="utf-8")
            link = root / "outside-link"
            link.symlink_to(outside)
            with self.assertRaises(FileScopeError):
                files.read_text(str(link))
            with self.assertRaises(FileScopeError):
                files.read_text(str(outside))

    def test_sensitive_paths_and_directories_are_blocked(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".ssh").mkdir()
            (root / ".ssh" / "id_key").write_text("secret", encoding="utf-8")
            files = ScopedFiles([str(root)])
            with self.assertRaises(FileScopeError):
                files.read_text(str(root / ".ssh" / "id_key"))
            with self.assertRaises(FileScopeError):
                files.delete(str(root))


class PermissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_class_a_capability_must_be_enabled(self):
        config = AgentConfig(capabilities=set())
        policy = PermissionPolicy(config, ApprovalManager())
        with self.assertRaises(PermissionDenied):
            await policy.authorize("apps.launch", {"app_id": "example.desktop"})
        config.capabilities.add("apps.launch")
        await policy.authorize("apps.launch", {"app_id": "example.desktop"})

    async def test_class_b_requires_exact_expiring_approval(self):
        manager = ApprovalManager()
        policy = PermissionPolicy(AgentConfig(capabilities={"files.delete"}), manager)
        params = {"path": "/tmp/example.txt"}
        request = asyncio.create_task(policy.authorize("files.delete", params))
        await asyncio.sleep(0)
        pending = manager.list_pending()[0]
        self.assertFalse(manager.respond(pending["approval_id"], True, approval_digest("files.delete", {"path": "/tmp/other.txt"})))
        self.assertTrue(manager.respond(pending["approval_id"], True, pending["action_digest"]))
        await request

    async def test_package_install_always_requires_exact_approval(self):
        manager = ApprovalManager()
        policy = PermissionPolicy(AgentConfig(capabilities=set()), manager)
        params = {"package_id": "org.example.App"}
        request = asyncio.create_task(policy.authorize("system.package_install", params))
        await asyncio.sleep(0)
        pending = manager.list_pending()[0]
        self.assertEqual(pending["method"], "system.package_install")
        self.assertTrue(manager.respond(pending["approval_id"], True, pending["action_digest"]))
        await request
