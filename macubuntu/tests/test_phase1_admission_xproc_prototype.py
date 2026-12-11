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


LOCK_HOLDER = """
import fcntl, os, time
from pathlib import Path
root = Path(os.environ["GATE_ROOT"])
fd = os.open(root / ".admission.lock", os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
Path(os.environ["READY_FILE"]).write_text("locked")
while not Path(os.environ["RELEASE_FILE"]).exists():
    time.sleep(0.05)
import os as _os
_os.close(fd)
"""

MAINT_HOLDER = """
import os, time
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
with gate.maintenance_exclusion("maint-1"):
    Path(os.environ["ACQUIRED_FILE"]).write_text("acquired")
    while not Path(os.environ["RELEASE2_FILE"]).exists():
        time.sleep(0.05)
Path(os.environ["DONE_FILE"]).write_text("done")
"""


def test_maintenance_acquisition_is_serialized_by_admission_lock(tmp_path):
    """While another process holds the admission lock, maintenance
    acquisition must block *before* touching install/writer locks —
    the state check and lock acquisition are one serialized step."""
    root, gate = _excluded_gate(tmp_path)
    env = {
        **_env(root),
        "READY_FILE": str(tmp_path / "lock-ready"),
        "RELEASE_FILE": str(tmp_path / "lock-release"),
        "ACQUIRED_FILE": str(tmp_path / "acquired"),
        "RELEASE2_FILE": str(tmp_path / "release2"),
        "DONE_FILE": str(tmp_path / "maint-done"),
    }
    holder = subprocess.Popen([PY, "-c", LOCK_HOLDER], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
    maint = None
    try:
        _wait_for(tmp_path / "lock-ready")
        maint = subprocess.Popen([PY, "-c", MAINT_HOLDER], env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
        time.sleep(1.0)  # maint must be blocked on the admission lock by now
        assert not (tmp_path / "acquired").exists()
        assert _install_lock_free(root)  # nothing taken yet
        assert _writer_lease_free(root)
        (tmp_path / "lock-release").write_text("go")
        _wait_for(tmp_path / "acquired")
        assert not _install_lock_free(root)
        assert not _writer_lease_free(root)
        (tmp_path / "release2").write_text("go")
        _wait_for(tmp_path / "maint-done")
        maint.wait(timeout=15)
        assert _install_lock_free(root)
    finally:
        for proc in (maint, holder):
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)


MAINT_PAUSED_IN_GAP = """
import os, time
from contextlib import contextmanager
from pathlib import Path
from celina_pkg import admission_gate_xproc as axmod
from celina_pkg import release_switch

real_install_lock = release_switch._install_lock

@contextmanager
def pausing_install_lock(root):
    Path(os.environ["INGAP_FILE"]).write_text("in-gap")
    while not Path(os.environ["GO_FILE"]).exists():
        time.sleep(0.02)
    with real_install_lock(root):
        yield

release_switch._install_lock = pausing_install_lock
root = Path(os.environ["GATE_ROOT"])
gate = axmod.SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
with gate.maintenance_exclusion("maint-1"):
    Path(os.environ["ACQUIRED_FILE"]).write_text("acquired")
    while not Path(os.environ["RELEASE2_FILE"]).exists():
        time.sleep(0.02)
Path(os.environ["DONE_FILE"]).write_text("done")
"""

CHANGER = """
import os
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
gate.enter_review("maint-1")
Path(os.environ["CHANGED_FILE"]).write_text("review")
"""


def test_maintenance_acquire_is_atomic_against_state_change(tmp_path):
    """Pause maintenance inside the check->acquire gap (fault injection):
    a concurrent enter_review from another process must not complete
    until acquisition finishes — the state check and lock acquisition
    are serialized under the admission lock."""
    root, gate = _excluded_gate(tmp_path)
    env = {
        **_env(root),
        "INGAP_FILE": str(tmp_path / "ingap"),
        "GO_FILE": str(tmp_path / "go"),
        "ACQUIRED_FILE": str(tmp_path / "acquired"),
        "RELEASE2_FILE": str(tmp_path / "release2"),
        "DONE_FILE": str(tmp_path / "maint-done"),
        "CHANGED_FILE": str(tmp_path / "changed"),
    }
    maint = subprocess.Popen([PY, "-c", MAINT_PAUSED_IN_GAP], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    changer = None
    try:
        _wait_for(tmp_path / "ingap")
        changer = subprocess.Popen([PY, "-c", CHANGER], env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
        time.sleep(1.0)
        # In the gap: changer must still be blocked, nothing acquired yet.
        assert changer.poll() is None, "state change interleaved into the acquisition gap"
        assert not (tmp_path / "changed").exists()
        assert not (tmp_path / "acquired").exists()
        assert _install_lock_free(root)
        (tmp_path / "go").write_text("go")
        _wait_for(tmp_path / "acquired")
        assert not _install_lock_free(root)
        (tmp_path / "release2").write_text("go")
        _wait_for(tmp_path / "maint-done")
        maint.wait(timeout=15)
        changer.wait(timeout=15)
        assert (tmp_path / "changed").exists()
    finally:
        for proc in (changer, maint):
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)


SHARED_HOLDER = """
import fcntl, os, time
from pathlib import Path
root = Path(os.environ["GATE_ROOT"])
fd = os.open(root / ".install.lock", os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_SH)
Path(os.environ["READY_FILE"]).write_text("shared-held")
while not Path(os.environ["RELEASE_FILE"]).exists():
    time.sleep(0.05)
os.close(fd)
"""


def test_root_mismatch_refused_at_construction(tmp_path):
    gate_root = tmp_path / "gate"
    install_root = tmp_path / "install"
    install_root.mkdir()
    with pytest.raises(ax.AdmissionError):
        ax.SharedAdmissionGate(gate_root, boot_id="boot-test",
                               expected_install_root=install_root)


def test_root_match_accepted_symlink_and_relative_refused(tmp_path):
    install_root = tmp_path / "install"
    install_root.mkdir()
    gate = ax.SharedAdmissionGate(install_root, boot_id="boot-test",
                                  expected_install_root=install_root)
    assert gate.refresh() == ax.OPEN
    link = tmp_path / "link"
    link.symlink_to(install_root, target_is_directory=True)
    with pytest.raises(ax.AdmissionError):
        ax.SharedAdmissionGate(tmp_path / "other", boot_id="boot-test",
                               expected_install_root=link)
    with pytest.raises(ax.AdmissionError):
        ax.SharedAdmissionGate(tmp_path / "other2", boot_id="boot-test",
                               expected_install_root=Path("relative/path"))


def test_shared_install_holder_blocks_maintenance_until_exit(tmp_path):
    """A launcher-style shared install lock (held for a service lifetime)
    must block exclusive maintenance acquisition until the holder exits:
    that is the drain dependency made visible."""
    root, gate = _excluded_gate(tmp_path)
    env = {**_env(root),
           "READY_FILE": str(tmp_path / "shared-ready"),
           "RELEASE_FILE": str(tmp_path / "shared-release")}
    holder = subprocess.Popen([PY, "-c", SHARED_HOLDER], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
    try:
        _wait_for(tmp_path / "shared-ready")
        with pytest.raises(OSError):
            with gate.maintenance_exclusion("maint-1"):
                pass
        (tmp_path / "shared-release").write_text("go")
        holder.wait(timeout=15)
        with gate.maintenance_exclusion("maint-1"):
            assert not _install_lock_free(root)
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=10)


def test_shared_restart_lock_possible_after_maintenance_while_closed(tmp_path):
    """After maintenance releases the flocks the gate is still EXCLUSION:
    a restarted service can take the shared install lock (launcher
    compatible), but ordinary admission stays denied until reopen."""
    root, gate = _excluded_gate(tmp_path)
    gate.register_participant("svc")
    with gate.maintenance_exclusion("maint-1"):
        pass
    gate.complete_maintenance("maint-1")
    fd = os.open(root / ".install.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)  # restart-style shared hold
        with pytest.raises(ax.AdmissionClosed):
            gate.admit("svc")
    finally:
        os.close(fd)
    gate.verify_and_reopen("maint-1", verified=True)
    token = gate.admit("svc")
    gate.done(token)


def _maintained_gate(tmp_path):
    root, gate = _excluded_gate(tmp_path)
    gate.complete_maintenance("maint-1")
    return root, gate


def test_restart_token_issue_consume_single_use(tmp_path):
    root, gate = _maintained_gate(tmp_path)
    token = gate.issue_restart_token("maint-1", "celina-eventd", ttl_s=60)
    stored = (root / "restart_tokens.json").read_text(encoding="utf-8")
    assert token not in stored  # only the hash is persisted
    assert gate.consume_restart_token("celina-eventd", token) is True
    with pytest.raises(ax.AdmissionError, match="already"):
        gate.consume_restart_token("celina-eventd", token)


def test_reopen_blocked_while_restart_token_outstanding(tmp_path):
    root, gate = _maintained_gate(tmp_path)
    token = gate.issue_restart_token("maint-1", "celina-eventd", ttl_s=60)
    with pytest.raises(ax.AdmissionError, match="outstanding"):
        gate.verify_and_reopen("maint-1", verified=True)
    with pytest.raises(ax.AdmissionError, match="service"):
        gate.consume_restart_token("celina-daemon", token)
    assert gate.consume_restart_token("celina-eventd", token) is True
    gate.verify_and_reopen("maint-1", verified=True)
    assert gate.state == ax.OPEN


def test_expired_restart_token_cannot_consume_and_blocks_reopen(tmp_path):
    root, gate = _maintained_gate(tmp_path)
    token = gate.issue_restart_token("maint-1", "celina-eventd", ttl_s=0.2)
    time.sleep(0.35)
    with pytest.raises(ax.AdmissionError, match="expired"):
        gate.consume_restart_token("celina-eventd", token)
    with pytest.raises(ax.AdmissionError, match="outstanding"):
        gate.verify_and_reopen("maint-1", verified=True)
    gate.revoke_restart_token("maint-1", token)
    gate.verify_and_reopen("maint-1", verified=True)
    assert gate.state == ax.OPEN


def test_restart_token_requires_maintenance_and_controller(tmp_path):
    root, gate = _excluded_gate(tmp_path)  # EXCLUSION but maintenance not done
    with pytest.raises(ax.AdmissionError):
        gate.issue_restart_token("maint-1", "celina-eventd", ttl_s=60)
    gate.complete_maintenance("maint-1")
    with pytest.raises(ax.WrongController):
        gate.issue_restart_token("maint-2", "celina-eventd", ttl_s=60)
    with pytest.raises(ax.AdmissionError, match="unknown"):
        gate.consume_restart_token("celina-eventd", "deadbeef" * 8)


RESTART_CONSUMER = """
import os, sys
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["GATE_ROOT"])
gate = SharedAdmissionGate(root, boot_id=os.environ["BOOT_ID"])
try:
    gate.consume_restart_token(os.environ["RESTART_SERVICE"], os.environ["RESTART_TOKEN"])
except Exception as exc:
    print(type(exc).__name__ + ": " + str(exc))
    sys.exit(7)
Path(os.environ["CONSUMED_FILE"]).write_text(str(os.getpid()))
"""


def test_restart_token_consumed_by_restarted_process(tmp_path):
    root, gate = _maintained_gate(tmp_path)
    token = gate.issue_restart_token("maint-1", "celina-eventd", ttl_s=120)
    base_env = {**_env(root), "RESTART_SERVICE": "celina-eventd",
                "CONSUMED_FILE": str(tmp_path / "consumed")}
    # A restarted service presenting a tampered token is refused.
    # Flip the first hex char deterministically (appending "ff" would be a
    # no-op for the ~1/256 of tokens already ending in "ff").
    tampered = ("0" if token[0] != "0" else "1") + token[1:]
    assert tampered != token
    bad = subprocess.run([PY, "-c", RESTART_CONSUMER],
                         env={**base_env, "RESTART_TOKEN": tampered},
                         capture_output=True, text=True, timeout=20)
    assert bad.returncode == 7 and "AdmissionError" in bad.stdout, bad.stdout
    # The real restarted service consumes it in its own process.
    good = subprocess.run([PY, "-c", RESTART_CONSUMER],
                          env={**base_env, "RESTART_TOKEN": token},
                          capture_output=True, text=True, timeout=20)
    assert good.returncode == 0, good.stdout + good.stderr
    assert (tmp_path / "consumed").read_text(encoding="utf-8").isdigit()
    gate.verify_and_reopen("maint-1", verified=True)
    assert gate.state == ax.OPEN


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
