"""Install transaction coordinator prototype checks (Linux; fcntl required).

Uses the release_prepare fixture (fake python/pip, disposable roots) and
fault-injected crash hooks. The coordinator is a default-off prototype:
nothing in production imports it. Crash-hook exceptions simulate process
death between journal phases; one test uses a real subprocess os._exit.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

fcntl = pytest.importorskip("fcntl")

from celina_pkg import install_coordinator as coord  # noqa: E402
from celina_pkg import release_prepare, release_switch  # noqa: E402
from test_phase1_release_prepare import prepare_fixture  # noqa: F401,E402

BOOT = "boot-test"


class SimulatedCrash(Exception):
    pass


def _prepare(root, source, python, name):
    return release_prepare.prepare(root, name, source, python_executable=python)


def _current_name(root):
    active = release_switch.resolve_active(root)
    return active.name if active else None


def _crash_at(point):
    def hook(hit):
        if hit == point:
            raise SimulatedCrash(hit)
    return hook


def test_publish_happy_path_commits_and_switches(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    journal = coord.publish(root, "new", txid="tx-1", boot_id=BOOT)
    assert journal["phase"] == "committed"
    assert journal["previous"] == "old"
    assert _current_name(root) == "new"
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "committed"


def test_crash_after_journal_leaves_previous_current(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-2", boot_id=BOOT,
                      crash_hook=_crash_at("after_journal_publishing"))
    assert _current_name(root) == "old"
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "aborted-not-flipped"


def test_crash_after_pointer_needs_verify_then_rollback(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-3", boot_id=BOOT,
                      crash_hook=_crash_at("after_pointer"))
    assert _current_name(root) == "new"
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "needs-verify"
    journal = coord.rollback(root, "new", boot_id=BOOT)
    assert journal["phase"] == "rolled_back"
    assert _current_name(root) == "old"


def test_crash_after_pointer_then_commit_verify(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-4", boot_id=BOOT,
                      crash_hook=_crash_at("before_commit"))
    journal = coord.commit_verify(root, "new", boot_id=BOOT)
    assert journal["phase"] == "committed"
    with pytest.raises(coord.InstallTxError):
        coord.rollback(root, "new", boot_id=BOOT)  # committed: forward-fix only


def test_recover_other_boot_is_fail_closed_report(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "new")
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-5", boot_id=BOOT,
                      crash_hook=_crash_at("after_pointer"))
    status = coord.recover(root, "new", boot_id="other-boot")
    assert status["status"] == "different-boot"
    with pytest.raises(coord.InstallTxError):
        coord.rollback(root, "new", boot_id="other-boot")


def test_publish_refuses_incomplete_generation(prepare_fixture):
    root, source, python, _log = prepare_fixture
    with pytest.raises(Exception):
        coord.publish(root, "missing", txid="tx-6", boot_id=BOOT)
    assert coord.recover(root, "missing", boot_id=BOOT)["status"] == "no-transaction"


CRASH_CHILD = """
import os
from pathlib import Path
from celina_pkg import install_coordinator as coord
root = Path(os.environ["TX_ROOT"])
def hook(point):
    if point == "after_pointer":
        os._exit(3)
coord.publish(root, "new", txid="tx-child", boot_id="boot-test", crash_hook=hook)
"""


def test_subprocess_kill_after_pointer_recovers_needs_verify(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "TX_ROOT": str(root)}
    child = subprocess.run([sys.executable, "-c", CRASH_CHILD], env=env,
                           capture_output=True, text=True, timeout=60)
    assert child.returncode == 3, child.stdout + child.stderr
    assert _current_name(root) == "new"
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "needs-verify"
    coord.rollback(root, "new", boot_id=BOOT)
    assert _current_name(root) == "old"
