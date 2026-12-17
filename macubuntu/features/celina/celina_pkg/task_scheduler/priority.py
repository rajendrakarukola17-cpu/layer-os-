"""Five priority tiers for all scheduled work."""

from __future__ import annotations

from enum import IntEnum


class Priority(IntEnum):
    P0 = 0  # critical: security and system alerts
    P1 = 1  # interactive: the user's current request
    P2 = 2  # normal: file search and research
    P3 = 3  # background: memory indexing
    P4 = 4  # maintenance: model cleanup and diagnostics


LABELS = {
    Priority.P0: "critical",
    Priority.P1: "interactive",
    Priority.P2: "normal",
    Priority.P3: "background",
    Priority.P4: "maintenance",
}


def parse(value: str | int | Priority) -> Priority:
    if isinstance(value, Priority):
        return value
    if isinstance(value, int):
        return Priority(value)
    text = str(value).strip().upper()
    if text in Priority.__members__:
        return Priority[text]
    return Priority.P2
