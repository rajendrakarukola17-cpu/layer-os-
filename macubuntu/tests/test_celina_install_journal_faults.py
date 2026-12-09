"""Injected journal durability failures preserve unresolved state."""
from __future__ import annotations

import json
from pathlib import Path

from test_celina_install_journal import initial_install
from test_celina_installer_phase1_safety import simulated_install  # noqa: F401
from test_celina_venv_early_recovery import inject_venv_mutation, install


def test_begin_sync_failure_does_not_start_venv_mutation(simulated_install, tmp_path):
    source, home, env, root = initial_install(simulated_install)
    (root / "venv/keep").write_text("old venv")
    called = tmp_path / "called"
    fake = Path(env["PATH"].split(":")[0]) / "python3"
    fake.write_text(fake.read_text().replace("#!/bin/sh\n", '#!/bin/sh\ntouch "$TEST_CALLED"\n', 1))
    env["TEST_CALLED"] = str(called)
    journal = source / "install_transaction.py"
    text = journal.read_text()
    needle = "def _sync_dir(path: Path) -> None:\n"
    assert text.count(needle) == 1
    journal.write_text(text.replace(needle, needle + '    raise OSError("injected directory sync failure")\n'))
    result = install(source, home, env)
    assert result.returncode != 0
    assert "venv mutation not started" in result.stderr
    assert not called.exists() and (root / "venv/keep").read_text() == "old venv"
    assert (root / ".install-transaction.json").is_file()
    assert json.loads((root / ".install-transaction.json").read_text())["phase"] == "venv"


def test_publishing_sync_failure_is_conservatively_uncertain(simulated_install):
    source, home, env, root = initial_install(simulated_install)
    (root / "venv/keep").write_text("old venv")
    inject_venv_mutation(env)
    journal = source / "install_transaction.py"
    text = journal.read_text()
    needle = '        os.replace(temporary, root / NAME)\n        _sync_dir(root)\n'
    assert text.count(needle) == 1
    journal.write_text(text.replace(needle, '        os.replace(temporary, root / NAME)\n        raise OSError("injected publishing sync failure")\n'))
    result = install(source, home, env)
    assert result.returncode != 0
    record = json.loads((root / ".install-transaction.json").read_text())
    assert record["phase"] == "publishing"
    assert (root / "venv/keep").read_text() == "mutated\n"
    backup = list(root.glob(".venv-backup.*/venv/keep"))
    assert len(backup) == 1 and backup[0].read_text() == "old venv"
    recovery = install(source, home, env, "--recover-early-upgrade")
    assert recovery.returncode != 0 and "publication" in recovery.stderr.lower()
    assert (root / ".install-transaction.json").exists()
