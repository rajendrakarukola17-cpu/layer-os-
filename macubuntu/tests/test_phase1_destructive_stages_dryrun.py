"""Destructive-class stages (34 snap removal, 49 mitigations-off) dry-run proof.

Runs the real stage scripts under DRY_RUN=1 (and, for the opt-out
cases, with the toggle disabled and DRY_RUN unset) with every mutating
command stubbed to log invocations. Asserts: exit 0, zero stub
invocations, sandboxed HOME byte-identical afterwards. Stage 34 is
opt-in (ENABLE_SNAP_REMOVAL=false by default — snapd is Ubuntu's
native package format), so the opted-in dry-run branch is exercised
with the toggle set explicitly; Stage 49 is opt-in
(ENABLE_CPU_MITIGATIONS_OFF=false) so its gate alone must protect.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
STUBS = ["apt-get", "apt", "apt-cache", "dpkg", "flatpak", "sudo", "systemctl",
         "install", "cp", "mv", "chmod", "mkdir", "rm", "touch",
         "add-apt-repository", "update-grub", "snap", "sed"]


def _snapshot_tree(root: Path) -> dict[str, str]:
    snap: dict[str, str] = {}
    if not root.exists():
        return snap
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.is_dir() and not path.is_symlink():
            snap[rel + "/"] = "dir"
        elif path.is_file():
            snap[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
        else:
            snap[rel] = "other"
    return snap


@pytest.fixture()
def stage_env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    fake_bin = tmp_path / "fake-bin"
    fake_bin.mkdir()
    stub_log = tmp_path / "stub.log"
    for name in STUBS:
        stub = fake_bin / name
        stub.write_text(f'#!/bin/sh\necho "{name} $@" >> "$STUB_LOG"\nexit 0\n')
        stub.chmod(0o755)
    env = {
        **os.environ,
        "HOME": str(home),
        "TARGET_HOME": str(home),
        "PATH": f"{fake_bin}:/usr/bin:/bin",
        "STUB_LOG": str(stub_log),
    }
    return home, stub_log, env


def _run(stage: str, env) -> subprocess.CompletedProcess:
    return subprocess.run(
        [shutil.which("bash"), str(REPO_ROOT / "stages" / stage)],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=120,
    )


def _assert_clean(home, stub_log, before):
    assert not stub_log.exists() or not stub_log.read_text(encoding="utf-8").strip()
    assert _snapshot_tree(home) == before


DANGEROUS = ("apt-get", "apt ", "dpkg", "flatpak", "sudo", "systemctl",
             "install", "add-apt-repository", "update-grub", "snap")


def _assert_no_dangerous_stubs(stub_log):
    """Non-dry runs legitimately create /tmp runtime-state files via
    init_runtime_state (mktemp/chmod/touch in the workdir) — only
    package/service mutation commands are forbidden here."""
    if not stub_log.exists():
        return
    for line in stub_log.read_text(encoding="utf-8").splitlines():
        assert not line.startswith(DANGEROUS), f"dangerous stub fired: {line}"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage34_dry_run_opted_in_no_mutation(stage_env):
    home, stub_log, env = stage_env
    env["DRY_RUN"] = "1"
    env["ENABLE_SNAP_REMOVAL"] = "true"  # opted in: dry-run must be the guard
    before = _snapshot_tree(home)
    result = _run("34-snap-removal.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] would remove: snapd" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage34_opt_out_without_dry_run_skips(stage_env):
    home, stub_log, env = stage_env
    env["ENABLE_SNAP_REMOVAL"] = "false"
    env.pop("DRY_RUN", None)
    before = _snapshot_tree(home)
    result = _run("34-snap-removal.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "skipped (ENABLE_SNAP_REMOVAL=false)" in result.stdout
    _assert_no_dangerous_stubs(stub_log)
    assert _snapshot_tree(home) == before


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage49_dry_run_opted_in_no_mutation(stage_env):
    home, stub_log, env = stage_env
    env["DRY_RUN"] = "1"
    env["ENABLE_CPU_MITIGATIONS_OFF"] = "true"
    before = _snapshot_tree(home)
    result = _run("49-cpu-mitigations-off.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "[dry-run] would add mitigations=off" in result.stdout
    assert "[dry-run] would run sudo update-grub" in result.stdout
    _assert_clean(home, stub_log, before)


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage49_default_off_refuses_without_dry_run(stage_env):
    home, stub_log, env = stage_env
    env.pop("DRY_RUN", None)  # toggle defaults false in common.sh
    before = _snapshot_tree(home)
    result = _run("49-cpu-mitigations-off.sh", env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "skipped (ENABLE_CPU_MITIGATIONS_OFF=false)" in result.stdout
    _assert_no_dangerous_stubs(stub_log)
    assert _snapshot_tree(home) == before
