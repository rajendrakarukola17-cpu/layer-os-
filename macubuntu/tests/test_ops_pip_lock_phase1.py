"""Ops pip installs coordinate with Celina's real installer lock."""
from __future__ import annotations

import fcntl
import os
from pathlib import Path
import subprocess
import time

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
COMMON = ROOT / "ops/lib/common.sh"


@pytest.fixture
def context(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    venv = tmp_path / "fake-venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("fixture\n")
    (venv / "bin/python").write_text(
        '#!/bin/sh\nif [ "$1" = -I ] && [ "$2" = -c ]; then exit 0; fi\n'
        'if [ "$1" = -m ] && [ "$2" = pip ]; then shift 2; exec "$(dirname "$0")/pip" "$@"; fi\n'
        'exit 1\n'
    )
    (venv / "bin/python").chmod(0o755)
    pip = venv / "bin/pip"
    pip.write_text('#!/bin/sh\necho ran >> "$TEST_PIP_TRACE"\nexit "${TEST_PIP_RESULT:-0}"\n')
    pip.chmod(0o755)
    trace = tmp_path / "pip-trace"
    env = dict(os.environ, HOME=str(home), CELINA_VENV=str(venv), TEST_PIP_TRACE=str(trace),
               DRY_RUN="0", NO_COLOR="1")
    return home, venv, trace, env


def run_pip(context, *requirements, env_extra=None):
    _, _, _, env = context
    return subprocess.run(
        ["/bin/bash", "-c", 'source "$1"; shift; pip_install_into_celina_venv "$@"',
         "bash", str(COMMON), *requirements],
        env={**env, **(env_extra or {})}, capture_output=True, text=True, timeout=15,
    )


def test_busy_installer_lock_stops_ops_pip(context):
    home, _, trace, _ = context
    lock = home / ".local/share/celina/.install.lock"
    lock.parent.mkdir(parents=True)
    lock.touch(mode=0o600)
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = run_pip(context, "test-package==1.0")
    assert result.returncode != 0
    assert "lock" in (result.stdout + result.stderr).lower()
    assert not trace.exists()


def test_symlinked_installer_lock_rejected(context, tmp_path):
    home, _, trace, _ = context
    lock = home / ".local/share/celina/.install.lock"
    lock.parent.mkdir(parents=True)
    victim = tmp_path / "victim"
    victim.write_text("keep")
    lock.symlink_to(victim)
    result = run_pip(context, "test-package==1.0")
    assert result.returncode != 0
    assert not trace.exists() and victim.read_text() == "keep"


def test_pip_failure_releases_lock_and_preserves_exit_status(context):
    home, _, trace, _ = context
    result = run_pip(context, "test-package==1.0", env_extra={"TEST_PIP_RESULT": "17"})
    assert result.returncode == 17
    assert trace.read_text().strip() == "ran"
    lock = home / ".local/share/celina/.install.lock"
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_dry_run_neither_creates_lock_nor_runs_pip(context):
    home, _, trace, _ = context
    result = run_pip(context, "test-package==1.0", env_extra={"DRY_RUN": "1"})
    assert result.returncode == 0
    assert not trace.exists()
    assert not (home / ".local/share/celina").exists()


def test_live_ops_pip_excludes_another_process(context, tmp_path):
    home, venv, _, env = context
    (venv / "bin/pip").write_text(
        '#!/bin/sh\ntouch "$STARTED"\nwhile [ ! -f "$RELEASE" ]; do /bin/sleep 0.02; done\n'
    )
    started, release = tmp_path / "started", tmp_path / "release"
    env = dict(env, STARTED=str(started), RELEASE=str(release))
    child = subprocess.Popen(
        ["/bin/bash", "-c", 'source "$1"; pip_install_into_celina_venv example==1', "bash", str(COMMON)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 8
        while not started.exists() and child.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists()
        lock = home / ".local/share/celina/.install.lock"
        with lock.open("a") as held:
            with pytest.raises(BlockingIOError):
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        release.touch()
        child.wait(timeout=10)
    assert child.returncode == 0


def test_registry_installer_refuses_busy_pip_without_success_marker(tmp_path):
    import json

    home = tmp_path / "home"
    home.mkdir()
    venv = home / ".local/share/celina/venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("fixture\n")
    python = venv / "bin/python"
    python.write_text('#!/bin/sh\nif [ "$1" = -I ]; then exit 0; fi\necho invoked >> "$TEST_PIP_TRACE"\nexit 0\n')
    python.chmod(0o755)
    trace = tmp_path / "pip-trace"
    registry = tmp_path / "registry.json"
    registry.write_text(json.dumps({"core": {
        "description": "fixture", "requires": [], "apt": [], "external": [],
        "flatpak": [], "pip": ["fixture==1"], "units": [],
        "post_install": [], "install_check": "true",
    }}))
    env = dict(os.environ, HOME=str(home), TEST_PIP_TRACE=str(trace), CELINA_VENV=str(venv),
               OPS_REGISTRY=str(registry), OPS_STATE_DIR=str(tmp_path / "state"),
               OPS_LOG_DIR=str(tmp_path / "logs"), XDG_CONFIG_HOME=str(tmp_path / "config"),
               OPS_ALLOW_ANY_OS="1", NO_COLOR="1", DRY_RUN="0")
    lock = home / ".local/share/celina/.install.lock"
    lock.touch(mode=0o600)
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run(
            ["/bin/bash", str(ROOT / "ops/bin/install_features.sh"), "--no-preflight", "--no-gate", "--core-only"],
            env=env, capture_output=True, text=True, timeout=20,
        )
    assert result.returncode != 0, result.stdout + result.stderr
    assert "lock" in (result.stdout + result.stderr).lower()
    assert not trace.exists()
    assert not (tmp_path / "state/core.installed").exists()
    result = subprocess.run(
        ["/bin/bash", str(ROOT / "ops/bin/install_features.sh"), "--no-preflight", "--no-gate", "--core-only"],
        env=env, capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert trace.read_text().strip() == "invoked"
    assert (tmp_path / "state/core.installed").is_file()


def test_running_ops_pip_blocks_real_standalone_installer(context, simulated_install, tmp_path):
    home, venv, _, env = context
    source, _, installer_env = simulated_install
    (venv / "bin/pip").write_text(
        '#!/bin/sh\ntouch "$STARTED"\nwhile [ ! -f "$RELEASE" ]; do /bin/sleep 0.02; done\n'
    )
    started, release = tmp_path / "ops-started", tmp_path / "ops-release"
    worker_env = dict(env, STARTED=str(started), RELEASE=str(release))
    worker = subprocess.Popen(
        ["/bin/bash", "-c", 'source "$1"; pip_install_into_celina_venv example==1', "bash", str(COMMON)],
        env=worker_env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 8
        while not started.exists() and worker.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists()
        install_env = dict(installer_env, HOME=str(home))
        result = subprocess.run(
            ["/bin/bash", str(source / "install.sh")],
            env=install_env, cwd=home, capture_output=True, text=True, timeout=10,
        )
        assert result.returncode != 0
        assert "lock" in (result.stdout + result.stderr).lower()
        assert not (home / ".local/share/celina/venv").exists()
    finally:
        release.touch()
        worker.wait(timeout=10)


def test_flock_failure_refuses_pip_and_closes_descriptor(context, tmp_path):
    home, _, trace, env = context
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "flock").write_text("#!/bin/sh\nexit 19\n")
    (fake / "flock").chmod(0o755)
    result = run_pip(context, "example==1", env_extra={"PATH": f"{fake}:{env['PATH']}"})
    assert result.returncode != 0
    assert not trace.exists()
    lock = home / ".local/share/celina/.install.lock"
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
