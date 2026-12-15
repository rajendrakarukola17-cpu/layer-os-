"""Checkpoint creation tests use only disposable storage roots and SQLite DBs."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sqlite3

import pytest

from celina_pkg import gear0_storage as storage


@pytest.fixture
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "storage with space"
    shared = root / "shared"
    monkeypatch.setattr(storage, "STORAGE_ROOT", root)
    monkeypatch.setattr(storage, "BACKENDS_DIR", root / "backends")
    monkeypatch.setattr(storage, "OLLAMA_DIR", root / "backends/ollama")
    monkeypatch.setattr(storage, "EDGE0_DIR", root / "backends/edge0")
    monkeypatch.setattr(storage, "SHARED_DIR", shared)
    monkeypatch.setattr(storage, "MIGRATION_DIR", root / "migration")
    monkeypatch.setattr(storage, "CHECKPOINTS_DIR", root / "checkpoints")
    monkeypatch.setattr(storage, "_CHECKPOINT_DB_FILES", [(shared / "sample.db", "sample.db")])
    monkeypatch.setattr(storage, "_CHECKPOINT_JSON_FILES", [(shared / "state.json", "state.json")])
    monkeypatch.setattr(storage, "_CHECKPOINT_LOG_FILES", [])
    storage.ensure_storage_layout()
    with sqlite3.connect(shared / "sample.db") as conn:
        conn.execute("CREATE TABLE entries (value TEXT)")
        conn.execute("INSERT INTO entries VALUES ('first')")
    return root


def test_checkpoints_with_same_label_and_second_do_not_overwrite(isolated_storage, monkeypatch):
    monkeypatch.setattr(storage.time, "time", lambda: 1234567890)
    first = Path(storage.create_checkpoint("switch"))
    with sqlite3.connect(isolated_storage / "shared/sample.db") as conn:
        conn.execute("INSERT INTO entries VALUES ('second')")
    second = Path(storage.create_checkpoint("switch"))
    assert first != second
    with sqlite3.connect(first / "sample.db") as conn:
        assert conn.execute("SELECT value FROM entries").fetchall() == [("first",)]
    with sqlite3.connect(second / "sample.db") as conn:
        assert conn.execute("SELECT value FROM entries").fetchall() == [("first",), ("second",)]
    assert len(storage.list_checkpoints()) == 2


@pytest.mark.parametrize("label", ["../escape", "/absolute", "", "a/b", "a\\b", ".", "x" * 65])
def test_unsafe_checkpoint_labels_are_rejected(isolated_storage, label):
    with pytest.raises(ValueError):
        storage.create_checkpoint(label)
    assert not list((isolated_storage / "checkpoints").iterdir())


def test_failed_copy_does_not_publish_or_leave_partial_checkpoint(isolated_storage, monkeypatch):
    (isolated_storage / "shared/state.json").write_text('{"state":"old"}')

    def fail_copy(*args, **kwargs):
        raise OSError("fixture copy failure")

    monkeypatch.setattr(storage.shutil, "copy2", fail_copy)
    with pytest.raises(OSError, match="fixture copy failure"):
        storage.create_checkpoint("switch")
    assert not list((isolated_storage / "checkpoints").iterdir())
    assert storage.list_checkpoints() == []
    with sqlite3.connect(isolated_storage / "shared/sample.db") as conn:
        assert conn.execute("SELECT value FROM entries").fetchall() == [("first",)]


def test_disappearing_source_does_not_create_empty_sqlite_db(isolated_storage):
    missing = isolated_storage / "shared/missing.db"
    with pytest.raises(sqlite3.OperationalError):
        storage._snapshot_db(missing, isolated_storage / "backup.db")
    assert not missing.exists()


def test_manifest_lists_only_the_snapshot_files(isolated_storage):
    cp = Path(storage.create_checkpoint("pre_switch"))
    manifest = json.loads((cp / "manifest.json").read_text())
    assert manifest["label"] == "pre_switch"
    assert manifest["files"] == ["sample.db"]
    assert manifest["storage_root"] == str(isolated_storage)
    assert storage.list_checkpoints()[0]["path"] == str(cp)


def test_parallel_checkpoints_do_not_share_a_directory(isolated_storage, monkeypatch):
    monkeypatch.setattr(storage.time, "time", lambda: 1234567890)
    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(pool.map(storage.create_checkpoint, ["switch"] * 8))
    assert len(set(paths)) == 8
    assert len(storage.list_checkpoints()) == 8
    for name in paths:
        with sqlite3.connect(Path(name) / "sample.db") as conn:
            assert conn.execute("SELECT value FROM entries").fetchall() == [("first",)]


def test_snapshot_sees_committed_wal_data(isolated_storage):
    source = isolated_storage / "shared/sample.db"
    with sqlite3.connect(source) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        writer.execute("INSERT INTO entries VALUES ('in WAL')")
        writer.commit()
        cp = Path(storage.create_checkpoint("wal"))
        with sqlite3.connect(cp / "sample.db") as snapshot:
            assert snapshot.execute("SELECT value FROM entries").fetchall() == [
                ("first",),
                ("in WAL",),
            ]


def test_manifest_publication_failure_cleans_up(isolated_storage, monkeypatch):
    def fail_replace(*args, **kwargs):
        raise OSError("fixture manifest failure")

    monkeypatch.setattr(storage.os, "replace", fail_replace)
    with pytest.raises(OSError, match="fixture manifest failure"):
        storage.create_checkpoint("switch")
    assert not list((isolated_storage / "checkpoints").iterdir())
    assert not storage.list_checkpoints()


def test_restore_fails_closed_with_a_live_wal_writer(isolated_storage, caplog):
    cp = Path(storage.create_checkpoint("before"))
    source = isolated_storage / "shared/sample.db"
    with sqlite3.connect(source) as writer:
        assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        writer.execute("INSERT INTO entries VALUES ('newer live data')")
        writer.commit()
        wal = Path(str(source) + "-wal")
        before_db = source.read_bytes()
        before_wal = wal.read_bytes()
        assert storage.restore_checkpoint(str(cp)) is False
        assert "restore is disabled" in caplog.text
        assert source.read_bytes() == before_db
        assert wal.read_bytes() == before_wal
        assert writer.execute("SELECT value FROM entries").fetchall() == [
            ("first",),
            ("newer live data",),
        ]
    with sqlite3.connect(source) as fresh:
        assert fresh.execute("SELECT value FROM entries").fetchall() == [
            ("first",),
            ("newer live data",),
        ]


@pytest.mark.parametrize("kind", ["missing", "unmanifested", "malformed"])
def test_restore_refuses_invalid_checkpoints_without_changing_data(isolated_storage, kind, caplog):
    cp = isolated_storage / "checkpoints" / "incomplete"
    if kind != "missing":
        cp.mkdir()
        (cp / "sample.db").write_bytes(b"not a database")
    if kind == "malformed":
        (cp / "manifest.json").write_text("invalid json")
    source = isolated_storage / "shared/sample.db"
    before = source.read_bytes()
    assert storage.restore_checkpoint(str(cp)) is False
    assert "restore is disabled" in caplog.text
    assert source.read_bytes() == before


def test_storage_initialization_keeps_lock_until_layout_finishes(isolated_storage, monkeypatch):
    import threading

    monkeypatch.setattr(storage, "_STORAGE_LOCK_FILE", isolated_storage / ".storage_lock")
    monkeypatch.setattr(
        storage, "BACKEND_STATE_FILE", isolated_storage / "shared/backend_state.json"
    )
    monkeypatch.setattr(storage, "get_backend_state", lambda: {})
    monkeypatch.setattr(storage, "set_backend_state", lambda state: None)
    first_entered, release_first, second_entered = (
        threading.Event(),
        threading.Event(),
        threading.Event(),
    )
    count_lock = threading.Lock()
    calls = 0

    def controlled_layout():
        nonlocal calls
        with count_lock:
            calls += 1
            number = calls
        if number == 1:
            first_entered.set()
            assert release_first.wait(5), "fixture timed out"
        else:
            second_entered.set()

    monkeypatch.setattr(storage, "ensure_storage_layout", controlled_layout)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(storage.initialize_storage)
        assert first_entered.wait(5)
        second = executor.submit(storage.initialize_storage)
        try:
            assert not second_entered.wait(0.3), "second initializer entered while first held lock"
        finally:
            release_first.set()
        first.result(timeout=5)
        second.result(timeout=5)
    assert second_entered.is_set()


def test_storage_lock_errors_fail_closed_and_close_handle(isolated_storage, monkeypatch):
    import builtins

    monkeypatch.setattr(storage, "_STORAGE_LOCK_FILE", isolated_storage / ".storage_lock")
    handles = []

    def tracked_open(*args, **kwargs):
        handle = builtins.open(*args, **kwargs)
        handles.append(handle)
        return handle

    def fail_flock(*args, **kwargs):
        raise OSError("fixture lock unavailable")

    monkeypatch.setattr(storage, "open", tracked_open, raising=False)
    monkeypatch.setattr(storage.fcntl, "flock", fail_flock)
    with pytest.raises(OSError, match="fixture lock unavailable"):
        storage.initialize_storage()
    assert len(handles) == 1 and handles[0].closed


def test_storage_initialization_excludes_other_processes(isolated_storage, monkeypatch):
    import subprocess
    import sys

    lock_path = isolated_storage / ".storage_lock"
    monkeypatch.setattr(storage, "_STORAGE_LOCK_FILE", lock_path)
    monkeypatch.setattr(
        storage, "BACKEND_STATE_FILE", isolated_storage / "shared/backend_state.json"
    )
    monkeypatch.setattr(storage, "get_backend_state", lambda: {})
    monkeypatch.setattr(storage, "set_backend_state", lambda state: None)
    probe = (
        "import fcntl,sys\n"
        "f=open(sys.argv[1], 'a')\n"
        "try: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)\n"
        "except BlockingIOError: sys.exit(42)\n"
    )

    def probe_lock():
        return subprocess.run(
            [sys.executable, "-c", probe, str(lock_path)], capture_output=True, timeout=5
        ).returncode

    monkeypatch.setattr(storage, "ensure_storage_layout", lambda: assert_locked())

    def assert_locked():
        assert probe_lock() == 42

    storage.initialize_storage()
    assert probe_lock() == 0


def test_storage_initialization_releases_lock_on_exception(isolated_storage, monkeypatch):
    lock_path = isolated_storage / ".storage_lock"
    monkeypatch.setattr(storage, "_STORAGE_LOCK_FILE", lock_path)

    def fail_layout():
        raise RuntimeError("fixture layout failed")

    monkeypatch.setattr(storage, "ensure_storage_layout", fail_layout)
    with pytest.raises(RuntimeError, match="fixture layout failed"):
        storage.initialize_storage()
    with lock_path.open("a") as handle:
        storage.fcntl.flock(handle, storage.fcntl.LOCK_EX | storage.fcntl.LOCK_NB)


def test_backend_state_write_failure_preserves_existing_state(isolated_storage, monkeypatch):
    state = isolated_storage / "shared/backend_state.json"
    monkeypatch.setattr(storage, "BACKEND_STATE_FILE", state)
    original = '{"active_backend":"old","switch_count":7}'
    state.write_text(original)

    def fail_replace(*args, **kwargs):
        raise OSError("fixture backend state failure")

    monkeypatch.setattr(storage.os, "replace", fail_replace)
    with pytest.raises(OSError, match="fixture backend state failure"):
        storage.set_backend_state({"active_backend": "new", "switch_count": 8})
    assert state.read_text() == original
    assert not list(state.parent.glob(".backend_state.json.*.tmp"))


@pytest.mark.parametrize("bad_state", ["{broken", "null", "[]", '"ollama"'])
def test_corrupt_backend_state_is_not_misreported_as_a_default(
    isolated_storage, monkeypatch, bad_state
):
    state = isolated_storage / "shared/backend_state.json"
    monkeypatch.setattr(storage, "BACKEND_STATE_FILE", state)
    state.write_text(bad_state)
    with pytest.raises(ValueError):
        storage.get_backend_state()
    assert state.read_text() == bad_state


def test_backend_state_atomic_write_and_read(isolated_storage, monkeypatch):
    state = isolated_storage / "shared/backend_state.json"
    monkeypatch.setattr(storage, "BACKEND_STATE_FILE", state)
    assert storage.get_backend_state()["active_backend"] == "ollama"
    expected = {"active_backend": "edge0", "switch_count": 2}
    storage.set_backend_state(expected)
    assert storage.get_backend_state() == expected
    assert state.stat().st_mode & 0o777 == 0o600
    assert not list(state.parent.glob(".backend_state.json.*.tmp"))


def test_backend_state_rejects_non_object_without_modifying_file(isolated_storage, monkeypatch):
    state = isolated_storage / "shared/backend_state.json"
    monkeypatch.setattr(storage, "BACKEND_STATE_FILE", state)
    state.write_text('{"preserved":true}')
    with pytest.raises(ValueError, match="JSON object"):
        storage.set_backend_state(["not an object"])
    assert state.read_text() == '{"preserved":true}'


def test_checkpoint_busy_database_times_out_without_publishing(isolated_storage, tmp_path):
    import os
    import subprocess
    import sys

    source = isolated_storage / "shared/sample.db"
    child_script = """
