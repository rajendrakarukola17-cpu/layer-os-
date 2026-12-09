"""Temporary-only tests of the non-destructive SQLite migration primitive."""
import importlib
import importlib.util
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest


def _migration():
    name = "celina_pkg.db_migration"
    assert importlib.util.find_spec(name) is not None, "SQLite migration helper is missing"
    return importlib.import_module(name)


def _db(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE items (value TEXT)")
    conn.execute("INSERT INTO items VALUES (?)", (value,))
    conn.commit()
    return conn


def _legacy_receipt(migration, source, destination):
    """Create a representative old receipt in fixtures, not via the disabled API."""
    import json
    assert migration.copy_sqlite_database(source, destination) == "copied"
    info = destination.stat()
    record = {"version": 1, "source": str(source.absolute()),
              "destination": str(destination.absolute()), "device": info.st_dev,
              "inode": info.st_ino, "source_state": migration._source_state(source)}
    migration._receipt_path(destination).write_text(json.dumps(record), encoding="utf-8")


def test_migrates_committed_wal_data_and_keeps_original(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "legacy/source.db", tmp_path / "xdg/db/source.db"
    conn = _db(src, "first")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("INSERT INTO items VALUES ('in-wal')")
        conn.commit()
        assert (src.parent / "source.db-wal").exists()
        assert migration.copy_sqlite_database(src, dst) == "copied"
        assert src.exists()
        with sqlite3.connect(dst) as copied:
            assert copied.execute("SELECT value FROM items ORDER BY rowid").fetchall() == [("first",), ("in-wal",)]
        assert dst.stat().st_mode & 0o777 == 0o600
        assert migration.copy_sqlite_database(src, dst) == "destination-exists"
    finally:
        conn.close()


def test_existing_destination_reported_and_never_overwritten(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "legacy.db", tmp_path / "target.db"
    _db(src, "old").close()
    _db(dst, "new").close()
    assert migration.copy_sqlite_database(src, dst) == "destination-exists"
    with sqlite3.connect(dst) as conn:
        assert conn.execute("SELECT value FROM items").fetchone() == ("new",)
    with sqlite3.connect(src) as conn:
        assert conn.execute("SELECT value FROM items").fetchone() == ("old",)


def test_missing_source_does_not_create_destination_directory(tmp_path):
    migration = _migration()
    dst = tmp_path / "new/target.db"
    assert migration.copy_sqlite_database(tmp_path / "missing.db", dst) == "source-missing"
    assert not dst.parent.exists()


def test_invalid_database_fails_without_publishing_partial_target(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "bad.db", tmp_path / "out/target.db"
    src.write_bytes(b"not a sqlite database")
    with pytest.raises(sqlite3.DatabaseError):
        migration.copy_sqlite_database(src, dst)
    assert not dst.exists()
    assert not list(dst.parent.iterdir())
    assert src.read_bytes() == b"not a sqlite database"


def test_concurrent_migrations_never_replace_destination(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "legacy.db", tmp_path / "out/target.db"
    _db(src, "original").close()
    with ThreadPoolExecutor(max_workers=2) as executor:
        outcomes = list(executor.map(lambda _: migration.copy_sqlite_database(src, dst), range(2)))
    assert sorted(outcomes) == ["copied", "destination-exists"]
    with sqlite3.connect(dst) as conn:
        assert conn.execute("SELECT value FROM items").fetchone() == ("original",)


def test_symlink_source_is_refused(tmp_path):
    migration = _migration()
    source = tmp_path / "source.db"
    _db(source, "x").close()
    alias = tmp_path / "alias.db"
    alias.symlink_to(source)
    with pytest.raises(ValueError, match="symlink"):
        migration.copy_sqlite_database(alias, tmp_path / "out.db")


def test_cutover_requires_explicit_confirmation_and_does_not_touch_files(tmp_path):
    migration = _migration()
    assert hasattr(migration, "complete_cutover"), "explicit cutover API is missing"
    src, dst = tmp_path / "old.db", tmp_path / "new/db.db"
    _db(src, "value").close()
    with pytest.raises(PermissionError, match="disabled"):
        migration.complete_cutover(src, dst, writers_stopped=False)
    assert src.exists()
    assert not dst.parent.exists()


def test_legacy_data_cannot_be_cut_over_and_no_destination_created(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new/db.db"
    _db(src, "value").close()
    with pytest.raises(PermissionError, match="cutover"):
        migration.resolve_database_path(src, dst)
    with pytest.raises(PermissionError, match="disabled"):
        migration.complete_cutover(src, dst, writers_stopped=True)
    assert src.exists() and not dst.parent.exists()


def test_cutover_does_not_overwrite_or_accept_unmarked_destination(tmp_path):
    migration = _migration()
    assert hasattr(migration, "complete_cutover"), "explicit cutover API is missing"
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "old").close()
    _db(dst, "different").close()
    with pytest.raises(PermissionError, match="cutover"):
        migration.resolve_database_path(src, dst)
    with pytest.raises(PermissionError, match="disabled"):
        migration.complete_cutover(src, dst, writers_stopped=True)
    with sqlite3.connect(dst) as conn:
        assert conn.execute("SELECT value FROM items").fetchone() == ("different",)


def test_cutover_receipt_does_not_authorize_a_replaced_destination(tmp_path):
    migration = _migration()
    assert hasattr(migration, "complete_cutover"), "explicit cutover API is missing"
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "old").close()
    _legacy_receipt(migration, src, dst)
    replacement = tmp_path / "replacement.db"
    _db(replacement, "replacement").close()
    replacement.replace(dst)
    with pytest.raises(PermissionError, match="cutover"):
        migration.resolve_database_path(src, dst)


def test_cutover_rejects_legacy_database_changed_after_copy(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "before").close()
    _legacy_receipt(migration, src, dst)
    with sqlite3.connect(src) as old:
        old.execute("INSERT INTO items VALUES ('after')")
    with pytest.raises(PermissionError, match="cutover"):
        migration.resolve_database_path(src, dst)


def test_cutover_does_not_invoke_copy_or_create_receipt(tmp_path, monkeypatch):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "before").close()
    def forbidden(*args, **kwargs):
        raise AssertionError("disabled cutover must not copy")
    monkeypatch.setattr(migration, "copy_sqlite_database", forbidden)
    with pytest.raises(PermissionError, match="disabled"):
        migration.complete_cutover(src, dst, writers_stopped=True)
    assert not dst.exists() and not migration._receipt_path(dst).exists()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal", ".cutover.json"])
def test_copy_refuses_orphan_destination_artifacts_without_publishing(tmp_path, suffix):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "old").close()
    artifact = tmp_path / ("new.db" + suffix)
    artifact.write_bytes(b"unexpected artifact")
    assert migration.copy_sqlite_database(src, dst) == "destination-exists"
    assert not dst.exists()
    assert artifact.read_bytes() == b"unexpected artifact"


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_gate_rejects_orphan_target_sidecars_even_without_legacy(tmp_path, suffix):
    migration = _migration()
    src, dst = tmp_path / "no-old.db", tmp_path / "new.db"
    (tmp_path / ("new.db" + suffix)).write_bytes(b"unexpected wal")
    with pytest.raises(PermissionError, match="sidecar"):
        migration.resolve_database_path(src, dst)


def test_gate_rejects_orphan_cutover_receipt_without_destination(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "no-old.db", tmp_path / "new.db"
    (tmp_path / "new.db.cutover.json").write_text("{}", encoding="utf-8")
    with pytest.raises(PermissionError, match="receipt"):
        migration.resolve_database_path(src, dst)


def test_raw_copy_refuses_nonregular_source_wal_without_opening_it(tmp_path, monkeypatch):
    from pathlib import Path
    import os
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "value").close()
    wal = tmp_path / "old.db-wal"
    os.mkfifo(wal)
    original = Path.open
    def reject_fifo_open(path, *args, **kwargs):
        assert path != wal, "a FIFO sidecar must not be opened"
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "open", reject_fifo_open)
    with pytest.raises(ValueError, match="regular"):
        migration.copy_sqlite_database(src, dst)
    assert not dst.exists()


def test_raw_copy_refuses_source_rollback_journal(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "value").close()
    (tmp_path / "old.db-journal").write_bytes(b"unreviewed")
    with pytest.raises(ValueError, match="journal"):
        migration.copy_sqlite_database(src, dst)
    assert not dst.exists()


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal", ".cutover.json"])
def test_copy_rechecks_target_artifacts_after_snapshot(tmp_path, monkeypatch, suffix):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "value").close()
    artifact = tmp_path / ("new.db" + suffix)
    connect = migration.sqlite3.connect

    class SourceProxy:
        def __init__(self, connection):
            self.connection = connection
        def backup(self, *args, **kwargs):
            self.connection.backup(*args, **kwargs)
            artifact.write_bytes(b"appeared during copy")
        def close(self):
            self.connection.close()

    def wrapped(database, *args, **kwargs):
        connection = connect(database, *args, **kwargs)
        return SourceProxy(connection) if kwargs.get("uri") else connection

    monkeypatch.setattr(migration.sqlite3, "connect", wrapped)
    assert migration.copy_sqlite_database(src, dst) == "destination-exists"
    assert not dst.exists()
    assert artifact.read_bytes() == b"appeared during copy"


