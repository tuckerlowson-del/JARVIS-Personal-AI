"""Small local audit/task database; secrets and file contents are never recorded."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any


class AuditStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS audit_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at REAL NOT NULL,
                category TEXT NOT NULL,
                action TEXT NOT NULL,
                outcome TEXT NOT NULL,
                details_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                task_id TEXT PRIMARY KEY,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                state TEXT NOT NULL,
                input_text TEXT NOT NULL,
                result_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS memory (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at REAL NOT NULL
            );
        """)
        cutoff = time.time() - 90 * 24 * 60 * 60
        self.db.execute("DELETE FROM audit_events WHERE created_at < ?", (cutoff,))
        self.db.execute("DELETE FROM tasks WHERE updated_at < ?", (cutoff,))
        self.db.execute("DELETE FROM audit_events WHERE id NOT IN (SELECT id FROM audit_events ORDER BY id DESC LIMIT 10000)")
        self.db.commit()
        self.path.chmod(0o600)

    def record(self, category: str, action: str, outcome: str, details: dict[str, Any] | None = None) -> None:
        safe = details or {}
        self.db.execute(
            "INSERT INTO audit_events(created_at,category,action,outcome,details_json) VALUES(?,?,?,?,?)",
            (time.time(), category, action, outcome, json.dumps(safe, separators=(",", ":"))),
        )
        self.db.commit()

    def list_tasks(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM tasks ORDER BY created_at DESC LIMIT ?", (min(max(limit, 1), 500),)).fetchall()
        return [{**dict(row), "result": json.loads(row["result_json"])} for row in rows]

    def save_task(self, task: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT INTO tasks(task_id,created_at,updated_at,state,input_text,result_json) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(task_id) DO UPDATE SET updated_at=excluded.updated_at,state=excluded.state,result_json=excluded.result_json",
            (task["task_id"], task["created_at"], task["updated_at"], task["state"], task["input"], json.dumps(task.get("result"), ensure_ascii=False)),
        )
        self.db.commit()

    def memory_list(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.db.execute("SELECT key,value,updated_at FROM memory ORDER BY key").fetchall()]

    def memory_set(self, key: str, value: str) -> None:
        self.db.execute("INSERT INTO memory(key,value,updated_at) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at", (key, value, time.time()))
        self.db.commit()

    def memory_delete(self, key: str) -> bool:
        cursor = self.db.execute("DELETE FROM memory WHERE key=?", (key,))
        self.db.commit()
        return cursor.rowcount > 0

    def close(self) -> None:
        self.db.close()
