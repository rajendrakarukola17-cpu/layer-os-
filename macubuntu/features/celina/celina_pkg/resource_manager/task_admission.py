"""Single admission authority: headroom, cgroup limits and pressure together.

A successful admission is a short-lived reservation, not a guarantee: the
kernel may still enforce a tighter limit, so callers keep their own
concurrency control and release the reservation on every path.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from ..resource_headroom import effective_available_mb
from . import pressure_monitor

PRIORITIES = ("P0", "P1", "P2", "P3", "P4")
_lock = threading.Lock()
_reservations = 0


@dataclass(frozen=True)
class Admission:
    allowed: bool
    reason: str
    reserved_mb: int = 0


def in_flight() -> int:
    with _lock:
        return _reservations


def admit(required_mb: int, *, priority: str = "P2") -> Admission:
    """Reserve ``required_mb`` once against live headroom and pressure."""
    global _reservations
    if priority not in PRIORITIES:
        return Admission(False, f"unknown priority {priority!r}")
    required = max(0, int(required_mb))
    level = pressure_monitor.current()
    if level == "critical":
        return Admission(False, "memory pressure critical; optional work paused")
    if level == "high" and priority not in ("P0", "P1"):
        return Admission(False, f"memory pressure high; {priority} deferred")
    available = effective_available_mb()
    with _lock:
        needed = required * (_reservations + 1)
        if available < needed:
            return Admission(
                False,
                f"insufficient headroom: {available} MB available, {needed} MB needed "
                f"for {_reservations + 1} admitted task(s)",
            )
        _reservations += 1
    return Admission(True, f"admitted {priority} under pressure={level}", required)


def release() -> None:
    global _reservations
    with _lock:
        _reservations = max(0, _reservations - 1)