import os
from pathlib import Path
from celina_pkg import gear0_storage as s
root = Path(os.environ['CELINA_STORAGE_DIR'])
s._CHECKPOINT_DB_FILES = [(root / 'shared/sample.db', 'sample.db')]
s._CHECKPOINT_JSON_FILES = []
s._CHECKPOINT_LOG_FILES = []
s._CHECKPOINT_BACKUP_TIMEOUT_SEC = 0.2
try:
    s.create_checkpoint('busy')
except TimeoutError:
    print('bounded timeout')
else:
    raise SystemExit('busy backup unexpectedly succeeded')
"""
    env = dict(os.environ, CELINA_STORAGE_DIR=str(isolated_storage), HOME=str(tmp_path / "home"))
    with sqlite3.connect(source) as writer:
        assert writer.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        writer.execute("BEGIN EXCLUSIVE")
        writer.execute("INSERT INTO entries VALUES ('uncommitted')")
        result = subprocess.run(
            [sys.executable, "-c", child_script],
            env=env,
            capture_output=True,
            text=True,
            timeout=4,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        assert "bounded timeout" in result.stdout
        assert not list((isolated_storage / "checkpoints").iterdir())
        writer.rollback()
    with sqlite3.connect(source) as conn:
        assert conn.execute("SELECT value FROM entries").fetchall() == [("first",)]


def test_corrupt_source_is_not_published_as_a_checkpoint(isolated_storage):
    source = isolated_storage / "shared/sample.db"
    source.write_bytes(b"fixture is not a sqlite database")
    before = source.read_bytes()
    with pytest.raises(sqlite3.DatabaseError):
        storage.create_checkpoint("corrupt")
    assert source.read_bytes() == before
    assert not list((isolated_storage / "checkpoints").iterdir())
    assert not storage.list_checkpoints()


def test_snapshot_connections_set_busy_timeout(isolated_storage):
    """A5: every SQLite connection in gear0_storage sets a busy timeout.

    The checkpoint opens two connections. Without an explicit busy_timeout a
    locked database falls back to SQLite's implicit retry loop, which is exactly
    what the progress-callback deadline exists to bound -- the bound is only
    real if the connection stops waiting on its own. This asserts the behaviour
    on the live connections rather than grepping the source, because a grep for
    the string passes even if it is set on a connection that never runs.
    """
    observed: list[tuple[int, int]] = []
    real_connect = storage.sqlite3.connect

    def recording_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        # busy_timeout is a read-only-in-practice pragma: reading it returns the
        # configured value for *this* connection.
        observed.append((id(conn), conn.execute("PRAGMA busy_timeout").fetchone()[0]))
        return conn

    with sqlite3.connect(isolated_storage / "shared/sample.db") as keepalive:
        keepalive.execute("INSERT INTO entries VALUES ('before snapshot')")
        keepalive.commit()
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(storage.sqlite3, "connect", recording_connect)
            cp = Path(storage.create_checkpoint("busy"))

    assert len(observed) == 2, f"expected 2 checkpoint connections, saw {len(observed)}"
    for _conn_id, timeout_ms in observed:
        assert timeout_ms == storage._CHECKPOINT_BUSY_TIMEOUT_MS, (
            "checkpoint connection left busy_timeout at the SQLite default"
        )
    assert timeout_ms > 0, "busy_timeout must be non-zero, or SQLite gives up instantly"
    with sqlite3.connect(cp / "sample.db") as snapshot:
        assert snapshot.execute("SELECT value FROM entries").fetchall() == [
            ("first",),
            ("before snapshot",),
        ]


def test_snapshot_does_not_force_wal_on_the_readonly_source(tmp_path):
    """journal_mode is a file property, so it must not be set on the read-only
    source handle: SQLite rejects it with "attempt to write a readonly database".
    The destination is a fresh writable checkpoint file and does get WAL.
    """
    source = tmp_path / "rollback-mode.db"
    with sqlite3.connect(source) as writer:
        assert writer.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        writer.execute("CREATE TABLE entries (value TEXT)")
        writer.execute("INSERT INTO entries VALUES ('rollback journal')")
        writer.commit()

    snapshot = tmp_path / "snapshot.db"
    storage._snapshot_db(source, snapshot)

    with sqlite3.connect(snapshot) as result:
        assert result.execute("SELECT value FROM entries").fetchall() == [
            ("rollback journal",)
        ]
        assert result.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
