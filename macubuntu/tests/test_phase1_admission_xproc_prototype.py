"""Cross-process admission prototype checks (Linux/WSL; fcntl required).

Spawns real subprocesses sharing one gate root to prove the flock-guarded
shared state: admission denied after close in *another* process, drain
gating on live tokens, and fail-closed recovery when a holder is killed.
The module under test is a default-off prototype, not production wiring.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

fcntl = pytest.importorskip("fcntl")

from celina_pkg import admission_gate_xproc as ax  # noqa: E402
from celina_pkg import release_switch, writer_gate  # noqa: E402

PY = sys.executable
PKG_PARENT = str(Path(ax.__file__).resolve().parents[1])


def _env(root):
    return {
        **os.environ,
        "PYTHONPATH": PKG_PARENT,
        "GATE_ROOT": str(root),
        "BOOT_ID": "boot-test",
    }


def _wait_for(path: Path, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and path.read_text(encoding="utf-8").strip():
            return path.read_text(encoding="utf-8").strip()
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {path}")


HOLDER = """
import os, time
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
gate.register_participant("holder")
token = gate.admit("holder")
Path(os.environ["READY_FILE"]).write_text(token)
while not Path(os.environ["RELEASE_FILE"]).exists():
    time.sleep(0.05)
gate.done(token)
Path(os.environ["DONE_FILE"]).write_text("done")
"""

CRASHER = """
import os
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
gate.register_participant("crasher")
token = gate.admit("crasher")
Path(os.environ["READY_FILE"]).write_text(token)
os._exit(3)  # hard exit: no cleanup, token intentionally leaked
"""

DENIED = """
import os, sys
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
gate.register_participant("latecomer")
try:
    gate.admit("latecomer")
except Exception as exc:
    print(type(exc).__name__)
    sys.exit(7)
print("ADMITTED")
"""


def test_close_blocks_other_process_and_drain_releases(tmp_path):
    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.claim_controller("maint-1")
    env = {
        **_env(root),
        "READY_FILE": str(tmp_path / "ready"),
        "RELEASE_FILE": str(tmp_path / "release"),
        "DONE_FILE": str(tmp_path / "done"),
    }
    holder = subprocess.Popen([PY, "-c", HOLDER], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
    try:
        token = _wait_for(tmp_path / "ready")
        assert token
        gate.begin_close("maint-1")
        # A fresh process must be denied now, and exclusion must wait.
        denied = subprocess.run([PY, "-c", DENIED], env=env, capture_output=True,
                                text=True, timeout=20)
        assert denied.returncode == 7 and "AdmissionClosed" in denied.stdout, denied.stdout
        assert gate.acquire_exclusion("maint-1") is False
        (tmp_path / "release").write_text("go")
        _wait_for(tmp_path / "done")
        holder.wait(timeout=15)
        assert gate.acquire_exclusion("maint-1") is True
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=10)


def test_killed_holder_pruned_by_controller_only(tmp_path):
    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.claim_controller("maint-1")
    env = {**_env(root), "READY_FILE": str(tmp_path / "ready")}
    crasher = subprocess.Popen([PY, "-c", CRASHER], env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True)
    _wait_for(tmp_path / "ready")
    crasher.wait(timeout=15)
    assert crasher.returncode == 3
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is False  # leaked token still active
    with pytest.raises(ax.WrongController):
        gate.prune_stale("maint-2")
    assert gate.prune_stale("maint-1") == 1  # dead pid entry removed
    assert gate.acquire_exclusion("maint-1") is True


CONTROLLER_HOLDER = """
import os, time
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
gate.claim_controller("maint-1")
gate.begin_close("maint-1")
Path(os.environ["READY_FILE"]).write_text("closing")
while True:
    time.sleep(0.05)
