"""Experimental release-pointer primitive tests, entirely in disposable directories.

These tests do not run an installer, change a real service, or prove upgrades
and database downgrades are safe. The primitive is deliberately not wired into
production installation until migration and writer coordination are designed.
"""

from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path

import pytest

from celina_pkg import release_switch


@pytest.fixture
def release_root(tmp_path: Path) -> Path:
    root = tmp_path / "celina"
    (root / "releases").mkdir(parents=True)
    return root


def make_release(root: Path, name: str) -> Path:
    release = root / "releases" / name
    package = release / "app/celina_pkg"
    package.mkdir(parents=True)
    (package / "__main__.py").write_text(f"release={name!r}\n")
    python = release / "venv/bin/python"
    python.parent.mkdir(parents=True)
    (release / "venv/pyvenv.cfg").write_text("home = fixture\n")
    python.write_text("#!/bin/sh\nexit 0\n")
    python.chmod(0o755)
    (release / "READY.json").write_text(json.dumps({"format": "celina.release.v1", "id": name}))
    return release


def test_one_switch_moves_app_and_venv_together_and_retains_old(release_root):
    first, second = make_release(release_root, "first"), make_release(release_root, "second")
    assert release_switch.resolve_active(release_root) is None
    result = release_switch.activate(release_root, "first")
    assert result.previous is None and result.current.name == "first"
    pinned_old = release_switch.resolve_active(release_root)
    assert pinned_old.app == first / "app"
    assert pinned_old.venv == first / "venv"
    result = release_switch.activate(release_root, "second")
    assert result.previous.name == "first" and result.current.name == "second"
    pinned_new = release_switch.resolve_active(release_root)
    assert pinned_new.app == second / "app" and pinned_new.venv == second / "venv"
    assert pinned_old.app.is_dir() and pinned_old.venv.is_dir()
    assert os.readlink(release_root / "current") == "releases/second"
    assert (first / "app/celina_pkg/__main__.py").exists()


def test_explicit_pointer_rollback_retains_both_releases(release_root):
    make_release(release_root, "first")
    make_release(release_root, "second")
    release_switch.activate(release_root, "first")
    release_switch.activate(release_root, "second")
    result = release_switch.activate(release_root, "first")
    assert result.previous.name == "second"
    assert release_switch.resolve_active(release_root).name == "first"
    assert (release_root / "releases/second").is_dir()


@pytest.mark.parametrize("missing", ["app", "python", "marker", "marker-id"])
def test_unprepared_release_does_not_replace_current(release_root, missing):
    import shutil

    make_release(release_root, "first")
    candidate = make_release(release_root, "candidate")
    release_switch.activate(release_root, "first")
    if missing == "app":
        shutil.rmtree(candidate / "app")
    elif missing == "python":
        (candidate / "venv/bin/python").unlink()
    elif missing == "marker":
        (candidate / "READY.json").unlink()
    else:
        (candidate / "READY.json").write_text('{"format":"celina.release.v1","id":"other"}')
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_switch.activate(release_root, "candidate")
    assert release_switch.resolve_active(release_root).name == "first"
    assert candidate.is_dir()


@pytest.mark.parametrize("name", ["", ".", "..", "../escape", "a/b", "/tmp/out", "has space"])
def test_invalid_release_id_is_refused_before_switch(release_root, name):
    make_release(release_root, "first")
    release_switch.activate(release_root, "first")
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_switch.activate(release_root, name)
    assert release_switch.resolve_active(release_root).name == "first"


def test_refuses_existing_non_symlink_current_without_touching_it(release_root):
    make_release(release_root, "first")
    current = release_root / "current"
    current.write_text("operator data")
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_switch.activate(release_root, "first")
    assert current.read_text() == "operator data"


def test_rejects_external_current_and_symlinked_release(release_root, tmp_path):
    make_release(release_root, "first")
    (release_root / "current").symlink_to(tmp_path)
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_switch.activate(release_root, "first")
    (release_root / "current").unlink()
    (release_root / "releases/alias").symlink_to(release_root / "releases/first")
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_switch.activate(release_root, "alias")
    assert not (release_root / "current").exists()


def test_install_lock_prevents_switch(release_root):
    make_release(release_root, "first")
    lock = release_root / ".install.lock"
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            release_switch.activate(release_root, "first")
    assert not (release_root / "current").exists()
    assert lock.is_file()


def test_failed_replace_preserves_old_current_and_cleans_temporary_link(release_root, monkeypatch):
    make_release(release_root, "first")
    make_release(release_root, "second")
    release_switch.activate(release_root, "first")

    def fail(_root_fd, _temporary):
        raise OSError("fixture rename failure")

    monkeypatch.setattr(release_switch, "_replace_current", fail)
    with pytest.raises(OSError, match="fixture rename failure"):
        release_switch.activate(release_root, "second")
    assert release_switch.resolve_active(release_root).name == "first"
    assert not list(release_root.glob(".current.*.tmp"))


