"""Effective memory headroom for admission decisions.

Bridges the gap between host ``MemAvailable`` and container/cgroup limits:
inside a cgroup, the kernel may allow far less than the host reports.

The returned number is a *changing estimate*, not a guarantee. It must not
replace concurrency reservations, writer admission, or the kernel's own
enforcement; callers still need their existing locking and reservation.

Safe behavior:
- no cgroup limit (v2 ``max`` / v1 unlimited sentinel): host value is used;
- malformed or unreadable limit/usage files: zero headroom (fail closed);
- missing cgroup files: that source is ignored;
- usage above the limit: zero, never negative.
"""

from __future__ import annotations

import os
from pathlib import Path

PROC_CGROUP = Path("/proc/self/cgroup")
CGROUP_V2_ROOT = Path("/sys/fs/cgroup")
CGROUP_V1_ROOT = Path("/sys/fs/cgroup")
MEMINFO = Path("/proc/meminfo")
# cgroup v1 reports "unlimited" as a huge page-aligned value.
_V1_UNLIMITED = 1 << 60


def _read_meminfo_available() -> int | None:
    try:
        for line in MEMINFO.read_text(encoding="utf-8").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def _read_value(path: Path) -> tuple[str, int | None]:
    """Return (kind, value): missing | unlimited | value | invalid."""
    try:
        text = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return "missing", None
    except OSError:
        return "invalid", None
    if text == "max":
        return "unlimited", None
    try:
        value = int(text)
    except ValueError:
        return "invalid", None
    return ("value", value) if value >= 0 else ("invalid", None)


def _v2_headroom(proc_cgroup: Path, root: Path) -> int | None:
    try:
        lines = proc_cgroup.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    rel = next((ln[3:] for ln in lines if ln.startswith("0::")), None)
    if rel is None:
        return None
    node = root / rel.lstrip("/") if rel.strip("/") else root
    best: int | None = None
    while True:
        lkind, limit = _read_value(node / "memory.max")
        if lkind == "invalid":
            return 0
        if lkind == "value" and limit is not None:
            ukind, usage = _read_value(node / "memory.current")
            if ukind != "value" or usage is None:
                return 0
            headroom = max(0, limit - usage) // (1024 * 1024)
            best = headroom if best is None else min(best, headroom)
        if node == root or root not in node.parents:
            break
        node = node.parent
    return best


def _v1_headroom(proc_cgroup: Path, root: Path) -> int | None:
    try:
        lines = proc_cgroup.read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    rel = None
    for line in lines:
        parts = line.split(":", 2)
        if len(parts) == 3 and "memory" in parts[1].split(","):
            rel = parts[2]
            break
    if rel is None:
        return None
    base = root / "memory"
    node = base / rel.lstrip("/") if rel.strip("/") else base
    best: int | None = None
    while True:
        lkind, limit = _read_value(node / "memory.limit_in_bytes")
        if lkind == "invalid":
            return 0
        if lkind == "value" and limit is not None and limit < _V1_UNLIMITED:
            ukind, usage = _read_value(node / "memory.usage_in_bytes")
            if ukind != "value" or usage is None:
                return 0
            headroom = max(0, limit - usage) // (1024 * 1024)
            best = headroom if best is None else min(best, headroom)
        if node == base or base not in node.parents:
            break
        node = node.parent
    return best


def cgroup_headroom_mb(
    proc_cgroup: Path = PROC_CGROUP,
    v2_root: Path = CGROUP_V2_ROOT,
    v1_root: Path = CGROUP_V1_ROOT,
) -> int | None:
    """Effective cgroup headroom in MiB, or None when no limit applies."""
    v2 = _v2_headroom(proc_cgroup, v2_root)
    v1 = _v1_headroom(proc_cgroup, v1_root)
    values = [v for v in (v2, v1) if v is not None]
    return min(values) if values else None


def effective_available_mb(
    host_available_mb: int | None = None,
    *,
    proc_cgroup: Path = PROC_CGROUP,
    v2_root: Path = CGROUP_V2_ROOT,
    v1_root: Path = CGROUP_V1_ROOT,
) -> int:
    """Host available MiB bounded by the tightest cgroup limit (estimate).

    Fail closed: unreadable host memory returns 0, and malformed cgroup
    values return 0 rather than falling back to the larger host number.
    """
    if host_available_mb is None:
        host_available_mb = _read_meminfo_available()
    if host_available_mb is None:
        return 0
    host = max(0, int(host_available_mb))
    headroom = cgroup_headroom_mb(proc_cgroup, v2_root, v1_root)
    return host if headroom is None else max(0, min(host, headroom))
