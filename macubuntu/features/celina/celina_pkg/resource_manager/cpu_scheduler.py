"""CPU load advice; never changes nice values itself."""

from __future__ import annotations

import os


def read_loadavg() -> tuple[float, float, float] | None:
    try:
        return os.getloadavg()
    except OSError:
        return None


def recommendation(load1: float | None = None, cpu_count: int | None = None) -> str:
    """Return 'idle' | 'busy' | 'throttle' | 'unknown' for background work."""
    if cpu_count is None:
        cores = int(os.cpu_count() or 0)
    else:
        cores = int(cpu_count)
    load = load1
    if load is None:
        avg = read_loadavg()
        load = avg[0] if avg else None
    if load is None or cores <= 0:
        return "unknown"
    ratio = float(load) / cores
    if ratio >= 0.9:
        return "throttle"
    if ratio >= 0.6:
        return "busy"
    return "idle"
