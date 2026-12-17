"""Persist queue descriptors (callables are not serializable by design)."""

from __future__ import annotations

import json
from pathlib import Path

from .task_queue import TaskQueue


def save(path: Path, queue: TaskQueue) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(queue.snapshot(), indent=2), encoding="utf-8")


def load(path: Path) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
