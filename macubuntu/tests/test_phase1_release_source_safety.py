"""Experimental release preparation: disposable source and path-race fixtures."""
from __future__ import annotations

import os
from pathlib import Path
import shutil

import pytest

from celina_pkg import release_prepare, release_switch
from test_phase1_release_prepare import prepare_fixture  # noqa: F401


def assert_incomplete(root, log):
    candidate = root / "releases/candidate"
    if candidate.exists():
        assert (candidate / ".PREPARING").exists()
        assert not (candidate / "READY.json").exists()
        with pytest.raises(release_switch.ReleaseLayoutError):
            release_switch.activate(root, "candidate")
    assert not (root / "current").exists()
    assert not log.exists()


def test_fifo_source_is_refused_before_generation_or_subprocess(prepare_fixture):
    root, source, python, log = prepare_fixture
    fifo = source / "celina_pkg/pipe"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="regular|special"):
        release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert not (root / "releases/candidate").exists()
    assert_incomplete(root, log)
    assert fifo.exists()


@pytest.mark.parametrize("kind", ["module", "directory", "lockfile", "registry"])
def test_source_replaced_by_symlink_at_copy_is_not_followed(prepare_fixture, tmp_path, monkeypatch, kind):
    root, source, python, log = prepare_fixture
    outside = tmp_path / "unrelated private content"
    outside.write_text("do not copy this private fixture\n")
    outside_dir = tmp_path / "outside directory"
    outside_dir.mkdir()
    (outside_dir / "data.py").write_text("do not copy this private fixture\n")
    if kind == "module":
        target = source / "celina_pkg/router.py"
        replacement = outside
    elif kind == "directory":
        target = source / "celina_pkg/subdir"
        target.mkdir()
        (target / "data.py").write_text("intended source\n")
        replacement = outside_dir
    elif kind == "lockfile":
        target = source / "requirements.lock"
        replacement = outside
    else:
        target = source / "models/models.yaml"
        replacement = outside
    saved = target.with_name(target.name + ".operator-preserved")
    swapped = False
    def replace():
        nonlocal swapped
        if not swapped:
            target.rename(saved)
            target.symlink_to(replacement, target_is_directory=(kind == "directory"))
            swapped = True
    original_copytree = shutil.copytree
    original_copyfile = shutil.copyfile
    original_open = os.open
    def copytree(src, dst, *args, **kwargs):
        if kind in ("module", "directory") and Path(src) == source / "celina_pkg":
            replace()
        return original_copytree(src, dst, *args, **kwargs)
    def copyfile(src, dst, *args, **kwargs):
        if Path(src) == target:
            replace()
        return original_copyfile(src, dst, *args, **kwargs)
    def open_guard(path, flags, *args, **kwargs):
        if kwargs.get("dir_fd") is not None and os.fsdecode(path) == target.name:
            replace()
        return original_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(shutil, "copytree", copytree)
    monkeypatch.setattr(shutil, "copyfile", copyfile)
    monkeypatch.setattr(os, "open", open_guard)
    with pytest.raises((OSError, ValueError)):
        release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert swapped and saved.exists() and target.is_symlink()
    assert outside.read_text() == "do not copy this private fixture\n"
    assert_incomplete(root, log)
    candidate = root / "releases/candidate"
    if candidate.exists():
        for file in candidate.rglob("*"):
            if file.is_file() and not file.is_symlink():
                assert b"do not copy this private fixture" not in file.read_bytes()


def test_file_modified_during_copy_prevents_ready(prepare_fixture, monkeypatch):
    root, source, python, log = prepare_fixture
    target = source / "celina_pkg/router.py"
    original_read = os.read
    changed = False
    def read_guard(fd, count):
        nonlocal changed
        result = original_read(fd, count)
        try:
            opened = os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            opened = ""
        if not changed and opened == str(target):
            with target.open("a") as stream:
                stream.write("changed during copy\n")
            changed = True
        return result
    monkeypatch.setattr(os, "read", read_guard)
    with pytest.raises((OSError, ValueError)):
        release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert changed
    assert_incomplete(root, log)


