"""Conservative recovery boundaries for interrupted installer transactions."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from test_celina_install_journal import initial_install, interrupt_before_publication
from test_celina_installer_phase1_safety import simulated_install  # noqa: F401
from test_celina_venv_early_recovery import install
from test_ops_pip_lock_phase1 import context, run_pip  # noqa: F401
from test_celina_stage70_phase1 import run_stage, stage_fixture  # noqa: F401


def test_recovery_can_resume_after_process_dies_after_exchange(simulated_install, tmp_path):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    helper = source / "install_transaction.py"
    code = '''
import fcntl, importlib.util, os, signal, sys
lock=open(os.path.join(sys.argv[2], '.install.lock'), 'a')
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
spec=importlib.util.spec_from_file_location("fixture_tx", sys.argv[1])
m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
original=m._restore
def interrupted(snapshot, live):
    original(snapshot, live)
    os.kill(os.getpid(), signal.SIGKILL)
m._restore=interrupted
m.recover(m.Path(sys.argv[2]))
'''
    child = subprocess.run([sys.executable, "-I", "-c", code, str(helper), str(root)],
                           env=env, capture_output=True, text=True, timeout=15)
    assert child.returncode < 0, child.stderr
    assert (root / "venv/keep").read_text() == "original\n"
    assert (root / ".install-transaction.json").exists()
    backup = list(root.glob(".venv-backup.*/venv/keep"))
    assert len(backup) == 1 and backup[0].read_text() == "changed\n"
    result = install(source, home, env, "--recover-early-upgrade")
    assert result.returncode == 0, result.stderr
    assert (root / "venv/keep").read_text() == "original\n"
    assert backup[0].read_text() == "changed\n"
    assert not (root / ".install-transaction.json").exists()


def test_early_recovery_refuses_a_different_boot(simulated_install, tmp_path):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    journal = root / ".install-transaction.json"
    record = json.loads(journal.read_text())
    record["boot"] = "00000000-0000-0000-0000-000000000000"
    journal.write_text(json.dumps(record))
    result = install(source, home, env, "--recover-early-upgrade")
    assert result.returncode != 0 and "boot" in result.stderr.lower()
    assert journal.exists() and (root / "venv/keep").read_text() == "changed\n"


@pytest.mark.parametrize("data", ["", "{}", '{"phase":"venv","phase":"publishing"}', "x" * 5000])
def test_malformed_or_oversize_journal_fails_closed(simulated_install, tmp_path, data):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    journal = root / ".install-transaction.json"
    journal.write_text(data)
    result = install(source, home, env, "--recover-early-upgrade")
    assert result.returncode != 0
    assert journal.read_text() == data
    assert (root / "venv/keep").read_text() == "changed\n"
    launch = subprocess.run([str(home / ".local/bin/celina")], env=env, cwd=home,
                            capture_output=True, text=True, timeout=10)
    assert launch.returncode != 0 and "interrupted" in launch.stderr.lower()


@pytest.mark.parametrize("kind", ["live", "snapshot"])
def test_changed_venv_identity_is_not_recovered(simulated_install, tmp_path, kind):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    if kind == "live":
        path = root / "venv"
    else:
        path = next(root.glob(".venv-backup.*/venv"))
    path.rename(path.parent / "operator-preserved")
    path.mkdir()
    (path / "keep").write_text("replacement")
    result = install(source, home, env, "--recover-early-upgrade")
    assert result.returncode != 0 and "identit" in result.stderr.lower()
    assert (path / "keep").read_text() == "replacement"
    assert (path.parent / "operator-preserved/keep").exists()
    assert (root / ".install-transaction.json").is_file()


@pytest.mark.parametrize("kind", ["public-mode", "hardlink"])
def test_unsafe_journal_metadata_is_preserved_and_refused(simulated_install, tmp_path, kind):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    journal = root / ".install-transaction.json"
    if kind == "public-mode":
        journal.chmod(0o644)
    else:
        os.link(journal, tmp_path / "journal-copy")
    result = install(source, home, env, "--recover-early-upgrade")
    assert result.returncode != 0 and "record" in result.stderr.lower()
    assert journal.exists() and (root / "venv/keep").read_text() == "changed\n"


def test_first_install_failure_is_not_automatically_adopted(simulated_install):
    source, home, env = simulated_install
    env["FAIL_STEP"] = "pip"
    result = install(source, home, env)
    assert result.returncode != 0
    root = home / ".local/share/celina"
    record = json.loads((root / ".install-transaction.json").read_text())
    assert record["phase"] == "venv" and record["backup"] is None
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode != 0 and "first install" in recovery.stderr.lower()
    assert (root / ".install-transaction.json").exists()
    assert (root / "venv").is_dir()


def test_ordinary_early_failure_recovers_and_clears_record(simulated_install):
    source, home, env, root = initial_install(simulated_install)
    (root / "venv/keep").write_text("old")
    env["FAIL_STEP"] = "pip"
    result = install(source, home, env)
    assert result.returncode != 0
    assert (root / "venv/keep").read_text() == "old"
    assert not os.path.lexists(root / ".install-transaction.json")


def test_ops_pip_refuses_interrupted_record_without_mutation(context):
    home, _, trace, _ = context
    root = home / ".local/share/celina"
    root.mkdir(parents=True)
    (root / ".install-transaction.json").write_text("corrupt but must block")
    result = run_pip(context, "fixture==1")
    assert result.returncode != 0 and "interrupted" in result.stderr.lower()
    assert not trace.exists()


def test_stage_voice_refuses_interrupted_record_after_installer(stage_fixture):
    root, home, _ = stage_fixture
    installer = root / "features/celina/install.sh"
    installer.write_text(installer.read_text() + 'echo pending > "$HOME/.local/share/celina/.install-transaction.json"\n')
    result, calls = run_stage(stage_fixture)
    assert result.returncode == 0
    assert "voice" not in calls and "interrupted" in result.stderr.lower()
    assert (home / ".local/share/celina/.install-transaction.json").is_file()


@pytest.mark.parametrize("preview", ["flag", "env-one", "check"])
def test_recover_cannot_be_combined_with_preview(simulated_install, tmp_path, preview):
    source, home, env, root = interrupt_before_publication(simulated_install, tmp_path)
    flags = ["--recover-early-upgrade"]
    if preview == "flag":
        flags.append("--dry-run")
    elif preview == "env-one":
        env["DRY_RUN"] = "1"
    else:
        flags.append("--check-upgrade")
    result = install(source, home, env, *flags)
    assert result.returncode != 0
    assert (root / ".install-transaction.json").exists()
    assert (root / "venv/keep").read_text() == "changed\n"
