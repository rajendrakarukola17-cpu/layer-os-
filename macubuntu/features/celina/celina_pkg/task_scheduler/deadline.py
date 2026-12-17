"""Deadline helpers."""

from __future__ import annotations

import time


def is_expired(deadline: float | None, now: float | None = None) -> bool:
    if deadline is None:
        return False
    return (time.monotonic() if now is None else float(now)) >= float(deadline)
