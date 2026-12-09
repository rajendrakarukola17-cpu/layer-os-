"""Interruption journal integration using only disposable homes and processes."""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import signal
import subprocess
import time

import pytest

from test_celina_installer_phase1_safety import simulated_install  # noqa: F401
from test_celina_venv_early_recovery import install


def initial_install(fixture):
    source, home, env = fixture
    result = install(source, home, env)
    assert result.returncode == 0, result.stdout + result.stderr
    root = home / ".local/share/celina"
    assert not os.path.lexists(root / ".install-transaction.json")
    return source, home, env, root


def interrupt_before_publication(fixture, tmp_path):
    source, home, env, root = initial_install(fixture)
    (root / "venv/keep").write_text("original\n")
    start = tmp_path / "started"
    fake = Path(env["PATH"].split(":")[0]) / "python3"
    fake.write_text('''#!/bin/sh
printf 'changed\\n' > "$4/keep"
touch "$STARTED"
while :; do /bin/sleep 1; done
''')
    fake.chmod(0o755)
    env["STARTED"] = str(start)
    process = subprocess.Popen(["/bin/bash", str(source / "install.sh")], env=env, cwd=home,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               start_new_session=True)
    try:
        deadline = time.monotonic() + 10
        while not start.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert start.exists()
        os.killpg(process.pid, signal.SIGKILL)
        process.wait(timeout=10)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=10)
    return source, home, env, root


def test_success_does_not_leave_journal(simulated_install):
    _, _, _, root = initial_install(simulated_install)
    assert not os.path.lexists(root / ".install-transaction.json")


def test_crashed_upgrade_blocks_launch_and_installer_until_explicit_recovery(simulated_install, tmp_path):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    journal = root / ".install-transaction.json"
    assert journal.is_file()
    assert json.loads(journal.read_text())["phase"] == "venv"
    assert (root / "venv/keep").read_text() == "changed\n"
    launch = subprocess.run([str(home / ".local/bin/celina")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=10)
    assert launch.returncode != 0 and "interrupted" in launch.stderr.lower()
    check = install(source, home, env, "--check-upgrade")
    assert check.returncode != 0 and "interrupted" in check.stderr.lower()
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode == 0, recovery.stdout + recovery.stderr
    assert not os.path.lexists(journal)
    assert (root / "venv/keep").read_text() == "original\n"
    backups = list(root.glob(".venv-backup.*/venv/keep"))
    assert len(backups) == 1 and backups[0].read_text() == "changed\n"
    launch = subprocess.run([str(home / ".local/bin/celina")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=10)
    assert launch.returncode == 0, launch.stderr


def test_early_recovery_fails_when_installer_lock_is_busy(simulated_install, tmp_path):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    with (root / ".install.lock").open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = install(source, home, env, "--recover-early-upgrade")
    assert result.returncode != 0 and "lock" in result.stderr.lower()
    assert (root / ".install-transaction.json").exists()
    assert (root / "venv/keep").read_text() == "changed\n"


def test_recovery_refuses_changed_app_identity(simulated_install, tmp_path):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    (root / "app").rename(root / "operator-old-app")
    (root / "app").mkdir()
    (root / "app/keep").write_text("operator replacement")
    result = install(source, home, env, "--recover-early-upgrade")
    assert result.returncode != 0
    assert (root / "app/keep").read_text() == "operator replacement"
    assert (root / "venv/keep").read_text() == "changed\n"
    assert (root / ".install-transaction.json").exists()


def test_late_publication_failure_stays_blocked_and_is_not_auto_recovered(simulated_install):
    source, home, env, root = initial_install(simulated_install)
    (root / "venv/keep").write_text("old venv\n")
    publisher = source / "atomic_app_publish.py"
    original = publisher.read_text()
    needle = "        _renameat2(fd, stage.name, app.name, flags)\n"
    assert original.count(needle) == 1
    publisher.write_text(original.replace(needle, needle + "        raise RuntimeError('after exchange')\n"))
    result = install(source, home, env)
    assert result.returncode != 0
    journal = root / ".install-transaction.json"
    assert json.loads(journal.read_text())["phase"] == "publishing"
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode != 0 and "publication" in recovery.stderr.lower()
    assert journal.exists()
    assert len(list(root.glob(".venv-backup.*/venv"))) == 1
    assert len(list(root.glob(".app-publication.*"))) == 1
    launch = subprocess.run([str(home / ".local/bin/celina")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=10)
    assert launch.returncode != 0 and "interrupted" in launch.stderr.lower()


def test_existing_journal_symlink_is_not_replaced_or_followed(simulated_install, tmp_path):
    source, home, env, root = initial_install(simulated_install)
    target = tmp_path / "operator-file"
    target.write_text("important")
    journal = root / ".install-transaction.json"
    journal.symlink_to(target)
    result = install(source, home, env)
    assert result.returncode != 0 and "interrupted" in result.stderr.lower()
    assert journal.is_symlink() and target.read_text() == "important"
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode != 0
    assert journal.is_symlink() and target.read_text() == "important"
