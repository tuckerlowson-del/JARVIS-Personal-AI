from __future__ import annotations

import asyncio
import tempfile
import ipaddress
import unittest
from pathlib import Path

from jarvis_agent.audit import AuditStore
from jarvis_agent.config import AgentConfig, default_bind_host
from jarvis_agent.tasks import Task, TaskManager


class TaskStateTests(unittest.TestCase):
    def test_valid_and_invalid_transitions(self):
        task = Task("id", "open calculator")
        task.transition("planning")
        task.transition("running")
        task.transition("verifying")
        task.transition("completed", {"started": True})
        with self.assertRaises(ValueError):
            task.transition("running")


class ConfigAndAuditTests(unittest.TestCase):
    def test_default_bind_address_never_uses_a_public_ip(self):
        address = ipaddress.ip_address(default_bind_host())
        self.assertTrue(address.is_private or address.is_loopback)

    def test_config_is_written_restrictively_and_token_is_not_plaintext(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "jarvis" / "config.json"
            config = AgentConfig(paired_devices={"phone": {"token_hash": "not-a-token"}})
            config.save(path)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            loaded = AgentConfig.load(path)
            self.assertIn("phone", loaded.paired_devices)
            self.assertNotIn("JARVIS_SECRET_TOKEN", path.read_text(encoding="utf-8"))

    def test_audit_records_only_structured_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            store = AuditStore(Path(directory) / "tasks.sqlite3")
            store.record("application", "launch", "success", {"app_id": "example.desktop"})
            store.save_task({"task_id": "t", "created_at": 1.0, "updated_at": 2.0, "state": "completed", "input": "open browser", "result": {"verified": True}})
            self.assertEqual(store.list_tasks()[0]["state"], "completed")
            self.assertEqual(store.path.stat().st_mode & 0o777, 0o600)
            store.close()


class PersistentTaskHistoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_survives_task_manager_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            store = AuditStore(Path(directory) / "tasks.sqlite3")
            async def run(text, _cancelled):
                return {"message": f"Done: {text}"}
            async def publish(_topic, _payload):
                return None
            first = TaskManager(store, run, publish)
            created = await first.create("check history")
            await first.tasks[created["task_id"]].runner
            second = TaskManager(store, run, publish)
            self.assertEqual(second.list()[0]["task_id"], created["task_id"])
            self.assertEqual(second.get(created["task_id"])["state"], "completed")
            store.close()

    async def test_running_tasks_are_marked_interrupted_after_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            store = AuditStore(Path(directory) / "tasks.sqlite3")
            store.save_task({"task_id": "running-task", "created_at": 1.0, "updated_at": 2.0, "state": "running", "input": "open browser", "result": None})
            async def run(_text, _cancelled):
                return None
            async def publish(_topic, _payload):
                return None
            manager = TaskManager(store, run, publish)
            self.assertEqual(manager.get("running-task")["state"], "interrupted")
            store.close()
