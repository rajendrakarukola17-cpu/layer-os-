"""Signed backup manifests: HMAC identity over snapshot evidence.

A manifest binds store name + snapshot SHA-256 + integrity/probe
results under a caller-held key file. Verification recomputes the
signature and re-validates the snapshot; tampering with either the
manifest or the snapshot (or verifying under the wrong key) fails.
Restore remains disabled — this is verification only.
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest

from celina_pkg import backup_validation as bv


def _key_file(tmp_path: Path, name="key.bin", seed=b"\x01" * 32) -> Path:
    key = tmp_path / name
    key.write_bytes(seed)
    if os.name == "posix":
        key.chmod(0o600)
    return key


def _snapshot(tmp_path: Path, db_name="memory.db") -> Path:
    live = tmp_path / "live" / db_name
    live.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(live))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE probe (v TEXT)")
    conn.execute("INSERT INTO probe VALUES ('before')")
    conn.commit()
    conn.close()
    snapshot = tmp_path / "snapshots" / db_name
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    bv.snapshot_database(live, snapshot)
    return snapshot


def test_sign_and_verify_happy_path(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")
    assert manifest["store"] == "memory.db"
    assert manifest["sha256"]
    assert key.read_bytes().hex() not in json.dumps(manifest)
    result = bv.verify_signed_manifest(manifest, key)
    assert result["ok"] is True, result
    assert result["signature_valid"] is True
    assert result["hash_match"] is True


def test_tampered_snapshot_fails_verification(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")
    data = bytearray(snapshot.read_bytes())
    data[len(data) // 2] ^= 0xFF
    snapshot.write_bytes(bytes(data))
    result = bv.verify_signed_manifest(manifest, key)
    assert result["ok"] is False
    assert result["hash_match"] is False


def test_tampered_manifest_fails_signature(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")
    manifest["probe_rows"] = 999
    result = bv.verify_signed_manifest(manifest, key)
    assert result["ok"] is False
    assert result["signature_valid"] is False


def test_wrong_key_fails_verification(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    other = _key_file(tmp_path, name="other.bin", seed=b"\x02" * 32)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")
    result = bv.verify_signed_manifest(manifest, other)
    assert result["ok"] is False
    assert result["signature_valid"] is False


def test_restore_to_sandbox_preserves_live_store(tmp_path):
    live = tmp_path / "live" / "memory.db"
    live.parent.mkdir(parents=True)
    conn = sqlite3.connect(str(live))
    conn.execute("CREATE TABLE probe (v TEXT)")
    conn.execute("INSERT INTO probe VALUES ('before')")
    conn.commit()
    conn.close()
    live_sha_before = hashlib.sha256(live.read_bytes()).hexdigest()
    snapshot = tmp_path / "snapshots" / "memory.db"
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    bv.snapshot_database(live, snapshot)
    key = _key_file(tmp_path)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")

    sandbox = tmp_path / "sandbox"
    result = bv.restore_snapshot_to_sandbox(manifest, key, sandbox)
    assert result["ok"] is True
    restored = sandbox / "memory.db"
    assert restored.is_file()
    check = bv.validate_snapshot(restored, expected_sha256=manifest["sha256"])
    assert check["ok"] is True and check["probe_rows"] == 1
    # Live store byte-identical: restore rehearsal never touches it.
    assert hashlib.sha256(live.read_bytes()).hexdigest() == live_sha_before
    assert _row_values(restored) == ["before"]


def test_restore_refuses_tampered_snapshot_and_wrong_key(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")
    target = snapshot.read_bytes()
    snapshot.write_bytes(target[:-4] + b"XXXX")
    with pytest.raises(bv.BackupValidationError):
        bv.restore_snapshot_to_sandbox(manifest, key, tmp_path / "sandbox-a")
    assert not (tmp_path / "sandbox-a" / "memory.db").exists()


def test_restore_refuses_existing_destination(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "memory.db").write_bytes(b"occupied")
    with pytest.raises(bv.BackupValidationError):
        bv.restore_snapshot_to_sandbox(manifest, key, sandbox)
    assert (sandbox / "memory.db").read_bytes() == b"occupied"


def _row_values(path: Path):
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return [r[0] for r in conn.execute("SELECT v FROM probe ORDER BY v").fetchall()]
    finally:
        conn.close()


def _store_snapshot(tmp_path: Path, name: str, rows) -> Path:
    live = tmp_path / "live" / name
    live.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(live))
    conn.execute("CREATE TABLE IF NOT EXISTS probe (v TEXT)")
    conn.execute("DELETE FROM probe")
    conn.executemany("INSERT INTO probe VALUES (?)", [(r,) for r in rows])
    conn.commit()
    conn.close()
    snapshot = tmp_path / "snapshots" / name
    snapshot.parent.mkdir(parents=True, exist_ok=True)
    if snapshot.exists():
        snapshot.unlink()  # rebuilding this fixture store from newer rows
    bv.snapshot_database(live, snapshot)
    return snapshot


def _consistent_set(tmp_path):
    key = _key_file(tmp_path)
    tasks = _store_snapshot(tmp_path, "tasks.db", ["t1", "t2"])
    traces = _store_snapshot(tmp_path, "traces.db", ["t1", "t2"])
    manifest = bv.build_snapshot_set(
        {"tasks.db": tasks, "traces.db": traces}, key,
        set_name="rehearsal", links=[("traces.db", "tasks.db")])
    return key, tasks, traces, manifest


def test_snapshot_set_build_and_verify_consistent(tmp_path):
    key, _tasks, _traces, manifest = _consistent_set(tmp_path)
    result = bv.verify_snapshot_set(manifest, key)
    assert result["ok"] is True, result
    assert result["signature_valid"] is True
    assert result["members"]["tasks.db"]["ok"] is True
    assert result["members"]["traces.db"]["ok"] is True


def test_snapshot_set_refuses_inconsistent_references_at_build(tmp_path):
    key = _key_file(tmp_path)
    tasks = _store_snapshot(tmp_path, "tasks.db", ["t1", "t2"])
    traces = _store_snapshot(tmp_path, "traces.db", ["t1", "t2", "t3"])
    with pytest.raises(bv.BackupValidationError, match="inconsistent"):
        bv.build_snapshot_set({"tasks.db": tasks, "traces.db": traces}, key,
                              set_name="drifted", links=[("traces.db", "tasks.db")])


def test_verify_detects_drift_with_valid_signatures(tmp_path):
    """Operator re-signs a mismatched member into the set: signatures are
    valid, but the cross-store reference check must still fail."""
    key, tasks, _traces, manifest = _consistent_set(tmp_path)
    drifted_traces = _store_snapshot(tmp_path, "traces.db", ["t1", "t2", "t9"])
    drifted_member = bv.build_signed_manifest(drifted_traces, key, store_name="traces.db")
    forged = json.loads(json.dumps(manifest))
    forged["members"]["traces.db"] = drifted_member
    body = {k: v for k, v in forged.items() if k != "signature"}
    forged["signature"] = bv._signature(key.read_bytes(), body)
    result = bv.verify_snapshot_set(forged, key)
    assert result["signature_valid"] is True
    assert result["ok"] is False
    assert any("cross-store" in e for e in result["errors"]), result


def test_verify_set_tampered_member_snapshot(tmp_path):
    key, _tasks, traces, manifest = _consistent_set(tmp_path)
    data = bytearray(traces.read_bytes())
    data[len(data) // 2] ^= 0xFF
    traces.write_bytes(bytes(data))
    result = bv.verify_snapshot_set(manifest, key)
    assert result["ok"] is False
    assert result["members"]["traces.db"]["hash_match"] is False


def _live_db(tmp_path: Path, name: str, rows) -> Path:
    live = tmp_path / "live" / name
    live.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(live))
    conn.execute("CREATE TABLE IF NOT EXISTS probe (v TEXT)")
    conn.execute("DELETE FROM probe")
    conn.executemany("INSERT INTO probe VALUES (?)", [(r,) for r in rows])
    conn.commit()
    conn.close()
    return live


def _excluded_gate(root: Path, boot_id="boot-test"):
    from celina_pkg import admission_gate_xproc as ax

    gate = ax.SharedAdmissionGate(root, boot_id=boot_id)
    gate.claim_controller("maint-1")
    gate.begin_close("maint-1")
    assert gate.acquire_exclusion("maint-1") is True
    return gate


@pytest.mark.skipif(os.name != "posix", reason="admission gate requires fcntl")
def test_capture_snapshot_set_under_exclusion(tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    root = tmp_path / "gate"
    gate = _excluded_gate(root)
    key = _key_file(tmp_path)
    live = {"tasks.db": _live_db(tmp_path, "tasks.db", ["t1", "t2"]),
            "traces.db": _live_db(tmp_path, "traces.db", ["t1", "t2"])}
    snap_dir = tmp_path / "captured"
    manifest = bv.capture_snapshot_set(
        gate, "maint-1", live, snap_dir, key, set_name="rehearsal",
        links=[("traces.db", "tasks.db")])
    result = bv.verify_snapshot_set(manifest, key)
    assert result["ok"] is True, result
    assert (snap_dir / "tasks.db").is_file()


@pytest.mark.skipif(os.name != "posix", reason="admission gate requires fcntl")
def test_capture_requires_exclusion_and_controller(tmp_path):
    from celina_pkg import admission_gate_xproc as ax

    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.claim_controller("maint-1")
    key = _key_file(tmp_path)
    live = {"tasks.db": _live_db(tmp_path, "tasks.db", ["t1"])}
    snap_dir = tmp_path / "captured"
    with pytest.raises(ax.AdmissionError):  # still OPEN, not EXCLUSION
        bv.capture_snapshot_set(gate, "maint-1", live, snap_dir, key, set_name="nope")
    assert not (snap_dir / "tasks.db").exists()
    gate2_root = tmp_path / "gate2"
    gate2 = _excluded_gate(gate2_root)
    with pytest.raises(ax.WrongController):
        bv.capture_snapshot_set(gate2, "maint-2", live, snap_dir, key, set_name="nope")


CAPTURE_HOLDER = """
import os, time
from pathlib import Path
from celina_pkg import backup_validation as bv
from celina_pkg.admission_gate_xproc import SharedAdmissionGate