def test_nonregular_receipt_is_conflict_without_reading_it(tmp_path, monkeypatch):
    from pathlib import Path
    import os
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "old").close()
    _db(dst, "other").close()
    receipt = tmp_path / "new.db.cutover.json"
    os.mkfifo(receipt)
    original = Path.read_text
    def checked(path, *args, **kwargs):
        assert path != receipt, "nonregular receipt must not be read"
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", checked)
    assert migration.copy_sqlite_database(src, dst) == "destination-exists"
    with pytest.raises(PermissionError, match="cutover"):
        migration.resolve_database_path(src, dst)


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_gate_refuses_orphan_legacy_sidecars_when_main_db_is_missing(tmp_path, suffix):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    artifact = tmp_path / ("old.db" + suffix)
    artifact.write_bytes(b"unreviewed")
    with pytest.raises(PermissionError, match="legacy.*sidecar"):
        migration.resolve_database_path(src, dst)
    assert not dst.exists()
    assert artifact.read_bytes() == b"unreviewed"


def test_gate_refuses_nonregular_destination_without_legacy_database(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "missing.db", tmp_path / "new.db"
    dst.mkdir()
    with pytest.raises(PermissionError, match="regular"):
        migration.resolve_database_path(src, dst)


def test_gate_accepts_live_wal_for_already_completed_destination(tmp_path):
    migration = _migration()
    src, dst = tmp_path / "old.db", tmp_path / "new.db"
    _db(src, "old").close()
    _legacy_receipt(migration, src, dst)
    conn = sqlite3.connect(dst)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("INSERT INTO items VALUES ('new')")
        conn.commit()
        assert (tmp_path / "new.db-wal").exists()
        assert migration.resolve_database_path(src, dst) == dst
        assert migration._receipt_matches(src, dst)
    finally:
        conn.close()
