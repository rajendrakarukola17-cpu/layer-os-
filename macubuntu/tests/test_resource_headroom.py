"""Tests for cgroup-aware effective memory headroom.

Covers constrained and unlimited limits, nested ancestor limits, cgroup v1,
malformed/missing/inaccessible readings, concurrent usage growth, and the
distinction between an estimate and a reservation.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from celina_pkg import resource_headroom as rh

HOST_MB = 8192
MIB = 1024 * 1024


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _proc(tmp_path: Path, line: str) -> Path:
    p = tmp_path / "proc-self-cgroup"
    p.write_text(line + "\n")
    return p


def _v2(tmp_path: Path, rel: str, max_text: str, current_text: str) -> Path:
    root = tmp_path / "cgroup2"
    base = root / rel.strip("/")
    _write(base / "memory.max", max_text)
    _write(base / "memory.current", current_text)
    return root


def test_unlimited_v2_uses_host_value(tmp_path: Path) -> None:
    root = _v2(tmp_path, "svc/app", "max", "1234")
    proc = _proc(tmp_path, "0::/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none") == HOST_MB


def test_constrained_v2_bounds_host_value(tmp_path: Path) -> None:
    root = _v2(tmp_path, "svc/app", str(512 * MIB), str(300 * MIB))
    proc = _proc(tmp_path, "0::/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none") == 212


def test_nested_ancestor_limit_wins(tmp_path: Path) -> None:
    root = tmp_path / "cgroup2"
    child = root / "svc/app"
    parent = root / "svc"
    _write(child / "memory.max", str(1024 * MIB))
    _write(child / "memory.current", str(100 * MIB))
    _write(parent / "memory.max", str(512 * MIB))
    _write(parent / "memory.current", str(400 * MIB))
    _write(root / "memory.max", "max")
    _write(root / "memory.current", "0")
    proc = _proc(tmp_path, "0::/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none") == 112


def test_usage_above_limit_is_zero_not_negative(tmp_path: Path) -> None:
    root = _v2(tmp_path, "svc/app", str(100 * MIB), str(200 * MIB))
    proc = _proc(tmp_path, "0::/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none") == 0


def test_missing_cgroup_files_use_host_value(tmp_path: Path) -> None:
    proc = _proc(tmp_path, "0::/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=tmp_path / "empty", v1_root=tmp_path / "none") == HOST_MB


@pytest.mark.parametrize("bad", ["garbage", "-5"])
def test_malformed_limit_fails_closed(tmp_path: Path, bad: str) -> None:
    root = _v2(tmp_path, "svc/app", bad, str(10 * MIB))
    proc = _proc(tmp_path, "0::/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none") == 0


def test_malformed_usage_fails_closed(tmp_path: Path) -> None:
    root = _v2(tmp_path, "svc/app", str(512 * MIB), "not-a-number")
    proc = _proc(tmp_path, "0::/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none") == 0


def test_unreadable_host_memory_fails_closed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(rh, "MEMINFO", tmp_path / "missing-meminfo")
    assert rh.effective_available_mb(None, proc_cgroup=tmp_path / "none", v2_root=tmp_path / "none", v1_root=tmp_path / "none") == 0


def test_v1_limit_is_supported(tmp_path: Path) -> None:
    root = tmp_path / "cgroup1"
    base = root / "memory"
    _write(base / "memory.limit_in_bytes", str(512 * MIB))
    _write(base / "memory.usage_in_bytes", str(100 * MIB))
    proc = _proc(tmp_path, "5:memory:/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=tmp_path / "none", v1_root=root) == 412


def test_v1_unlimited_sentinel_uses_host_value(tmp_path: Path) -> None:
    root = tmp_path / "cgroup1"
    base = root / "memory"
    _write(base / "memory.limit_in_bytes", str(1 << 62))
    _write(base / "memory.usage_in_bytes", str(100 * MIB))
    proc = _proc(tmp_path, "5:memory:/svc/app")
    assert rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=tmp_path / "none", v1_root=root) == HOST_MB


def test_headroom_shrinks_with_concurrent_usage(tmp_path: Path) -> None:
    """The value is a changing estimate: concurrent work lowers it."""
    root = _v2(tmp_path, "svc/app", str(512 * MIB), str(100 * MIB))
    proc = _proc(tmp_path, "0::/svc/app")
    first = rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none")
    _write(root / "svc/app/memory.current", str(400 * MIB))
    second = rh.effective_available_mb(HOST_MB, proc_cgroup=proc, v2_root=root, v1_root=tmp_path / "none")
    assert first == 412
    assert second == 112
    assert first > second


def test_estimate_is_not_a_reservation() -> None:
    """The API returns a number only; no lock/reservation is implied."""
    import inspect

    sig = inspect.signature(rh.effective_available_mb)
    assert "reserve" not in sig.parameters
    assert "lock" not in sig.parameters
