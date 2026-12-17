"""Execute queued tasks cooperatively, yielding to higher priorities."""

from __future__ import annotations

import threading

from .cancellation import TaskCancelled
from .deadline import is_expired
from .priority import Priority
from .task_queue import TaskContext, TaskQueue


class TaskPreempted(Exception):
    """Raised by a cooperative task when it observes a preemption request."""


class TaskWorker:
    """One-at-a-time worker with admission and preemption.

    ``admission`` is any object with ``admit(required_mb, priority=...)``
    returning a decision with ``allowed``, and ``release()``. The worker
    releases exactly one reservation per admitted task.
    """

    def __init__(self, queue: TaskQueue, *, admission=None, bus=None) -> None:
        self.queue = queue
        self.admission = admission
        self.bus = bus
        self._preempt = threading.Event()

    def preempt(self) -> None:
        self._preempt.set()

    def run_once(self) -> str:
        task = self.queue.get()
        if task is None:
            return "idle"
        if is_expired(task.deadline_ts):
            return "expired"
        if self._preempt.is_set() and task.priority > Priority.P1:
            self.queue.put(task)
            self._preempt.clear()
            return "preempted"
        admitted = False
        if self.admission is not None:
            decision = self.admission.admit(task.required_mb, priority=task.priority.name)
            if not decision.allowed:
                self.queue.put(task)
                return "deferred"
            admitted = True
        ctx = TaskContext(task, self._preempt)
        try:
            task.fn(ctx)
            return "ok"
        except TaskPreempted:
            self.queue.put(task)
            return "preempted"
        except TaskCancelled:
            return "cancelled"
        except Exception:  # noqa: BLE001 - task failures are isolated and retried per policy
            task.attempts += 1
            if task.retry.should_retry(task.attempts):
                self.queue.put(task)
                return "retried"
            return "failed"
        finally:
            if admitted:
                self.admission.release()
            self._preempt.clear()
