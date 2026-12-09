"""The journal CLI requires an inherited matching, exclusive installer lock."""
from __future__ import annotations

import fcntl
from pathlib import Path
import subprocess
import sys

from test_celina_install_journal import interrupt_before_publication
from test_celina_installer_phase1_safety import simulated_install  # noqa: F401


def test_direct_journal_recovery_without_matching_lock_fails(simulated_install, tmp_path):
    source, _, env, root = interrupt_before_publication(simulated_install, tmp_path)
    helper = source / "install_transaction.py"
    result = subprocess.run([sys.executable, "-I", str(helper), "recover", str(root), "0"],
                            env=env, capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert (root / ".install-transaction.json").is_file()
    assert (root / "venv/keep").read_text() == "changed\n"


def test_direct_journal_recovery_with_busy_separate_lock_fd_fails(simulated_install, tmp_path):
    source, _, env, root = interrupt_before_publication(simulated_install, tmp_path)
    helper = source / "install_transaction.py"
    with (root / ".install.lock").open("a") as held, (root / ".install.lock").open("a") as second:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = subprocess.run([sys.executable, "-I", str(helper), "recover", str(root), str(second.fileno())],
                                env=env, pass_fds=(second.fileno(),), capture_output=True, text=True, timeout=10)
    assert result.returncode != 0
    assert (root / ".install-transaction.json").is_file()
    assert (root / "venv/keep").read_text() == "changed\n"
