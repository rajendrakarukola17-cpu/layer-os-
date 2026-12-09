"""Failure boundaries of the installer's early venv recovery."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401
from test_celina_venv_early_recovery import inject_venv_mutation, install, seed_legacy


ROOT = Path(__file__).resolve().parents[1]


def publisher_module():
    path = ROOT / "features/celina/atomic_app_publish.py"
    spec = importlib.util.spec_from_file_location("publisher_venv_fixture", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def trees(tmp_path):
    live = tmp_path / "venv"
    backup = tmp_path / ".venv-backup.fixture" / "venv"
    live.mkdir()
    backup.mkdir(parents=True)
    (live / "keep").write_text("partial")
    (backup / "keep").write_text("old")
    return live, backup


def test_exchange_unsupported_keeps_both_trees(tmp_path, monkeypatch):
    module = publisher_module()
    live, backup = trees(tmp_path)
    monkeypatch.setattr(module, "_renameat2", lambda *_args: (_ for _ in ()).throw(OSError("unsupported")))
    with pytest.raises(OSError, match="unsupported"):
        module.restore_venv(backup, live)
    assert (live / "keep").read_text() == "partial"
    assert (backup / "keep").read_text() == "old"


def test_post_exchange_sync_failure_is_uncertain_and_retains_both(tmp_path, monkeypatch):
    module = publisher_module()
    live, backup = trees(tmp_path)
    monkeypatch.setattr(module.os, "fsync", lambda *_args: (_ for _ in ()).throw(OSError("sync failed")))
    with pytest.raises(RuntimeError, match="inspect both paths"):
        module.restore_venv(backup, live)
    assert (live / "keep").read_text() == "old"
    assert (backup / "keep").read_text() == "partial"


def test_symlinked_backup_or_live_venv_is_refused(tmp_path):
    module = publisher_module()
    live, backup = trees(tmp_path)
    old = tmp_path / "outside"
    old.mkdir()
    (old / "keep").write_text("outside")
    (backup / "keep").unlink()
    backup.rmdir()
    backup.symlink_to(old, target_is_directory=True)
    with pytest.raises(ValueError):
        module.restore_venv(backup, live)
    assert (live / "keep").read_text() == "partial" and (old / "keep").read_text() == "outside"


def test_restore_failure_preserves_backup_and_reports_uncertainty(simulated_install):
    source, home, env = simulated_install
    root, venv, app = seed_legacy(home)
    inject_venv_mutation(env)
    env["FAIL_STEP"] = "pip"
    publisher = source / "atomic_app_publish.py"
    text = publisher.read_text()
    needle = '        _renameat2(root_fd, f"{holder.name}/venv", "venv", _RENAME_EXCHANGE)\n'
    assert text.count(needle) == 1
    publisher.write_text(text.replace(needle, '        raise OSError("injected restore failure")\n'))
    result = install(source, home, env)
    assert result.returncode != 0
    assert "recovery failed or is uncertain" in result.stderr.lower()
    assert (venv / "keep").read_text() == "mutated\n"
    assert (app / "keep").read_text() == "old app\n"
    backup = list(root.glob(".venv-backup.*/venv"))
    assert len(backup) == 1 and (backup[0] / "keep").read_text() == "original dependency data\n"


def test_sigkill_during_venv_work_leaves_backup_but_no_automatic_restore(simulated_install, tmp_path):
    source, home, env = simulated_install
    root, venv, app = seed_legacy(home)
    started = tmp_path / "started"
    fake = Path(env["PATH"].split(":")[0]) / "python3"
    fake.write_text('''#!/bin/sh
printf 'mutated\\n' > "$4/keep"
touch "$STARTED"
while :; do /bin/sleep 1; done
''')
    fake.chmod(0o755)
    env["STARTED"] = str(started)
    process = subprocess.Popen(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True)
    try:
        deadline = time.monotonic() + 10
        while not started.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert started.exists()
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    assert (venv / "keep").read_text() == "mutated\n"
    assert (app / "keep").read_text() == "old app\n"
    backups = list(root.glob(".venv-backup.*/venv"))
    assert len(backups) == 1 and (backups[0] / "keep").read_text() == "original dependency data\n"


def test_real_venv_real_pip_failure_restores_fixture(simulated_install):
    source, home, env = simulated_install
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    venv = root / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, timeout=30)
    (venv / "operator-marker").write_text("original\n")
    (source / "requirements.lock").write_text("--definitely-not-a-pip-option\n")
    fake = Path(env["PATH"].split(":")[0]) / "python3"
    fake.write_text('''#!/bin/sh
"$REAL_PYTHON" "$@" || exit $?
if [ "$1" = -m ] && [ "$2" = venv ]; then echo changed > "$4/operator-marker"; fi
''')
    result = install(source, home, env)
    assert result.returncode != 0 and "Core requirements" in result.stderr
    assert (venv / "operator-marker").read_text() == "original\n"
    check = subprocess.run([str(venv / "bin/python"), "-I", "-m", "pip", "--version"],
                           env=env, capture_output=True, text=True, timeout=10)
    assert check.returncode == 0, check.stderr
    backups = list(root.glob(".venv-backup.*/venv"))
    assert len(backups) == 1
    assert (backups[0] / "operator-marker").read_text() == "changed\n"