def test_root_tree_renamed_during_copy_never_becomes_ready(prepare_fixture, tmp_path, monkeypatch):
    root, source, python, log = prepare_fixture
    target = source / "celina_pkg"
    replacement = tmp_path / "other tree"
    replacement.mkdir()
    (replacement / "other").write_text("other")
    original_listdir = os.listdir
    swapped = False
    def guarded_listdir(fd):
        nonlocal swapped
        names = original_listdir(fd)
        if isinstance(fd, int) and not swapped:
            try:
                path = os.readlink(f"/proc/self/fd/{fd}")
            except OSError:
                path = ""
            if path == str(target):
                target.rename(source / "preserved-package-tree")
                target.symlink_to(replacement, target_is_directory=True)
                swapped = True
        return names
    monkeypatch.setattr(os, "listdir", guarded_listdir)
    with pytest.raises((OSError, ValueError)):
        release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert swapped and target.is_symlink()
    assert (source / "preserved-package-tree/router.py").exists()
    assert_incomplete(root, log)


def test_new_source_entry_during_copy_prevents_ready(prepare_fixture, monkeypatch):
    root, source, python, log = prepare_fixture
    target = source / "celina_pkg"
    original_listdir = os.listdir
    changed = False
    def guarded_listdir(fd):
        nonlocal changed
        names = original_listdir(fd)
        if isinstance(fd, int) and not changed:
            try:
                path = os.readlink(f"/proc/self/fd/{fd}")
            except OSError:
                path = ""
            if path == str(target):
                (target / "concurrent.py").write_text("created during copy\n")
                changed = True
        return names
    monkeypatch.setattr(os, "listdir", guarded_listdir)
    with pytest.raises(ValueError, match="changed"):
        release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert changed and (target / "concurrent.py").exists()
    assert_incomplete(root, log)


def test_short_writes_are_completed_without_losing_data(prepare_fixture, monkeypatch):
    root, source, python, _ = prepare_fixture
    target = source / "celina_pkg/router.py"
    target.write_bytes(b"data" * 10000)
    original_write = os.write
    observed = False
    def partial_write(fd, data):
        nonlocal observed
        try:
            path = os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            path = ""
        if path.endswith("/app/celina_pkg/router.py") and len(data) > 1:
            observed = True
            return original_write(fd, data[: max(1, len(data) // 2)])
        return original_write(fd, data)
    monkeypatch.setattr(os, "write", partial_write)
    release = release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert observed and (release.app / "celina_pkg/router.py").read_bytes() == target.read_bytes()
    assert not (root / "current").exists()


def test_failed_write_retains_candidate_and_previous_active_release(prepare_fixture, monkeypatch):
    root, source, python, _ = prepare_fixture
    old = release_prepare.prepare(root, "old", source, python_executable=python)
    release_switch.activate(root, "old")
    original_write = os.write
    failed = False
    def failed_write(fd, data):
        nonlocal failed
        try:
            path = os.readlink(f"/proc/self/fd/{fd}")
        except OSError:
            path = ""
        if path.endswith("/releases/candidate/app/celina_pkg/router.py"):
            failed = True
            return 0
        return original_write(fd, data)
    monkeypatch.setattr(os, "write", failed_write)
    with pytest.raises(OSError, match="Short write"):
        release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert failed and release_switch.resolve_active(root) == old
    assert (root / "releases/candidate/.PREPARING").exists()
    assert not (root / "releases/candidate/READY.json").exists()
    with pytest.raises(release_switch.ReleaseLayoutError):
        release_switch.activate(root, "candidate")
    assert (old.app / "celina_pkg/router.py").exists()


def test_fifo_replacement_at_open_does_not_block_or_become_ready(prepare_fixture, monkeypatch):
    root, source, python, log = prepare_fixture
    target = source / "celina_pkg/router.py"
    original_open = os.open
    swapped = False
    def fifo_swap(path, flags, *args, **kwargs):
        nonlocal swapped
        if kwargs.get("dir_fd") is not None and os.fsdecode(path) == target.name and not swapped:
            target.rename(target.with_name("router-preserved.py"))
            os.mkfifo(target)
            swapped = True
        return original_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(os, "open", fifo_swap)
    with pytest.raises((OSError, ValueError)):
        release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert swapped and (source / "celina_pkg/router-preserved.py").is_file()
    assert_incomplete(root, log)


def test_full_checked_out_source_stages_under_fake_python(prepare_fixture):
    root, _, python, log = prepare_fixture
    source = Path(__file__).resolve().parents[1] / "features/celina"
    release = release_prepare.prepare(root, "candidate", source, python_executable=python)
    assert (release.app / "celina_pkg/router.py").read_bytes() == (source / "celina_pkg/router.py").read_bytes()
    assert (release.app / "models/models.yaml").read_bytes() == (source / "models/models.yaml").read_bytes()
    assert (release.path / "requirements.lock").read_bytes() == (source / "requirements.lock").read_bytes()
    assert not list(release.app.rglob("__pycache__"))
    assert "pip " in log.read_text()
    assert not (root / "current").exists()
