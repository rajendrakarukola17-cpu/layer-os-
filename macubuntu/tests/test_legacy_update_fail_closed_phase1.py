"""Unsafe legacy standalone updater is disabled without touching fixture data."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
UPDATER = ROOT / "updates/apply-update.sh"
BUILDER = ROOT / "tools/build-update-patch.sh"


def snapshot(path: Path):
    result = {}
    for item in [path, *path.rglob("*")]:
        st = item.lstat()
        result[str(item.relative_to(path))] = (
            st.st_mode, st.st_ino, st.st_mtime_ns,
            os.readlink(item) if item.is_symlink() else item.read_bytes() if item.is_file() else None,
        )
    return result


@pytest.fixture
def workspace(tmp_path):
    home = tmp_path / "home with spaces"
    home.mkdir()
    (home / "celina_pkg/__pycache__").mkdir(parents=True)
    (home / "celina_pkg/router.py").write_text("operator code\n")
    (home / "celina_pkg/__pycache__/marker.pyc").write_bytes(b"existing cache")
    (home / ".celina/storage/checkpoints/current-pre").mkdir(parents=True)
    (home / ".celina/storage/checkpoints/current-pre/router.py").write_text("checkpoint code\n")
    (home / ".local/share/celina").mkdir(parents=True)
    (home / ".local/share/celina/.install-transaction.json").write_text("unresolved marker\n")
    source = tmp_path / "celina_pkg"
    source.mkdir()
    (source / "router.py").write_text("new code\n")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    trace = tmp_path / "called"
    for tool in ("ollama", "cp", "find", "mkdir", "python3", "rm", "sha256sum", "tar"):
        fake = bindir / tool
        fake.write_text('#!/bin/sh\nprintf "%s\\n" "$0" >> "$TRACE"\nexit 0\n')
        fake.chmod(0o755)
    env = {"PATH": str(bindir) + ":/usr/bin:/bin", "HOME": str(home),
           "CELINA_INSTALL_DIR": str(home), "TRACE": str(trace)}
    return tmp_path, home, env, trace


def run(script, env, *args):
    return subprocess.run(["/bin/bash", str(script), *args], env=env, capture_output=True,
                          text=True, timeout=30)


@pytest.mark.parametrize("args", [(), ("--cleanup",), ("--rollback",), ("--upgrade-brain",),
                                   ("--checksum",), ("--dry-run",),
                                   ("--dry-run", "--cleanup"),
                                   ("--dry-run", "--rollback"),
                                   ("--dry-run", "--upgrade-brain"),
                                   ("--help", "--rollback"),
                                   ("--version=../../outside",), ("--unknown",)])
def test_updater_rejects_every_operation_without_writes_or_external_commands(workspace, args):
    tmp, home, env, trace = workspace
    before = snapshot(tmp)
    result = run(UPDATER, env, *args)
    assert result.returncode != 0
    assert "disabled" in (result.stdout + result.stderr).lower()
    assert "successfully" not in result.stdout.lower()
    assert snapshot(tmp) == before
    assert not trace.exists()


def test_extracted_bundle_copy_also_refuses(workspace):
    tmp, home, env, trace = workspace
    bundle = tmp / "extracted bundle"
    (bundle / "payload/features/celina/celina_pkg").mkdir(parents=True)
    (bundle / "payload/features/celina/celina_pkg/router.py").write_text("candidate\n")
    shutil.copy2(UPDATER, bundle / "apply-update.sh")
    before = snapshot(tmp)
    result = run(bundle / "apply-update.sh", env, "--cleanup")
    assert result.returncode != 0 and "disabled" in result.stderr.lower()
    assert snapshot(tmp) == before and not trace.exists()


@pytest.mark.parametrize("existing", [False, True])
def test_builder_refuses_before_creating_or_overwriting_artifacts(workspace, existing):
    tmp, home, env, trace = workspace
    out = tmp / "archives"
    if existing:
        out.mkdir()
        for name in ("update-01.tar.gz", "latest-update.tar.gz", "SHA256SUMS"):
            (out / name).write_text("keep existing artifact\n")
    before = snapshot(tmp)
    result = run(BUILDER, env, "--num", "1", "--out-dir", str(out))
    assert result.returncode != 0 and "disabled" in result.stderr.lower()
    assert snapshot(tmp) == before and not trace.exists()


@pytest.mark.parametrize("script", [UPDATER, BUILDER])
def test_help_is_informational_and_no_write(workspace, script):
    tmp, _, env, trace = workspace
    before = snapshot(tmp)
    result = run(script, env, "--help")
    assert result.returncode == 0
    assert "disabled" in result.stdout.lower()
    assert snapshot(tmp) == before and not trace.exists()