"""

CLAIMER_ONLY = """
import os
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
gate.claim_controller("maint-1")
Path(os.environ["READY_FILE"]).write_text("claimed")
"""


def test_controller_crash_mid_close_recovers_to_review(tmp_path):
    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    env = {**_env(root), "READY_FILE": str(tmp_path / "ready")}
    controller = subprocess.Popen([PY, "-c", CONTROLLER_HOLDER], env=env,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        _wait_for(tmp_path / "ready")
        assert gate.refresh() == ax.CLOSING
        assert gate.state == ax.CLOSING
        # Live controller: neither takeover nor recovery is allowed.
        with pytest.raises(ax.WrongController):
            gate.claim_controller("maint-2")
        with pytest.raises(ax.WrongController):
            gate.recover_controller("maint-2")
        controller.kill()
        controller.wait(timeout=15)
        # Dead controller mid-close: recovery lands in REVIEW, never OPEN.
        gate.recover_controller("maint-2")
        assert gate.state == ax.REVIEW
        assert gate.recovered_closed is True
        gate.register_participant("svc")
        with pytest.raises(ax.AdmissionClosed):
            gate.admit("svc")
        gate.verify_and_reopen("maint-2", verified=True)
        assert gate.state == ax.OPEN
    finally:
        if controller.poll() is None:
            controller.kill()
            controller.wait(timeout=10)


def test_dead_controller_open_state_allows_takeover_claim(tmp_path):
    root = tmp_path / "gate"
    env = {**_env(root), "READY_FILE": str(tmp_path / "ready")}
    claimer = subprocess.Popen([PY, "-c", CLAIMER_ONLY], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    _wait_for(tmp_path / "ready")
    claimer.wait(timeout=15)
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.claim_controller("maint-2")  # previous controller is dead, gate OPEN
    assert gate.state == ax.OPEN
    gate.register_participant("svc")
    assert gate.admit("svc")


def _install_lock_free(root) -> bool:
    fd = os.open(root / ".install.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True
    finally:
        os.close(fd)


def _writer_lease_free(root) -> bool:
    try:
        with writer_gate.writer_lease(root):
            return True
    except writer_gate.WriterGateBusy:
        return False


def _excluded_gate(tmp_path):
    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    return root, gate


def test_maintenance_exclusion_holds_both_locks_then_releases(tmp_path):
    root, gate = _excluded_gate(tmp_path)
    with gate.maintenance_exclusion("maint-1"):
        assert not _install_lock_free(root)
        assert not _writer_lease_free(root)
    assert _install_lock_free(root)
    assert _writer_lease_free(root)
    assert gate.refresh() == ax.EXCLUSION  # still closed; reopen is separate


def test_maintenance_exclusion_writer_busy_unwinds_install_lock(tmp_path):
    root, gate = _excluded_gate(tmp_path)
    with writer_gate.writer_lease(root):
        with pytest.raises(writer_gate.WriterGateBusy):
            with gate.maintenance_exclusion("maint-1"):
                pass
    assert _install_lock_free(root)  # unwound, not leaked
    assert gate.refresh() == ax.EXCLUSION


def test_maintenance_exclusion_install_busy_never_takes_writer(tmp_path):
    root, gate = _excluded_gate(tmp_path)
    with release_switch._install_lock(root):
        with pytest.raises(OSError):
            with gate.maintenance_exclusion("maint-1"):
                pass
        assert _writer_lease_free(root)  # writer lock was never taken


def test_maintenance_exclusion_requires_exclusion_state(tmp_path):
    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.claim_controller("maint-1")
    with pytest.raises(ax.AdmissionError):
        with gate.maintenance_exclusion("maint-1"):
            pass
    assert _install_lock_free(root)
    assert _writer_lease_free(root)


def test_maintenance_exclusion_is_not_reentrant(tmp_path):
    root, gate = _excluded_gate(tmp_path)
    with gate.maintenance_exclusion("maint-1"):
        with pytest.raises(OSError):
            with gate.maintenance_exclusion("maint-1"):
                pass
        assert not _install_lock_free(root)  # outer hold intact after failed re-entry
    assert _install_lock_free(root)


def test_restart_resumes_closing_and_completes_lifecycle(tmp_path):
    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    restarted = ax.SharedAdmissionGate(root, boot_id="boot-test")
    assert restarted.state == ax.CLOSING
    assert restarted.recovered_closed is True
    restarted.register_participant("svc")
    with pytest.raises(ax.AdmissionClosed):
        restarted.admit("svc")
    # The recorded controller can drive the resumed close to completion.
    assert restarted.acquire_exclusion("maint-1") is True
    restarted.complete_maintenance("maint-1")
    restarted.verify_and_reopen("maint-1", verified=True)
    assert restarted.state == ax.OPEN
