"""Track which models are resident and evict only idle ones."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class ResidentModel:
    name: str
    size_mb: int
    idle: bool = True
    uses: int = field(default=0)


class ModelResidency:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._models: dict[str, ResidentModel] = {}

    def register(self, name: str, size_mb: int) -> None:
        with self._lock:
            self._models[name] = ResidentModel(name=name, size_mb=int(size_mb))

    def mark_busy(self, name: str) -> None:
        with self._lock:
            if name in self._models:
                self._models[name].idle = False
                self._models[name].uses += 1

    def mark_idle(self, name: str) -> None:
        with self._lock:
            if name in self._models:
                self._models[name].idle = True

    def unregister(self, name: str) -> None:
        with self._lock:
            self._models.pop(name, None)

    def total_mb(self) -> int:
        with self._lock:
            return sum(m.size_mb for m in self._models.values())

    def evictable(self) -> list[str]:
        with self._lock:
            return sorted(n for n, m in self._models.items() if m.idle)

    def evict_idle(self, limit: int = 1) -> list[str]:
        """Remove up to ``limit`` idle models; busy ones are never evicted."""
        removed: list[str] = []
        with self._lock:
            for name in sorted(n for n, m in self._models.items() if m.idle)[: max(0, int(limit))]:
                del self._models[name]
                removed.append(name)
        return removed
