"""Stage 60 dry-run zero-side-effect verification (bash required).

Runs stages/60-extras.sh under DRY_RUN=1 with every opt-in toggle on,
stubbed mutating commands (apt/flatpak/sudo/systemctl/install/cp/mv)
logging any invocation, and a sandboxed HOME snapshotted before/after.
The stage file itself never mentions DRY_RUN — safety comes from the
core/common.sh helpers (run/apt_install/apt_has/copy_root_file/
systemctl_enable/record_*), which this test proves end to end: no stub
may fire, HOME must be byte-identical afterwards, and the keyd branch
must take its dry-run echoes instead of touching /etc.
"""
import hashlib
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent  # macubuntu/
STAGE = REPO_ROOT / "stages" / "60-extras.sh"
STUBS = ["apt-get", "apt", "apt-cache", "dpkg", "flatpak", "sudo",
         "systemctl", "install", "cp", "mv", "chmod", "mkdir", "rm", "touch"]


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
        "DRY_RUN": "1",
        "ENABLE_TILING": "true",
        "ENABLE_FLAMESHOT": "true",
        "ENABLE_SCREEN_RECORDER": "true",
        "ENABLE_COLOR_PICKER": "true",
        "ENABLE_MACOS_CMD_KEYS": "true",
        "PATH": f"{fake_bin}:/usr/bin:/bin",
        "STUB_LOG": str(stub_log),
    }
    return home, stub_log, env


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage60_dry_run_zero_side_effects(stage_env):
    home, stub_log, env = stage_env
    before = _snapshot_tree(home)
    virtual_workdir = Path("/tmp/macubuntu-dryrun-virtual")
    workdir_before = virtual_workdir.exists()
    result = subprocess.run(
        [shutil.which("bash"), str(STAGE)],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    # No mutating command was ever executed (helpers echo instead).
    assert not stub_log.exists() or not stub_log.read_text(encoding="utf-8").strip()
    # HOME is byte-identical afterwards.
    assert _snapshot_tree(home) == before
    # Dry-run runtime state stayed virtual (nothing created).
    assert virtual_workdir.exists() == workdir_before
    # The keyd branch really ran and took its dry-run echoes.
    assert "[dry-run] sudo install -m 644" in result.stdout
    assert "[dry-run] sudo systemctl enable --now keyd" in result.stdout


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
def test_stage60_dry_run_defaults_also_clean(stage_env):
    home, stub_log, env = stage_env
    for toggle in ("ENABLE_FLAMESHOT", "ENABLE_SCREEN_RECORDER",
                   "ENABLE_COLOR_PICKER", "ENABLE_MACOS_CMD_KEYS"):
        env.pop(toggle, None)  # fall back to common.sh defaults (all off)
    before = _snapshot_tree(home)
    result = subprocess.run(
        [shutil.which("bash"), str(STAGE)],
        cwd=str(REPO_ROOT), env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not stub_log.exists() or not stub_log.read_text(encoding="utf-8").strip()
    assert _snapshot_tree(home) == before
