"""Bounded task states and cooperative cancellation."""

from __future__ import annotations

import asyncio
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

from .audit import AuditStore

TASK_STATES = {"created", "planning", "awaiting_approval", "queued", "running", "verifying", "completed", "failed", "cancelled", "interrupted"}
TERMINAL_STATES = {"completed", "failed", "cancelled", "interrupted"}
TRANSITIONS = {
    "created": {"planning", "queued", "cancelled", "failed"},
    "planning": {"awaiting_approval", "queued", "running", "completed", "failed", "cancelled"},
    "awaiting_approval": {"queued", "running", "failed", "cancelled"},
    "queued": {"running", "cancelled", "failed"},
    "running": {"verifying", "awaiting_approval", "completed", "failed", "cancelled", "interrupted"},
    "verifying": {"completed", "awaiting_approval", "failed", "cancelled", "interrupted"},
    "completed": set(), "failed": set(), "cancelled": set(), "interrupted": set(),
}


@dataclass
class Task:
    task_id: str
    input: str
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    state: str = "created"
    result: Any = None
    cancel_event: asyncio.Event = field(default_factory=asyncio.Event)
    runner: asyncio.Task[Any] | None = None

    def transition(self, state: str, result: Any = None) -> None:
        if state not in TRANSITIONS.get(self.state, set()):
            raise ValueError(f"Illegal task state transition: {self.state} -> {state}")
        self.state = state
        self.updated_at = time.time()
        if result is not None:
            self.result = result

    def public(self) -> dict[str, Any]:
        return {"task_id": self.task_id, "input": self.input, "created_at": self.created_at, "updated_at": self.updated_at, "state": self.state, "result": self.result}


class TaskManager:
    def __init__(self, audit: AuditStore, run: Callable[[str, asyncio.Event], Awaitable[Any]], publish: Callable[[str, dict[str, Any]], Awaitable[None]]) -> None:
        self.audit = audit
        self.run_one = run
        self.publish = publish
        self.tasks: dict[str, Task] = {}
        for row in self.audit.list_tasks(500):
            if row["state"] in TERMINAL_STATES:
                continue
            interrupted = {
                "task_id": row["task_id"],
                "input": row["input_text"],
                "created_at": row["created_at"],
                "updated_at": time.time(),
                "state": "interrupted",
                "result": {"message": "The desktop agent restarted before this task finished."},
            }
            self.audit.save_task(interrupted)

    async def create(self, text: str) -> dict[str, Any]:
        text = text.strip()
        if not text or len(text) > 4000:
            raise ValueError("Task text must be 1 to 4000 characters")
        task = Task(task_id=secrets.token_urlsafe(12), input=text)
        self.tasks[task.task_id] = task
        self._save(task)
        task.runner = asyncio.create_task(self._run(task), name=f"jarvis-task-{task.task_id}")
        return task.public()

    async def _run(self, task: Task) -> None:
        try:
            task.transition("planning")
            await self._publish(task)
            if task.cancel_event.is_set():
                task.transition("cancelled", {"message": "Cancelled before execution"})
                await self._publish(task)
                return
            task.transition("running")
            await self._publish(task)
            result = await self.run_one(task.input, task.cancel_event)
            if task.cancel_event.is_set():
                task.transition("cancelled", {"message": "Task cancelled"})
            else:
                task.transition("verifying")
                await self._publish(task)
                task.transition("completed", result)
        except asyncio.CancelledError:
            if task.state not in TERMINAL_STATES:
                task.transition("cancelled", {"message": "Task cancelled"})
        except Exception as exc:
            if task.state not in TERMINAL_STATES:
                task.transition("failed", {"error": exc.__class__.__name__, "message": str(exc)[:500]})
        finally:
            self._save(task)
            await self._publish(task)

    async def _publish(self, task: Task) -> None:
        self._save(task)
        await self.publish("task.update", task.public())

    def _save(self, task: Task) -> None:
        self.audit.save_task(task.public())

    async def cancel(self, task_id: str) -> dict[str, Any]:
        task = self.tasks.get(task_id)
        if task is None:
            raise KeyError("Task not found")
        if task.state in TERMINAL_STATES:
            return task.public()
        task.cancel_event.set()
        if task.runner:
            task.runner.cancel()
            await asyncio.gather(task.runner, return_exceptions=True)
        if task.state not in TERMINAL_STATES:
            task.transition("cancelled", {"message": "Task cancelled"})
            await self._publish(task)
        return task.public()

    def list(self) -> list[dict[str, Any]]:
        # SQLite is the durable history source. Overlay live objects so callers
        # see the newest state while a task is running.
        records: dict[str, dict[str, Any]] = {}
        for row in self.audit.list_tasks(100):
            records[row["task_id"]] = {
                "task_id": row["task_id"],
                "input": row["input_text"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "state": row["state"],
                "result": row["result"],
            }
        for task in self.tasks.values():
            records[task.task_id] = task.public()
        return sorted(records.values(), key=lambda item: item["created_at"], reverse=True)[:100]

    def get(self, task_id: str) -> dict[str, Any]:
        task = self.tasks.get(task_id)
        if task is not None:
            return task.public()
        for record in self.audit.list_tasks(500):
            if record["task_id"] == task_id:
                return {
                    "task_id": record["task_id"],
                    "input": record["input_text"],
                    "created_at": record["created_at"],
                    "updated_at": record["updated_at"],
                    "state": record["state"],
                    "result": record["result"],
                }
        raise KeyError("Task not found")
