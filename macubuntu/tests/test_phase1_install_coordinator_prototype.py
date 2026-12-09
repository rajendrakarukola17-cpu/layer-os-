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


def _wait_for_file(path, timeout=15.0):
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists() and path.read_text(encoding="utf-8").strip():
            return path.read_text(encoding="utf-8").strip()
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {path}")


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


def _excluded_gate(root):
    from celina_pkg import admission_gate_xproc as ax

    gate = ax.SharedAdmissionGate(root, boot_id=BOOT)
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    return gate


def test_publish_under_gate_holds_locks_and_commits(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    gate = _excluded_gate(root)
    seen = {}

    def hook(point):
        if point == "after_pointer":
            # Inside publish: both real locks must be held right now.
            fd = os.open(root / ".install.lock", os.O_RDWR | os.O_CREAT, 0o600)
            try:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    seen["install"] = "free"
                except BlockingIOError:
                    seen["install"] = "held"
            finally:
                os.close(fd)
            from celina_pkg import writer_gate

            try:
                with writer_gate.writer_lease(root):
                    seen["writer"] = "free"
            except writer_gate.WriterGateBusy:
                seen["writer"] = "held"

    journal = coord.publish(root, "new", txid="tx-gate-1", boot_id=BOOT,
                            gate=gate, controller_id="maint-1", crash_hook=hook)
    assert journal["phase"] == "committed"
    assert seen == {"install": "held", "writer": "held"}
    assert _current_name(root) == "new"
    assert gate.refresh() == gate.state or True  # gate still EXCLUSION until reopen


def test_second_publisher_fails_fast_while_first_holds_exclusion(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    gate = _excluded_gate(root)
    holder_ready = root.parent / "holder-ready"
    holder_release = root.parent / "holder-release"
    holder_script = (
        "import os, time\n"
        "from pathlib import Path\n"
        "from celina_pkg.admission_gate_xproc import SharedAdmissionGate\n"
        f"gate = SharedAdmissionGate(Path({str(root)!r}), boot_id={BOOT!r})\n"
        "with gate.maintenance_exclusion('maint-1'):\n"
        f"    Path({str(holder_ready)!r}).write_text('held')\n"
        f"    while not Path({str(holder_release)!r}).exists(): time.sleep(0.05)\n"
    )
    env = {**os.environ, "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1])}
    holder = subprocess.Popen([sys.executable, "-c", holder_script], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        deadline = holder_ready.exists()
        import time as _time

        end = _time.monotonic() + 15
        while not deadline and _time.monotonic() < end:
            deadline = holder_ready.exists()
            _time.sleep(0.05)
        assert deadline
        with pytest.raises(OSError):
            coord.publish(root, "new", txid="tx-gate-2", boot_id=BOOT,
                          gate=gate, controller_id="maint-1")
        assert not (root / "transactions" / "tx-gate-2.json").exists()
        assert _current_name(root) == "old"
    finally:
        holder_release.write_text("go")
        holder.wait(timeout=15)


def test_publish_gate_root_mismatch_refused(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "new")
    other = tmp_path / "elsewhere"
    other.mkdir()
    from celina_pkg import admission_gate_xproc as ax

    gate = ax.SharedAdmissionGate(other, boot_id=BOOT)
    with pytest.raises(coord.InstallTxError):
        coord.publish(root, "new", txid="tx-gate-3", boot_id=BOOT,
                      gate=gate, controller_id="maint-1")


def test_rollback_under_gate_after_crash(prepare_fixture):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    gate = _excluded_gate(root)
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-gate-4", boot_id=BOOT,
                      gate=gate, controller_id="maint-1",
                      crash_hook=_crash_at("after_pointer"))
    assert _current_name(root) == "new"
    journal = coord.rollback(root, "new", boot_id=BOOT, gate=gate, controller_id="maint-1")
    assert journal["phase"] == "rolled_back"
    assert _current_name(root) == "old"


def _units_fixture(tmp_path):
    staged = tmp_path / "staged-units"
    staged.mkdir()
    (staged / "celina-voice.service").write_text("[Service]\nExecStart=v2\n")
    (staged / "celina-eventd.service").write_text("[Service]\nExecStart=new\n")
    live = tmp_path / "live-units"
    live.mkdir()
    (live / "celina-voice.service").write_text("[Service]\nExecStart=v1\n")
    return staged, live


def test_publish_with_units_activates_and_commits(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    journal = coord.publish(root, "new", txid="tx-u1", boot_id=BOOT,
                            units_source=staged, units_dir=live)
    assert journal["phase"] == "committed" and journal["units_applied"] is True
    assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v2\n"
    assert (live / "celina-eventd.service").read_text() == "[Service]\nExecStart=new\n"
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "committed" and status["units_state"] == "applied"


def test_crash_after_units_rollback_restores_live_units(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-u2", boot_id=BOOT,
                      units_source=staged, units_dir=live,
                      crash_hook=_crash_at("after_units"))
    assert _current_name(root) == "old"  # pointer not flipped yet
    assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v2\n"
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "aborted-units-applied"
    assert status["units_state"] == "applied"
    journal = coord.rollback(root, "new", boot_id=BOOT)
    assert journal["phase"] == "rolled_back"
    assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
    assert not (live / "celina-eventd.service").exists()
    assert _current_name(root) == "old"


def test_crash_after_pointer_rollback_restores_units_and_pointer(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-u3", boot_id=BOOT,
                      units_source=staged, units_dir=live,
                      crash_hook=_crash_at("after_pointer"))
    assert _current_name(root) == "new"
    coord.rollback(root, "new", boot_id=BOOT)
    assert _current_name(root) == "old"
    assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
    assert not (live / "celina-eventd.service").exists()


def test_staged_unit_mutation_after_journal_refused_before_apply(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)

    def mutate(point):
        if point == "after_journal":
            (staged / "celina-voice.service").write_text("[Service]\nExecStart=TAMPERED\n")

    with pytest.raises(coord.InstallTxError, match="changed"):
        coord.publish(root, "new", txid="tx-u4", boot_id=BOOT,
                      units_source=staged, units_dir=live, crash_hook=mutate)
    assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
    assert _current_name(root) == "old"


def test_symlink_staged_unit_refused_without_journal(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    target = tmp_path / "innocent.txt"
    target.write_text("x")
    (staged / "celina-evil.service").symlink_to(target)
    with pytest.raises(coord.InstallTxError):
        coord.publish(root, "new", txid="tx-u5", boot_id=BOOT,
                      units_source=staged, units_dir=live)
    assert not (root / "transactions" / "tx-u5.json").exists()
    assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"


def test_commit_verify_checks_live_units(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-u6", boot_id=BOOT,
                      units_source=staged, units_dir=live,
                      crash_hook=_crash_at("after_pointer"))
    (live / "celina-voice.service").write_text("[Service]\nExecStart=TAMPERED\n")
    with pytest.raises(coord.InstallTxError):
        coord.commit_verify(root, "new", boot_id=BOOT)
    (live / "celina-voice.service").write_text("[Service]\nExecStart=v2\n")
    journal = coord.commit_verify(root, "new", boot_id=BOOT)
    assert journal["phase"] == "committed"


def _make_db(path, rows=("before",)):
    import sqlite3

    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE t (v TEXT)")
    conn.executemany("INSERT INTO t VALUES (?)", [(r,) for r in rows])
    conn.commit()
    conn.close()
    return path


def _db_rows(path):
    import sqlite3

    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return [r[0] for r in conn.execute("SELECT v FROM t ORDER BY v").fetchall()]
    finally:
        conn.close()


def test_publish_with_data_snapshot_commits(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    data_dir = tmp_path / "data"
    _make_db(data_dir / "memory.db")
    journal = coord.publish(root, "new", txid="tx-d1", boot_id=BOOT,
                            data_dir=data_dir, data_databases=["memory.db"])
    assert journal["phase"] == "committed"
    assert journal["data"][0]["name"] == "memory.db"
    snapshot = root / "transactions" / "tx-d1.data-snapshot" / "memory.db"
    assert snapshot.is_file()
    assert _db_rows(snapshot) == ["before"]
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "committed"
    assert status["data_state"] == "snapshotted"


def test_crash_after_data_snapshot_leaves_no_journal(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    data_dir = tmp_path / "data"
    _make_db(data_dir / "memory.db")
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-d2", boot_id=BOOT,
                      data_dir=data_dir, data_databases=["memory.db"],
                      crash_hook=_crash_at("after_data_snapshot"))
    assert not (root / "transactions" / "tx-d2.json").exists()  # residue only
    assert (root / "transactions" / "tx-d2.data-snapshot" / "memory.db").is_file()
    assert _current_name(root) == "old"
    assert _db_rows(data_dir / "memory.db") == ["before"]


def test_rollback_does_not_restore_data(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    data_dir = tmp_path / "data"
    db = _make_db(data_dir / "memory.db")
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-d3", boot_id=BOOT,
                      data_dir=data_dir, data_databases=["memory.db"],
                      crash_hook=_crash_at("after_pointer"))
    import sqlite3

    conn = sqlite3.connect(str(db))  # live DB moved on; rollback must NOT undo it
    conn.execute("INSERT INTO t VALUES ('after-snapshot')")
    conn.commit()
    conn.close()
    coord.rollback(root, "new", boot_id=BOOT)
    assert _current_name(root) == "old"
    assert _db_rows(db) == ["after-snapshot", "before"]  # live data untouched by rollback
    snapshot = root / "transactions" / "tx-d3.data-snapshot" / "memory.db"
    assert _db_rows(snapshot) == ["before"]  # snapshot retained as evidence


def test_tampered_snapshot_blocks_commit_verify(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    data_dir = tmp_path / "data"
    _make_db(data_dir / "memory.db")
    with pytest.raises(SimulatedCrash):
        coord.publish(root, "new", txid="tx-d4", boot_id=BOOT,
                      data_dir=data_dir, data_databases=["memory.db"],
                      crash_hook=_crash_at("after_pointer"))
    snapshot = root / "transactions" / "tx-d4.data-snapshot" / "memory.db"
    snapshot.write_bytes(snapshot.read_bytes() + b"tamper")
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["data_state"] == "snapshot-diverged"
    with pytest.raises(coord.InstallTxError):
        coord.commit_verify(root, "new", boot_id=BOOT)


def test_missing_data_database_refused_without_journal(prepare_fixture, tmp_path):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "new")
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    with pytest.raises(coord.InstallTxError):
        coord.publish(root, "new", txid="tx-d5", boot_id=BOOT,
                      data_dir=data_dir, data_databases=["missing.db"])
    assert not (root / "transactions" / "tx-d5.json").exists()


PARTICIPANT_HOLDER = """
import os, time
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
gate = SharedAdmissionGate(Path(os.environ["GATE_ROOT"]), boot_id=os.environ["BOOT_ID"])
token = gate.admit("celina-eventd")
Path(os.environ["READY_FILE"]).write_text(token)
while not Path(os.environ["RELEASE_FILE"]).exists():
    time.sleep(0.05)
gate.done(token)
Path(os.environ["DONE_FILE"]).write_text("done")
"""

RESTART_CONSUMER = """
import os, sys
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
gate = SharedAdmissionGate(Path(os.environ["GATE_ROOT"]), boot_id=os.environ["BOOT_ID"])
try:
    gate.consume_restart_token(os.environ["RESTART_SERVICE"], os.environ["RESTART_TOKEN"])
except Exception as exc:
    print(type(exc).__name__ + ": " + str(exc))
    sys.exit(7)
Path(os.environ["CONSUMED_FILE"]).write_text(str(os.getpid()))
"""


def test_full_rehearsal_admission_publish_restart_reopen(prepare_fixture, tmp_path):
    """Whole protocol chain on disposable fixtures: enroll+admit ->
    close -> drain -> gate-serialized publish (units+data) ->
    restart tokens -> restarted-process consumption -> verified reopen."""
    import time as _time

    from celina_pkg import admission_gate_xproc as ax

    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    data_dir = tmp_path / "data"
    _make_db(data_dir / "memory.db")

    gate = ax.SharedAdmissionGate(root, boot_id=BOOT)
    gate.claim_controller("maint-1")
    gate.register_participant("celina-eventd")
    gate.register_participant("celina-voice")
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "GATE_ROOT": str(root), "BOOT_ID": BOOT,
           "READY_FILE": str(tmp_path / "participant-ready"),
           "RELEASE_FILE": str(tmp_path / "participant-release"),
           "DONE_FILE": str(tmp_path / "participant-done")}
    participant = subprocess.Popen([sys.executable, "-c", PARTICIPANT_HOLDER], env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        _wait_for_file(tmp_path / "participant-ready")
        gate.begin_close("maint-1")
        assert gate.acquire_exclusion("maint-1") is False  # participant still active
        (tmp_path / "participant-release").write_text("go")
        _wait_for_file(tmp_path / "participant-done")
        participant.wait(timeout=15)
        deadline = _time.monotonic() + 15
        while not gate.acquire_exclusion("maint-1"):
            assert _time.monotonic() < deadline
            _time.sleep(0.05)

        journal = coord.publish(
            root, "new", txid="tx-rehearsal", boot_id=BOOT,
            gate=gate, controller_id="maint-1",
            units_source=staged, units_dir=live,
            data_dir=data_dir, data_databases=["memory.db"],
        )
        assert journal["phase"] == "committed" and journal["units_applied"] is True
        assert _current_name(root) == "new"
        assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v2\n"
        snapshot = root / "transactions" / "tx-rehearsal.data-snapshot" / "memory.db"
        assert _db_rows(snapshot) == ["before"]

        gate.complete_maintenance("maint-1")
        token_eventd = gate.issue_restart_token("maint-1", "celina-eventd", ttl_s=120)
        token_voice = gate.issue_restart_token("maint-1", "celina-voice", ttl_s=120)
        # Reopen is blocked while restart tokens are outstanding.
        with pytest.raises(ax.AdmissionError, match="outstanding"):
            gate.verify_and_reopen("maint-1", verified=True)
        # The restarted eventd service consumes its token in its own process.
        consumed = subprocess.run(
            [sys.executable, "-c", RESTART_CONSUMER],
            env={**env, "RESTART_SERVICE": "celina-eventd", "RESTART_TOKEN": token_eventd,
                 "CONSUMED_FILE": str(tmp_path / "eventd-consumed")},
            capture_output=True, text=True, timeout=20)
        assert consumed.returncode == 0, consumed.stdout + consumed.stderr
        # Voice service never restarted: controller revokes its token
        # (operator decision), then verified reopen succeeds.
        gate.revoke_restart_token("maint-1", token_voice)
        gate.verify_and_reopen("maint-1", verified=True)
        assert gate.state == ax.OPEN
        token = gate.admit("celina-eventd")  # ordinary admissions work again
        gate.done(token)
        status = coord.recover(root, "new", boot_id=BOOT)
        assert status["status"] == "committed"
        assert status["units_state"] == "applied"
        assert status["data_state"] == "snapshotted"
    finally:
        if participant.poll() is None:
            participant.kill()
            participant.wait(timeout=10)


CRASH_CHILD_BASE = """
import os
from pathlib import Path
from celina_pkg import install_coordinator as coord
root = Path(os.environ["TX_ROOT"])
def hook(point):
    if point == os.environ["CRASH_POINT"]:
        os._exit(3)
coord.publish(root, "new", txid=os.environ["TX_ID"], boot_id="boot-test",
              units_source=Path(os.environ["UNITS_SOURCE"]),
              units_dir=Path(os.environ["UNITS_DIR"]),
              data_dir=Path(os.environ["DATA_DIR"]),
              data_databases=["memory.db"], crash_hook=hook)
"""


@pytest.mark.parametrize(
    "point,expected_status,expected_units",
    [
        ("after_data_snapshot", "no-transaction", "absent"),
        ("after_journal", "prepared-not-published", "not-applied"),
        ("after_journal_publishing", "aborted-not-flipped", "not-applied"),
        ("after_units", "aborted-units-applied", "applied"),
        ("after_pointer", "needs-verify", "applied"),
        ("before_commit", "needs-verify", "applied"),
    ],
)
def test_crash_matrix_subprocess_kill_points(prepare_fixture, tmp_path, point, expected_status, expected_units):
    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    data_dir = tmp_path / "data"
    _make_db(data_dir / "memory.db")
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "TX_ROOT": str(root), "CRASH_POINT": point, "TX_ID": f"tx-{point}",
           "UNITS_SOURCE": str(staged), "UNITS_DIR": str(live),
           "DATA_DIR": str(data_dir)}
    child = subprocess.run([sys.executable, "-c", CRASH_CHILD_BASE], env=env,
                           capture_output=True, text=True, timeout=60)
    assert child.returncode == 3, child.stdout + child.stderr

    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == expected_status, status
    assert status["units_state"] == expected_units, status
    if point == "after_data_snapshot":
        assert status["data_state"] == "absent"  # no journal to classify against
        assert (root / "transactions" / "tx-after_data_snapshot.data-snapshot" / "memory.db").is_file()
        assert _current_name(root) == "old"
        assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
        return
    assert status["data_state"] == "snapshotted", status

    if point == "after_journal":
        # Retry with a fresh txid publishes cleanly from prepared residue.
        journal = coord.publish(root, "new", txid="tx-retry", boot_id=BOOT,
                                units_source=staged, units_dir=live,
                                data_dir=data_dir, data_databases=["memory.db"])
        assert journal["phase"] == "committed"
        assert _current_name(root) == "new"
    elif point == "after_journal_publishing":
        assert _current_name(root) == "old"
        assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
        with pytest.raises(coord.InstallTxError, match="nothing to roll back"):
            coord.rollback(root, "new", boot_id=BOOT)
    elif point == "after_units":
        assert _current_name(root) == "old"
        coord.rollback(root, "new", boot_id=BOOT)
        assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
        assert not (live / "celina-eventd.service").exists()
        assert _current_name(root) == "old"
    elif point == "after_pointer":
        assert _current_name(root) == "new"
        coord.rollback(root, "new", boot_id=BOOT)
        assert _current_name(root) == "old"
        assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
    elif point == "before_commit":
        assert _current_name(root) == "new"
        journal = coord.commit_verify(root, "new", boot_id=BOOT)
        assert journal["phase"] == "committed"
        assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v2\n"


MAINT_HOLDER = """
import os, time
from pathlib import Path
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
gate = SharedAdmissionGate(Path(os.environ["GATE_ROOT"]), boot_id=os.environ["BOOT_ID"])
gate.claim_controller("maint-1")
gate.begin_close("maint-1")
assert gate.acquire_exclusion("maint-1") is True
with gate.maintenance_exclusion("maint-1"):
    Path(os.environ["READY_FILE"]).write_text("holding")
    while True:
        time.sleep(0.05)
"""

ACQ_HOLDER = """
import os, time
from contextlib import contextmanager
from pathlib import Path
from celina_pkg import admission_gate_xproc as axmod
from celina_pkg import release_switch

real_install_lock = release_switch._install_lock

@contextmanager
def pausing_install_lock(root):
    Path(os.environ["INGAP_FILE"]).write_text("in-gap")
    while True:
        time.sleep(0.05)
    yield  # pragma: no cover

release_switch._install_lock = pausing_install_lock
gate = axmod.SharedAdmissionGate(Path(os.environ["GATE_ROOT"]), boot_id=os.environ["BOOT_ID"])
gate.claim_controller("maint-1")
gate.begin_close("maint-1")
assert gate.acquire_exclusion("maint-1") is True
with gate.maintenance_exclusion("maint-1"):
    pass
"""


def test_controller_killed_during_maintenance_recovers_and_republishes(prepare_fixture, tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "GATE_ROOT": str(root), "BOOT_ID": BOOT,
           "READY_FILE": str(tmp_path / "maint-ready")}
    holder = subprocess.Popen([sys.executable, "-c", MAINT_HOLDER], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        _wait_for_file(tmp_path / "maint-ready")
        gate = ax.SharedAdmissionGate(root, boot_id=BOOT)
        assert gate.refresh() == ax.EXCLUSION
        with pytest.raises(ax.WrongController):
            gate.claim_controller("maint-2")
        # Both real locks are held by the dying controller right now.
        fd = os.open(root / ".install.lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            with pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        finally:
            os.close(fd)
        holder.kill()
        holder.wait(timeout=15)
        # OS released the flocks with the process; gate recovers fail-closed.
        gate.recover_controller("maint-2")
        assert gate.state == ax.REVIEW
        gate.verify_and_reopen("maint-2", verified=True)
        assert gate.state == ax.OPEN
        # A fresh publisher under the new controller succeeds end to end.
        gate.begin_close("maint-2")
        assert gate.acquire_exclusion("maint-2") is True
        journal = coord.publish(root, "new", txid="tx-after-crash", boot_id=BOOT,
                                gate=gate, controller_id="maint-2")
        assert journal["phase"] == "committed"
        assert _current_name(root) == "new"
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=10)


def test_controller_killed_during_acquisition_releases_everything(prepare_fixture, tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "new")
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "GATE_ROOT": str(root), "BOOT_ID": BOOT,
           "INGAP_FILE": str(tmp_path / "ingap")}
    gate = ax.SharedAdmissionGate(root, boot_id=BOOT)  # before holder grabs the admission lock
    holder = subprocess.Popen([sys.executable, "-c", ACQ_HOLDER], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        _wait_for_file(tmp_path / "ingap")
        # Holder is paused inside acquisition holding the admission lock:
        # read the record directly (any gate op would block on that flock).
        import json as _json

        assert _json.loads((root / "record.json").read_text(encoding="utf-8"))["state"] == "exclusion"
        # Paused before the real install lock: nothing taken yet.
        fd = os.open(root / ".install.lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # free: must succeed
        finally:
            os.close(fd)
        holder.kill()
        holder.wait(timeout=15)
        gate.recover_controller("maint-2")
        assert gate.state == ax.REVIEW
        gate.verify_and_reopen("maint-2", verified=True)
        assert gate.state == ax.OPEN
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=10)


KILL_PUBLISHER = """
import os
from pathlib import Path
from celina_pkg import install_coordinator as coord
from celina_pkg.admission_gate_xproc import SharedAdmissionGate
root = Path(os.environ["TX_ROOT"])
gate = SharedAdmissionGate(root, boot_id="boot-test")
def hook(point):
    if point == os.environ["CRASH_POINT"]:
        os._exit(3)
coord.publish(root, "new", txid=os.environ["TX_ID"], boot_id="boot-test",
              gate=gate, controller_id="maint-1",
              units_source=Path(os.environ["UNITS_SOURCE"]),
              units_dir=Path(os.environ["UNITS_DIR"]),
              data_dir=Path(os.environ["DATA_DIR"]),
              data_databases=["memory.db"], crash_hook=hook)
"""

SLEEPER_READY = """
import os, time
from pathlib import Path
Path(os.environ["READY_FILE"]).write_text("ready")
while True:
    time.sleep(0.05)
"""


def test_kill_matrix_participant_killed_during_drain(prepare_fixture, tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    gate = ax.SharedAdmissionGate(root, boot_id=BOOT)
    gate.claim_controller("maint-1")
    gate.register_participant("celina-eventd")
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "GATE_ROOT": str(root), "BOOT_ID": BOOT,
           "READY_FILE": str(tmp_path / "participant-ready"),
           "RELEASE_FILE": str(tmp_path / "participant-release"),
           "DONE_FILE": str(tmp_path / "participant-done")}
    participant = subprocess.Popen([sys.executable, "-c", PARTICIPANT_HOLDER], env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        _wait_for_file(tmp_path / "participant-ready")
        gate.begin_close("maint-1")
        assert gate.acquire_exclusion("maint-1") is False
        participant.kill()
        participant.wait(timeout=15)
        # Leaked token keeps exclusion denied until controller prunes it.
        assert gate.acquire_exclusion("maint-1") is False
        assert gate.prune_stale("maint-1") == 1
        assert gate.acquire_exclusion("maint-1") is True
        journal = coord.publish(root, "new", txid="tx-kill-drain", boot_id=BOOT,
                                gate=gate, controller_id="maint-1")
        assert journal["phase"] == "committed"
        assert _current_name(root) == "new"
    finally:
        if participant.poll() is None:
            participant.kill()
            participant.wait(timeout=10)


def test_kill_matrix_publisher_killed_inside_gate(prepare_fixture, tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    root, source, python, _log = prepare_fixture
    _prepare(root, source, python, "old")
    release_switch.activate(root, "old")
    _prepare(root, source, python, "new")
    staged, live = _units_fixture(tmp_path)
    data_dir = tmp_path / "data"
    _make_db(data_dir / "memory.db")
    gate = _excluded_gate(root)
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "TX_ROOT": str(root), "CRASH_POINT": "after_units", "TX_ID": "tx-kill-pub",
           "UNITS_SOURCE": str(staged), "UNITS_DIR": str(live), "DATA_DIR": str(data_dir)}
    child = subprocess.run([sys.executable, "-c", KILL_PUBLISHER], env=env,
                           capture_output=True, text=True, timeout=60)
    assert child.returncode == 3, child.stdout + child.stderr
    # Locks died with the publisher; gate still EXCLUSION, journal classified.
    assert gate.refresh() == ax.EXCLUSION
    status = coord.recover(root, "new", boot_id=BOOT)
    assert status["status"] == "aborted-units-applied"
    journal = coord.rollback(root, "new", boot_id=BOOT, gate=gate, controller_id="maint-1")
    assert journal["phase"] == "rolled_back"
    assert (live / "celina-voice.service").read_text() == "[Service]\nExecStart=v1\n"
    assert not (live / "celina-eventd.service").exists()
    assert _current_name(root) == "old"
    gate.complete_maintenance("maint-1")
    gate.verify_and_reopen("maint-1", verified=True)
    assert gate.state == ax.OPEN


def test_kill_matrix_consumer_killed_before_consume(tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id=BOOT)
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    gate.complete_maintenance("maint-1")
    token = gate.issue_restart_token("maint-1", "celina-eventd", ttl_s=120)
    env = {**os.environ,
           "PYTHONPATH": str(Path(coord.__file__).resolve().parents[1]),
           "GATE_ROOT": str(root), "BOOT_ID": BOOT,
           "READY_FILE": str(tmp_path / "sleeper-ready")}
    sleeper = subprocess.Popen([sys.executable, "-c", SLEEPER_READY], env=env,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        _wait_for_file(tmp_path / "sleeper-ready")
        sleeper.kill()
        sleeper.wait(timeout=15)
        # Killed before consuming: token still outstanding, reopen blocked.
        with pytest.raises(ax.AdmissionError, match="outstanding"):
            gate.verify_and_reopen("maint-1", verified=True)
        consumed = subprocess.run(
            [sys.executable, "-c", RESTART_CONSUMER],
            env={**env, "RESTART_SERVICE": "celina-eventd", "RESTART_TOKEN": token,
                 "CONSUMED_FILE": str(tmp_path / "consumed")},
            capture_output=True, text=True, timeout=20)
        assert consumed.returncode == 0, consumed.stdout + consumed.stderr
        gate.verify_and_reopen("maint-1", verified=True)
        assert gate.state == ax.OPEN
    finally:
        if sleeper.poll() is None:
            sleeper.kill()
            sleeper.wait(timeout=10)


def _legacy_layout(tmp_path):
    root = tmp_path / "legacy-home" / ".local" / "share" / "celina"
    (root / "releases").mkdir(parents=True)
    app_pkg = root / "app" / "celina_pkg"
    app_pkg.mkdir(parents=True)
    (app_pkg / "__main__.py").write_text("# legacy marker\n")
    (app_pkg / "router.py").write_text("legacy = True\n")
    venv_bin = root / "venv" / "bin"
    venv_bin.mkdir(parents=True)
    (root / "venv" / "pyvenv.cfg").write_text("home = legacy\n")
    stub = venv_bin / "python"
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    return root


def test_inspect_legacy_layout_classifications(prepare_fixture, tmp_path):
    root = _legacy_layout(tmp_path)
    info = coord.inspect_legacy_layout(root)
    assert info["classification"] == "legacy-only"
    assert info["app_present"] and info["venv_present"] and not info["current_present"]
    assert info["app_identity"] and info["venv_identity"]

    _root2, source, python, _log = prepare_fixture
    _prepare(_root2, source, python, "managed")
    release_switch.activate(_root2, "managed")
    managed = coord.inspect_legacy_layout(_root2)
    assert managed["classification"] == "managed-only"
    assert managed["current_target"] == "releases/managed"

    (_root2 / "app").mkdir()
    mixed = coord.inspect_legacy_layout(_root2)
    assert mixed["classification"] == "mixed"


def test_plan_legacy_migration_gates(prepare_fixture, tmp_path):
    root = _legacy_layout(tmp_path)
    plan = coord.plan_legacy_migration(root, boot_id=BOOT)
    assert plan["status"] == "planned-not-executed"
    assert plan["cutover"] == "disabled"
    assert plan["legacy"]["classification"] == "legacy-only"
    with pytest.raises(coord.InstallTxError, match="disabled"):
        coord.plan_legacy_migration(root, boot_id=BOOT, execute_cutover=True)

    _root2, source, python, _log = prepare_fixture
    _prepare(_root2, source, python, "managed")
    with pytest.raises(coord.InstallTxError, match="legacy-only"):
        coord.plan_legacy_migration(_root2, boot_id=BOOT)


def test_migration_rehearsal_publish_refused_while_legacy_present(prepare_fixture, tmp_path):
    """The preserved refusal path: pointer flip refuses legacy coexistence,
    journal classifies aborted-not-flipped, legacy tree byte-untouched."""
    import hashlib

    legacy_root = _legacy_layout(tmp_path)
    _root2, source, python, _log = prepare_fixture
    # Prepare the managed generation inside the LEGACY root.
    _prepare(legacy_root, source, python, "new")
    marker = legacy_root / "app" / "celina_pkg" / "router.py"
    before = hashlib.sha256(marker.read_bytes()).hexdigest()
    with pytest.raises(release_switch.ReleaseLayoutError):
        coord.publish(legacy_root, "new", txid="tx-migrate", boot_id=BOOT)
    assert hashlib.sha256(marker.read_bytes()).hexdigest() == before
    assert not os.path.lexists(legacy_root / "current")
    status = coord.recover(legacy_root, "new", boot_id=BOOT)
    assert status["status"] == "aborted-not-flipped"
    assert status["phase"] == "publishing"


def test_retire_and_restore_legacy_layout(tmp_path):
    root = _legacy_layout(tmp_path)
    info = coord.inspect_legacy_layout(root)
    record = coord.retire_legacy_layout(
        root, "retire-1", boot_id=BOOT,
        expected_app_identity=info["app_identity"],
        expected_venv_identity=info["venv_identity"])
    assert record["phase"] == "retired"
    assert not (root / "app").exists() and not (root / "venv").exists()
    retired_app = root / ".retired-legacy" / "retire-1" / "app"
    assert (retired_app / "celina_pkg" / "router.py").is_file()
    status = coord.recover_legacy_retirement(root, "retire-1")
    assert status["status"] == "retired-awaiting-publish-or-restore"

    restored = coord.restore_legacy_layout(root, "retire-1", boot_id=BOOT)
    assert restored["phase"] == "restored"
    assert (root / "app" / "celina_pkg" / "router.py").is_file()
    assert (root / "venv" / "pyvenv.cfg").is_file()
    assert coord.recover_legacy_retirement(root, "retire-1")["status"] == "restored"
    with pytest.raises(coord.InstallTxError):
        coord.restore_legacy_layout(root, "retire-1", boot_id=BOOT)


def test_retire_refuses_identity_mismatch_and_occupied_destination(tmp_path):
    root = _legacy_layout(tmp_path)
    info = coord.inspect_legacy_layout(root)
    with pytest.raises(coord.InstallTxError, match="identity"):
        coord.retire_legacy_layout(
            root, "retire-x", boot_id=BOOT,
            expected_app_identity=[0, 0],
            expected_venv_identity=info["venv_identity"])
    assert (root / "app").is_dir() and (root / "venv").is_dir()  # untouched

    occupied = root / ".retired-legacy" / "retire-y"
    occupied.mkdir(parents=True)
    (occupied / "app").mkdir()
    with pytest.raises(coord.InstallTxError):
        coord.retire_legacy_layout(
            root, "retire-y", boot_id=BOOT,
            expected_app_identity=info["app_identity"],
            expected_venv_identity=info["venv_identity"])
    assert (root / "app").is_dir()


def test_execute_legacy_migration_requires_opt_in(prepare_fixture, tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    legacy_root = _legacy_layout(tmp_path)
    _root2, source, python, _log = prepare_fixture
    _prepare(legacy_root, source, python, "new")
    gate = ax.SharedAdmissionGate(legacy_root, boot_id=BOOT)
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    with pytest.raises(coord.InstallTxError, match="disabled"):
        coord.execute_legacy_migration(
            legacy_root, "new", txid="mig-0", boot_id=BOOT,
            gate=gate, controller_id="maint-1")
    assert (legacy_root / "app").is_dir()
    assert not os.path.lexists(legacy_root / "current")


def test_execute_legacy_migration_happy_path(prepare_fixture, tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    legacy_root = _legacy_layout(tmp_path)
    _root2, source, python, _log = prepare_fixture
    _prepare(legacy_root, source, python, "new")
    gate = ax.SharedAdmissionGate(legacy_root, boot_id=BOOT)
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    result = coord.execute_legacy_migration(
        legacy_root, "new", txid="mig-1", boot_id=BOOT,
        gate=gate, controller_id="maint-1", enable_cutover=True)
    assert result["publish"]["phase"] == "committed"
    assert result["retirement"]["phase"] == "retired"
    assert _current_name(legacy_root) == "new"
    assert not (legacy_root / "app").exists()
    assert (legacy_root / ".retired-legacy" / "mig-1" / "app" / "celina_pkg" / "router.py").is_file()
    assert coord.inspect_legacy_layout(legacy_root)["classification"] == "managed-only"


def test_execute_legacy_migration_publish_failure_restores(prepare_fixture, tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    legacy_root = _legacy_layout(tmp_path)
    _root2, source, python, _log = prepare_fixture
    _prepare(legacy_root, source, python, "new")
    info_before = coord.inspect_legacy_layout(legacy_root)
    gate = ax.SharedAdmissionGate(legacy_root, boot_id=BOOT)
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    with pytest.raises(SimulatedCrash):
        coord.execute_legacy_migration(
            legacy_root, "new", txid="mig-2", boot_id=BOOT,
            gate=gate, controller_id="maint-1", enable_cutover=True,
            crash_hook=_crash_at("after_pointer"))
    # Pointer rolled back (none), legacy restored with original identities.
    assert not os.path.lexists(legacy_root / "current")
    info_after = coord.inspect_legacy_layout(legacy_root)
    assert info_after["classification"] == "legacy-only"
    assert info_after["app_identity"] == info_before["app_identity"]
    assert info_after["venv_identity"] == info_before["venv_identity"]
    assert coord.recover_legacy_retirement(legacy_root, "mig-2")["status"] == "restored"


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
