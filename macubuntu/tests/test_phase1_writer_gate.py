"""Cooperative writer-gate prototype tests; no production writer is enrolled."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys

import pytest

from celina_pkg import writer_gate


@pytest.fixture
def root(tmp_path):
    path = tmp_path / "celina"
    path.mkdir()
    return path


def test_multiple_writers_coexist_but_maintenance_refuses(root):
    with writer_gate.writer_lease(root):
        with writer_gate.writer_lease(root):
            with pytest.raises(writer_gate.WriterGateBusy):
                with writer_gate.maintenance_lease(root):
                    pass
    with writer_gate.maintenance_lease(root):
        assert (root / ".writers.lock").is_file()


def test_maintenance_excludes_new_writer_and_second_maintenance(root):
    with writer_gate.maintenance_lease(root):
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.writer_lease(root):
                pass
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
    with writer_gate.writer_lease(root):
        pass
    assert (root / ".writers.lock").is_file()  # do not remove stable inode


def test_exception_releases_gate(root):
    with pytest.raises(RuntimeError, match="injected"):
        with writer_gate.writer_lease(root):
            raise RuntimeError("injected")
    with writer_gate.maintenance_lease(root):
        pass


@pytest.mark.parametrize("existing", ["symlink", "directory", "fifo", "hardlink", "world-writable"])
def test_unsafe_preexisting_lock_refused_without_touching_target(root, tmp_path, existing):
    lock = root / ".writers.lock"
    target = tmp_path / "target"
    target.write_text("keep")
    if existing == "symlink":
        lock.symlink_to(target)
    elif existing == "directory":
        lock.mkdir()
    elif existing == "fifo":
        os.mkfifo(lock)
    elif existing == "hardlink":
        os.link(target, lock)
    else:
        lock.write_text("lock")
        lock.chmod(0o666)
    with pytest.raises((ValueError, OSError)):
        with writer_gate.writer_lease(root):
            pass
    assert target.read_text() == "keep"


def test_nonexistent_relative_and_symlink_roots_are_refused(root, tmp_path):
    alias = tmp_path / "alias"
    alias.symlink_to(root)
    for invalid in (Path("relative"), tmp_path / "missing", alias):
        with pytest.raises(ValueError):
            with writer_gate.writer_lease(invalid):
                pass


def test_shared_writer_gate_blocks_other_process_and_kill_releases(root):
    env = os.environ.copy()
    env["GATE_ROOT"] = str(root)
    ready = root / "ready"
    env["READY_PATH"] = str(ready)
    script = """
import os,time
from pathlib import Path
from celina_pkg import writer_gate
with writer_gate.writer_lease(Path(os.environ['GATE_ROOT'])):
    Path(os.environ['READY_PATH']).write_text('ready')
    while True: time.sleep(.05)
"""
    child = subprocess.Popen([sys.executable, "-c", script], env=env)
    try:
        import time

        deadline = time.monotonic() + 10
        while not ready.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.01)
        assert ready.exists(), f"child did not acquire gate: {child.poll()}"
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
    finally:
        child.kill()
        child.wait(timeout=10)
    with writer_gate.maintenance_lease(root):
        pass


def test_lock_filename_is_stable_even_during_contention(root):
    with writer_gate.writer_lease(root):
        before = (root / ".writers.lock").stat()
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
        after = (root / ".writers.lock").stat()
        assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
    assert (root / ".writers.lock").exists()


def test_flock_errors_are_not_swallowed_and_gate_remains_reusable(root, monkeypatch):
    original = writer_gate.fcntl.flock

    def fail(_fd, _mode):
        raise OSError("fixture flock failure")

    monkeypatch.setattr(writer_gate.fcntl, "flock", fail)
    with pytest.raises(OSError, match="fixture flock failure"):
        with writer_gate.writer_lease(root):
            pass
    monkeypatch.setattr(writer_gate.fcntl, "flock", original)
    with writer_gate.maintenance_lease(root):
        pass


def test_gate_does_not_stop_noncooperating_writes(root):
    data = root / "unguarded-data"
    script = "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('changed')"
    with writer_gate.maintenance_lease(root):
        result = subprocess.run(
            [sys.executable, "-c", script, str(data)], capture_output=True, text=True, timeout=10
        )
        assert result.returncode == 0, result.stderr
        assert data.read_text() == "changed"


def test_lock_replacement_during_acquisition_is_refused(root, monkeypatch):
    flock = writer_gate.fcntl.flock

    def replace(fd, mode):
        flock(fd, mode)
        lock = root / ".writers.lock"
        lock.unlink()
        lock.write_text("new inode")
        lock.chmod(0o600)

    monkeypatch.setattr(writer_gate.fcntl, "flock", replace)
    body_entered = False
    with pytest.raises(ValueError, match="changed"):
        with writer_gate.writer_lease(root):
            body_entered = True
    assert not body_entered
    assert (root / ".writers.lock").read_text() == "new inode"


def test_lease_fd_is_close_on_exec(root, monkeypatch):
    flock = writer_gate.fcntl.flock
    seen = []

    def check(fd, mode):
        seen.append(os.get_inheritable(fd))
        return flock(fd, mode)

    monkeypatch.setattr(writer_gate.fcntl, "flock", check)
    with writer_gate.writer_lease(root):
        assert seen == [False]


def test_exclusive_gate_blocks_new_writer_in_another_process(root):
    script = """
import os, sys
from pathlib import Path
from celina_pkg import writer_gate
try:
    with writer_gate.writer_lease(Path(os.environ['GATE_ROOT'])):
        print('unexpected-entry')
        sys.exit(7)
except writer_gate.WriterGateBusy:
    print('blocked')
"""
    env = dict(os.environ, GATE_ROOT=str(root))
    with writer_gate.maintenance_lease(root):
        result = subprocess.run(
            [sys.executable, "-c", script], env=env, capture_output=True, text=True, timeout=10
        )
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "blocked"