real_snapshot = bv.snapshot_database
def pausing_snapshot(src, dest):
    Path(os.environ["READY_FILE"]).write_text("capturing")
    while not Path(os.environ["RELEASE_FILE"]).exists():
        time.sleep(0.05)
    return real_snapshot(src, dest)
bv.snapshot_database = pausing_snapshot

gate = SharedAdmissionGate(Path(os.environ["GATE_ROOT"]), boot_id="boot-test")
gate.claim_controller("maint-1")
gate.begin_close("maint-1")
assert gate.acquire_exclusion("maint-1") is True
manifest = bv.capture_snapshot_set(
    gate, "maint-1",
    {"tasks.db": Path(os.environ["LIVE_TASKS"]), "traces.db": Path(os.environ["LIVE_TRACES"])},
    Path(os.environ["SNAP_DIR"]), Path(os.environ["KEY_FILE"]),
    set_name="held-capture", links=[("traces.db", "tasks.db")])
import json
Path(os.environ["MANIFEST_OUT"]).write_text(json.dumps(manifest))
"""


@pytest.mark.skipif(os.name != "posix", reason="admission gate requires fcntl")
def test_writer_refused_during_gate_capture(tmp_path):
    from celina_pkg import admission_gate_xproc as ax
    from celina_pkg import writer_gate

    root = tmp_path / "gate"
    gate = ax.SharedAdmissionGate(root, boot_id="boot-test")
    gate.register_participant("writer-svc")
    key = _key_file(tmp_path)
    live_tasks = _live_db(tmp_path, "tasks.db", ["t1"])
    live_traces = _live_db(tmp_path, "traces.db", ["t1"])
    env = {**os.environ,
           "PYTHONPATH": str(Path(bv.__file__).resolve().parents[1]),
           "GATE_ROOT": str(root), "KEY_FILE": str(key),
           "LIVE_TASKS": str(live_tasks), "LIVE_TRACES": str(live_traces),
           "SNAP_DIR": str(tmp_path / "captured"),
           "READY_FILE": str(tmp_path / "capturing"),
           "RELEASE_FILE": str(tmp_path / "capture-release"),
           "MANIFEST_OUT": str(tmp_path / "set-manifest.json")}
    holder = subprocess.Popen([sys.executable, "-c", CAPTURE_HOLDER], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        deadline = time.monotonic() + 15
        while not (tmp_path / "capturing").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert (tmp_path / "capturing").exists(), "holder never entered capture"
        # Cooperating writers are refused for the whole capture window.
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.writer_lease(root):
                pass
        with pytest.raises(ax.AdmissionClosed):
            gate.admit("writer-svc")
        (tmp_path / "capture-release").write_text("go")
        holder.wait(timeout=20)
        assert holder.returncode == 0
        manifest = json.loads((tmp_path / "set-manifest.json").read_text(encoding="utf-8"))
        result = bv.verify_snapshot_set(manifest, key)
        assert result["ok"] is True, result
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait(timeout=10)


@pytest.mark.skipif(os.name != "posix", reason="admission gate requires fcntl")
def test_restore_set_to_sandbox_reverifies_links(tmp_path):
    gate = _excluded_gate(tmp_path / "gate")
    key = _key_file(tmp_path)
    live = {"tasks.db": _live_db(tmp_path, "tasks.db", ["t1", "t2"]),
            "traces.db": _live_db(tmp_path, "traces.db", ["t1", "t2"])}
    snap_dir = tmp_path / "captured"
    manifest = bv.capture_snapshot_set(
        gate, "maint-1", live, snap_dir, key, set_name="rehearsal",
        links=[("traces.db", "tasks.db")])
    sandbox = tmp_path / "sandbox"
    result = bv.restore_snapshot_set_to_sandbox(manifest, key, sandbox)
    assert result["ok"] is True
    assert result["stores"]["tasks.db"]["probe_rows"] == 2
    # Restored copies form a consistent set again when re-signed/re-verified.
    rebuilt = bv.build_snapshot_set(
        {"tasks.db": sandbox / "tasks.db", "traces.db": sandbox / "traces.db"},
        key, set_name="restored", links=[("traces.db", "tasks.db")])
    assert bv.verify_snapshot_set(rebuilt, key)["ok"] is True
    # Originals untouched by the restore.
    assert bv.verify_snapshot_set(manifest, key)["ok"] is True


def test_restore_set_refuses_tampered_member(tmp_path):
    key, _tasks, traces, manifest = _consistent_set(tmp_path)
    data = bytearray(traces.read_bytes())
    data[len(data) // 2] ^= 0xFF
    traces.write_bytes(bytes(data))
    sandbox = tmp_path / "sandbox"
    with pytest.raises(bv.BackupValidationError):
        bv.restore_snapshot_set_to_sandbox(manifest, key, sandbox)
    assert not (sandbox / "traces.db").exists()
    assert not (sandbox / "tasks.db").exists()


def test_restore_set_refuses_existing_destination_without_partial_copy(tmp_path):
    key, _tasks, _traces, manifest = _consistent_set(tmp_path)
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    (sandbox / "traces.db").write_bytes(b"occupied")
    with pytest.raises(bv.BackupValidationError):
        bv.restore_snapshot_set_to_sandbox(manifest, key, sandbox)
    assert (sandbox / "traces.db").read_bytes() == b"occupied"
    assert not (sandbox / "tasks.db").exists()  # pre-checked all-or-nothing


def test_restore_set_detects_validly_signed_drift(tmp_path):
    key, _tasks, _traces, manifest = _consistent_set(tmp_path)
    drifted = _store_snapshot(tmp_path, "traces.db", ["t1", "t2", "t9"])
    forged = json.loads(json.dumps(manifest))
    forged["members"]["traces.db"] = bv.build_signed_manifest(
        drifted, key, store_name="traces.db")
    body = {k: v for k, v in forged.items() if k != "signature"}
    forged["signature"] = bv._signature(key.read_bytes(), body)
    with pytest.raises(bv.BackupValidationError, match="cross-store"):
        bv.restore_snapshot_set_to_sandbox(forged, key, tmp_path / "sandbox")
    assert not (tmp_path / "sandbox" / "tasks.db").exists()


WRITER_INSERT = """
import os, sqlite3
from pathlib import Path
conn = sqlite3.connect(str(Path(os.environ["LIVE_TRACES"])))
conn.execute("INSERT INTO probe VALUES ('t3')")
conn.commit()
conn.close()
print("writer-inserted")
"""


@pytest.mark.skipif(os.name != "posix", reason="admission gate requires fcntl")
def test_noncooperating_writer_mutation_detected_at_capture(tmp_path, monkeypatch):
    """A writer that ignores the gate entirely mutates traces between the
    per-store snapshots during capture. Capture must refuse the drifted
    set (link check) instead of signing a torn cross-store state — this
    is the documented boundary of the gate guarantee."""
    gate = _excluded_gate(tmp_path / "gate")
    key = _key_file(tmp_path)
    live_tasks = _live_db(tmp_path, "tasks.db", ["t1", "t2"])
    live_traces = _live_db(tmp_path, "traces.db", ["t1", "t2"])
    real_snapshot = bv.snapshot_database
    calls = {"n": 0}

    def pausing_snapshot(src, dest):
        calls["n"] += 1
        if calls["n"] == 2:  # traces is second: mutate live traces before it
            env = {**os.environ, "LIVE_TRACES": str(live_traces)}
            out = subprocess.run([sys.executable, "-c", WRITER_INSERT], env=env,
                                 capture_output=True, text=True, timeout=30)
            assert out.returncode == 0 and "writer-inserted" in out.stdout, out.stdout + out.stderr
        return real_snapshot(src, dest)

    monkeypatch.setattr(bv, "snapshot_database", pausing_snapshot)
    with pytest.raises(bv.BackupValidationError, match="inconsistent"):
        bv.capture_snapshot_set(
            gate, "maint-1",
            {"tasks.db": live_tasks, "traces.db": live_traces},
            tmp_path / "captured", key, set_name="drifted-capture",
            links=[("traces.db", "tasks.db")])
    # The non-cooperating writer was never blocked by the gate.
    assert _row_values(live_traces) == ["t1", "t2", "t3"]
    # Snapshot residue exists (tasks taken, traces taken post-mutation)
    # but no signed set was produced from the torn combination.
    assert (tmp_path / "captured" / "tasks.db").is_file()
    assert (tmp_path / "captured" / "traces.db").is_file()


def test_missing_and_weak_key_files_refused(tmp_path):
    snapshot = _snapshot(tmp_path)
    with pytest.raises(bv.BackupValidationError):
        bv.build_signed_manifest(snapshot, tmp_path / "absent.bin", store_name="memory.db")
    weak = _key_file(tmp_path, name="weak.bin", seed=b"short")
    with pytest.raises(bv.BackupValidationError):
        bv.build_signed_manifest(snapshot, weak, store_name="memory.db")


@pytest.mark.skipif(os.name != "posix", reason="key mode bits are POSIX-only")
def test_world_readable_key_refused(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    key.chmod(0o644)
    with pytest.raises(bv.BackupValidationError):
        bv.build_signed_manifest(snapshot, key, store_name="memory.db")


VERIFY_CHILD = """
import json, os, sys
from pathlib import Path
from celina_pkg import backup_validation as bv
manifest = json.loads(Path(os.environ["MANIFEST_FILE"]).read_text(encoding="utf-8"))
result = bv.verify_signed_manifest(manifest, Path(os.environ["KEY_FILE"]))
print("OK" if result["ok"] else "FAIL:" + ",".join(result["errors"]))
sys.exit(0 if result["ok"] else 7)
"""


def test_verify_in_separate_process(tmp_path):
    snapshot = _snapshot(tmp_path)
    key = _key_file(tmp_path)
    manifest = bv.build_signed_manifest(snapshot, key, store_name="memory.db")
    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text(json.dumps(manifest), encoding="utf-8")
    env = {**os.environ,
           "PYTHONPATH": str(Path(bv.__file__).resolve().parents[1]),
           "MANIFEST_FILE": str(manifest_file), "KEY_FILE": str(key)}
    good = subprocess.run([sys.executable, "-c", VERIFY_CHILD], env=env,
                          capture_output=True, text=True, timeout=30)
    assert good.returncode == 0 and "OK" in good.stdout, good.stdout + good.stderr
    wrong = _key_file(tmp_path, name="wrong.bin", seed=b"\x03" * 32)
    bad = subprocess.run([sys.executable, "-c", VERIFY_CHILD],
                         env={**env, "KEY_FILE": str(wrong)},
                         capture_output=True, text=True, timeout=30)
    assert bad.returncode == 7 and "FAIL" in bad.stdout, bad.stdout + bad.stderr