def test_directory_sync_failure_after_switch_reports_uncertain_state(release_root, monkeypatch):
    make_release(release_root, "first")
    make_release(release_root, "second")
    release_switch.activate(release_root, "first")
    sync = release_switch._sync_directory
    count = 0

    def fail_second(fd):
        nonlocal count
        count += 1
        if count == 2:
            raise OSError("fixture sync failure")
        sync(fd)

    monkeypatch.setattr(release_switch, "_sync_directory", fail_second)
    with pytest.raises(release_switch.SwitchDurabilityUncertain, match="current"):
        release_switch.activate(release_root, "second")
    assert release_switch.resolve_active(release_root).name == "second"
    assert (release_root / "releases/first").is_dir()
    assert (release_root / "releases/second").is_dir()


def test_pre_switch_directory_sync_failure_preserves_current(release_root, monkeypatch):
    make_release(release_root, "first")
    make_release(release_root, "second")
    release_switch.activate(release_root, "first")

    def fail(_fd):
        raise OSError("fixture first sync failed")

    monkeypatch.setattr(release_switch, "_sync_directory", fail)
    with pytest.raises(OSError, match="first sync failed"):
        release_switch.activate(release_root, "second")
    assert release_switch.resolve_active(release_root).name == "first"
    assert not list(release_root.glob(".current.*.tmp"))


def test_symlink_install_lock_refused_without_touching_target(release_root, tmp_path):
    make_release(release_root, "first")
    target = tmp_path / "unrelated"
    target.write_text("unchanged")
    (release_root / ".install.lock").symlink_to(target)
    with pytest.raises(OSError):
        release_switch.activate(release_root, "first")
    assert target.read_text() == "unchanged"
    assert not (release_root / "current").exists()


def test_readers_pin_one_generation_during_repeated_switches(release_root):
    from concurrent.futures import ThreadPoolExecutor

    make_release(release_root, "first")
    make_release(release_root, "second")
    release_switch.activate(release_root, "first")

    def switch():
        for n in range(80):
            release_switch.activate(release_root, "second" if n % 2 == 0 else "first")

    def read():
        for _ in range(400):
            item = release_switch.resolve_active(release_root)
            assert item is not None
            assert item.app.parent == item.venv.parent == item.path
            assert item.name == item.path.name
            assert item.name in (item.app / "celina_pkg/__main__.py").read_text()

    with ThreadPoolExecutor(max_workers=4) as executor:
        jobs = [executor.submit(switch)] + [executor.submit(read) for _ in range(3)]
        for job in jobs:
            job.result(timeout=20)


@pytest.mark.parametrize("point", ["before-rename", "after-rename"])
def test_process_killed_around_switch_leaves_one_visible_generation(release_root, tmp_path, point):
    import subprocess
    import sys
    import time

    make_release(release_root, "first")
    make_release(release_root, "second")
    release_switch.activate(release_root, "first")
    ready = tmp_path / "child-ready"
    script = """
import os,time
from pathlib import Path
from celina_pkg import release_switch as r
root=Path(os.environ['RELEASE_ROOT'])
ready=Path(os.environ['READY_PATH'])
point=os.environ['STOP_POINT']
if point == 'before-rename':
    def pause(*args):
        ready.write_text('ready')
        while True: time.sleep(.05)
    r._replace_current = pause
else:
    original = r._sync_directory
    count = 0
    def pause(fd):
        global count
        count += 1
        if count == 2:
            ready.write_text('ready')
            while True: time.sleep(.05)
        original(fd)
    r._sync_directory = pause
r.activate(root, 'second')
"""
    env = dict(os.environ, RELEASE_ROOT=str(release_root), READY_PATH=str(ready), STOP_POINT=point)
    proc = subprocess.Popen(
        [sys.executable, "-c", script],
        env=env,
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 10
        while not ready.exists() and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.exists(), "child did not reach injected switch point"
        proc.kill()
        proc.wait(timeout=5)
        current = release_switch.resolve_active(release_root)
        assert current is not None
        assert current.name == ("first" if point == "before-rename" else "second")
        assert (release_root / "releases/first").is_dir()
        assert (release_root / "releases/second").is_dir()
        with (release_root / ".install.lock").open("a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if point == "before-rename":
            # SIGKILL cannot run cleanup; unknown temp links are not deleted.
            assert list(release_root.glob(".current.*.tmp"))
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=5)


@pytest.mark.parametrize("legacy_name", ["app", "venv"])
def test_existing_legacy_layout_cannot_be_implicitly_adopted(release_root, legacy_name):
    make_release(release_root, "first")
    legacy = release_root / legacy_name
    legacy.mkdir()
    (legacy / "operator-data").write_text("preserve")
    with pytest.raises(release_switch.ReleaseLayoutError, match="legacy"):
        release_switch.activate(release_root, "first")
    assert (legacy / "operator-data").read_text() == "preserve"
    assert not (release_root / "current").exists()
