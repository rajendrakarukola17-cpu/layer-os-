"""One cheap snapshot of the machine's memory/CPU state."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from ..resource_headroom import cgroup_headroom_mb, effective_available_mb
from . import cpu_scheduler, pressure_monitor, ram_manager, vram_manager


@dataclass(frozen=True)
class ResourceSnapshot:
    ram_total_mb: int | None
    ram_available_mb: int | None
    cgroup_headroom_mb: int | None
    effective_available_mb: int
    pressure: str
    loadavg: tuple[float, float, float] | None
    cpu_count: int
    vram_total_mb: int | None
    vram_used_mb: int | None


def _mem() -> tuple[int | None, int | None]:
    total = available = None
    try:
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            if line.startswith("MemTotal:"):
                total = int(line.split()[1]) // 1024
            elif line.startswith("MemAvailable:"):
                available = int(line.split()[1]) // 1024
    except (OSError, ValueError):
        return None, None
    return total, available


def snapshot() -> ResourceSnapshot:
    total, available = _mem()
    vram_total, vram_used = vram_manager.read_vram()
    return ResourceSnapshot(
        ram_total_mb=total,
        ram_available_mb=available,
        cgroup_headroom_mb=cgroup_headroom_mb(),
        effective_available_mb=effective_available_mb(),
        pressure=pressure_monitor.current(),
        loadavg=cpu_scheduler.read_loadavg(),
        cpu_count=os.cpu_count() or 0,
        vram_total_mb=vram_total,
        vram_used_mb=vram_used,
    )
