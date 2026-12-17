"""Thread-safe priority queue: P0 first, FIFO within a priority."""

from __future__ import annotations

import heapq
import itertools
import threading
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from .cancellation import CancellationToken
from .priority import Priority
from .retry import RetryPolicy


@dataclass
class TaskContext:
    task: "Task"
    preempted: threading.Event

    def should_yield(self) -> bool:
        return self.preempted.is_set()


@dataclass
class Task:
    fn: Callable[[TaskContext], Any]
    priority: Priority = Priority.P2
    required_mb: int = 0
    deadline_ts: float | None = None
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    token: CancellationToken = field(default_factory=CancellationToken)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    attempts: int = 0
    label: str = ""


class TaskQueue:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._heap: list[tuple[int, int, Task]] = []
        self._counter = itertools.count()

    def put(self, task: Task) -> None:
        with self._lock:
            heapq.heappush(self._heap, (int(task.priority), next(self._counter), task))

    def get(self) -> Task | None:
        with self._lock:
            while self._heap:
                _, _, task = heapq.heappop(self._heap)
                if task.token.cancelled:
                    continue
                return task
            return None

    def peek(self) -> Task | None:
        with self._lock:
            return self._heap[0][2] if self._heap else None

    def __len__(self) -> int:
        with self._lock:
            return len(self._heap)

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            ordered = sorted(self._heap)
        return [
            {
                "id": t.id,
                "priority": int(t.priority),
                "label": t.label,
                "required_mb": t.required_mb,
                "attempts": t.attempts,
            }
            for _, _, t in ordered
        ]
