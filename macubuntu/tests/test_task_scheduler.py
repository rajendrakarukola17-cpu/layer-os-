"""Priority scheduler: ordering, cancellation, deadlines, retries, preemption."""

from __future__ import annotations

import types
from pathlib import Path

from celina_pkg.task_scheduler import (
    Priority,
    RetryPolicy,
    Task,
    TaskPreempted,
    TaskQueue,
    TaskWorker,
)
from celina_pkg.task_scheduler import persistence


def _task(fn, priority=Priority.P2, **kwargs) -> Task:
    return Task(fn=fn, priority=priority, **kwargs)


def test_p0_runs_before_p3_and_fifo_within_priority() -> None:
    queue = TaskQueue()
    order: list[str] = []
    queue.put(_task(lambda ctx: order.append("p3a"), Priority.P3))
    queue.put(_task(lambda ctx: order.append("p0"), Priority.P0))
    queue.put(_task(lambda ctx: order.append("p3b"), Priority.P3))
    worker = TaskWorker(queue)
    for _ in range(3):
        assert worker.run_once() == "ok"
    assert order == ["p0", "p3a", "p3b"]


def test_cancelled_task_is_skipped() -> None:
    queue = TaskQueue()
    ran: list[int] = []
    task = _task(lambda ctx: ran.append(1))
    task.token.cancel()
    queue.put(task)
    assert TaskWorker(queue).run_once() == "idle"
    assert ran == []


def test_expired_deadline_is_skipped() -> None:
    queue = TaskQueue()
    ran: list[int] = []
    queue.put(_task(lambda ctx: ran.append(1), deadline_ts=0.0))
    assert TaskWorker(queue).run_once() == "expired"
    assert ran == []


def test_retry_then_fail() -> None:
    queue = TaskQueue()
    attempts: list[int] = []

    def boom(ctx):
        attempts.append(1)
        raise RuntimeError("nope")

    queue.put(_task(boom, retry=RetryPolicy(max_attempts=2)))
    worker = TaskWorker(queue)
    assert worker.run_once() == "retried"
    assert worker.run_once() == "failed"
    assert len(attempts) == 2


class _Admission:
    def __init__(self, allowed: bool) -> None:
        self.allowed = allowed
        self.released = 0

    def admit(self, required_mb, priority="P2"):
        return types.SimpleNamespace(allowed=self.allowed)

    def release(self) -> None:
        self.released += 1


def test_admission_refusal_requeues_without_running() -> None:
    queue = TaskQueue()
    ran: list[int] = []
    admission = _Admission(False)
    queue.put(_task(lambda ctx: ran.append(1), required_mb=1024))
    assert TaskWorker(queue, admission=admission).run_once() == "deferred"
    assert ran == []
    assert len(queue) == 1
    assert admission.released == 0


def test_admission_released_after_run() -> None:
    queue = TaskQueue()
    admission = _Admission(True)
    queue.put(_task(lambda ctx: None, required_mb=64))
    assert TaskWorker(queue, admission=admission).run_once() == "ok"
    assert admission.released == 1


def test_cooperative_preemption_requeues_task() -> None:
    queue = TaskQueue()
    worker = TaskWorker(queue)

    def long_task(ctx):
        worker.preempt()
        if ctx.should_yield():
            raise TaskPreempted()

    queue.put(_task(long_task, Priority.P3))
    assert worker.run_once() == "preempted"
    assert len(queue) == 1


def test_queue_persistence_descriptors(tmp_path: Path) -> None:
    queue = TaskQueue()
    queue.put(_task(lambda ctx: None, Priority.P1, label="interactive"))
    path = tmp_path / "queue.json"
    persistence.save(path, queue)
    records = persistence.load(path)
    assert records[0]["priority"] == int(Priority.P1)
    assert records[0]["label"] == "interactive"
