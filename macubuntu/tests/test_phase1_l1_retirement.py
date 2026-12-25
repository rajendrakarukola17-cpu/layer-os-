"""Legacy L1 retirement prototype checks (fixtures only, disposable DBs).

Builds DBs shaped like the real L0 file (legacy `l1_cache` incl.
JSON-list/float/garbage blobs, `l1_cache_v2` stamped fallback rows, an
unrelated table) and proves: classify is read-only and fail-closed;
retire refuses without explicit confirmation and changes nothing;
confirmed retire snapshots first (validated), drops the legacy table
transactionally with v2/other data intact, and is idempotent; restore
refuses without confirmation, refuses after post-retirement writes
(diverged) and with WAL sidecars present, and round-trips cleanly.
"""
import os
from contextlib import closing
from pathlib import Path

import pytest

from celina_pkg import backup_validation as bv
from celina_pkg import l1_retirement as lr
from celina_pkg.sqlite_utils import init_production_db

LEGACY_DDL = """
CREATE TABLE IF NOT EXISTS l1_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    input_hash TEXT NOT NULL,
    embedding BLOB NOT NULL,
    response_json TEXT NOT NULL,
    created_at REAL NOT NULL
)"""
V2_DDL = """
CREATE TABLE IF NOT EXISTS l1_cache_v2 (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    input_hash TEXT NOT NULL,
    embedding BLOB NOT NULL,
    response_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    embedder_id TEXT NOT NULL
)"""


def _build_db(path: Path, *, legacy: int = 3, v2: int = 2) -> Path:
    with closing(init_production_db(path)) as conn:
        conn.execute(LEGACY_DDL)
        conn.execute(V2_DDL)
        conn.execute("CREATE TABLE other_data (k TEXT PRIMARY KEY, v TEXT)")
        conn.execute("INSERT INTO other_data VALUES ('keep', 'me')")
        blobs = [b'["0.1", "0.2"]', b"\x00\x01\x02\x03", b"garbage-not-a-vector"]
        for i in range(legacy):
            conn.execute(
                "INSERT INTO l1_cache (input_hash, embedding, response_json, created_at)"
                " VALUES (?, ?, ?, ?)",
                (f"h{i}", blobs[i % len(blobs)], '{"content": "old"}', 1000.0 + i),
            )
        for i in range(v2):
            conn.execute(
                "INSERT INTO l1_cache_v2 (input_hash, embedding, response_json, created_at, embedder_id)"
                " VALUES (?, ?, ?, ?, ?)",
                (f"v{i}", b"\x00" * 16, '{"content": "new"}', 2000.0 + i, "fallback-sha256-v1"),
            )
        conn.commit()
    return path


@pytest.fixture()
def db_path(tmp_path):
    return _build_db(tmp_path / "l0.db")


@pytest.fixture()
def qdir(tmp_path):
    return tmp_path / "quarantine"


def _counts(path: Path) -> dict:
    info = lr.classify(path)
    assert info["status"] == "present" and info["integrity"] == "ok"
    return info


def test_classify_present_absent_and_corrupt(tmp_path, db_path):
    info = _counts(db_path)
    assert info["legacy_present"] is True and info["legacy_rows"] == 3
    assert info["v2_rows"] == 2 and info["v2_embedder_ids"] == ["fallback-sha256-v1"]
    assert lr.classify(tmp_path / "missing.db")["status"] == "absent"
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"not a database at all" * 10)
    assert lr.classify(corrupt)["status"] == "corrupt"


def test_retire_requires_confirmation_and_changes_nothing(db_path, qdir):
    before = _counts(db_path)
    with pytest.raises(lr.L1RetirementError, match="confirm_retire=True"):
        lr.retire(db_path, quarantine_dir=qdir)
    assert _counts(db_path)["legacy_rows"] == before["legacy_rows"] == 3
    assert not qdir.exists()


def test_retire_round_trip_and_idempotent(db_path, qdir):
    result = lr.retire(db_path, quarantine_dir=qdir, confirm_retire=True)
    assert result["status"] == "completed" and result["changed"] is True
    after = _counts(db_path)
    assert after["legacy_present"] is False and after["legacy_rows"] == 0
    assert after["v2_rows"] == 2
    with closing(init_production_db(db_path)) as conn:
        assert conn.execute("SELECT v FROM other_data WHERE k='keep'").fetchone()[0] == "me"
    # Quarantine snapshot validates and still holds the legacy rows.
    snapshot = Path(result["quarantine_dir"]) / "snapshot.db"
    report = bv.validate_snapshot(snapshot, probe_table="l1_cache")
    assert report["ok"] is True and report["probe_rows"] == 3
    # Second retire is a no-op and creates no new transaction.
    again = lr.retire(db_path, quarantine_dir=qdir, confirm_retire=True)
    assert again["status"] == "already_retired" and again["changed"] is False
    assert len(list(qdir.iterdir())) == 1
    # Restore round-trips.
    restored = lr.restore(db_path, qdir, result["txid"], confirm_restore=True)
    assert restored["status"] == "restored"
    final = _counts(db_path)
    assert final["legacy_present"] is True and final["legacy_rows"] == 3
    assert final["v2_rows"] == 2


def test_restore_refuses_without_confirmation(db_path, qdir):
    result = lr.retire(db_path, quarantine_dir=qdir, confirm_retire=True)
    with pytest.raises(lr.L1RetirementError, match="confirm_restore=True"):
        lr.restore(db_path, qdir, result["txid"])
    assert _counts(db_path)["legacy_present"] is False


def test_restore_refuses_after_post_retirement_writes(db_path, qdir):
    result = lr.retire(db_path, quarantine_dir=qdir, confirm_retire=True)
    with closing(init_production_db(db_path)) as conn:
        conn.execute(
            "INSERT INTO l1_cache_v2 (input_hash, embedding, response_json, created_at, embedder_id)"
            " VALUES ('late', ?, '{}', 3000.0, 'fallback-sha256-v1')", (b"\x00" * 16,))
        conn.commit()
    with pytest.raises(lr.L1RetirementError, match="changed since retirement"):
        lr.restore(db_path, qdir, result["txid"], confirm_restore=True)
    assert _counts(db_path)["legacy_present"] is False


@pytest.mark.skipif(
    os.geteuid() == 0,
    reason="root can write through mode 0444, so chmod alone cannot simulate an unwritable WAL",
)
def test_restore_refuses_with_uncheckpointed_wal(db_path, qdir):
    result = lr.retire(db_path, quarantine_dir=qdir, confirm_retire=True)
    wal = Path(str(db_path) + "-wal")
    wal.write_bytes(b"x" * 64)  # uncheckpointed content checkpoint cannot clear
    wal.chmod(0o444)
    try:
        with pytest.raises(lr.L1RetirementError, match="uncheckpointed WAL"):
            lr.restore(db_path, qdir, result["txid"], confirm_restore=True)
    finally:
        wal.chmod(0o644)


def test_retire_no_legacy_table_is_noop(tmp_path):
    path = _build_db(tmp_path / "v2only.db", legacy=0)
    with closing(init_production_db(path)) as conn:
        conn.execute("DROP TABLE l1_cache")
        conn.commit()
    qdir = tmp_path / "q"
    result = lr.retire(path, quarantine_dir=qdir, confirm_retire=True)
    assert result["status"] == "already_retired" and result["changed"] is False
    assert not qdir.exists()


def test_retire_corrupt_db_refuses_unchanged(tmp_path):
    corrupt = tmp_path / "corrupt.db"
    corrupt.write_bytes(b"junk" * 64)
    before = corrupt.read_bytes()
    with pytest.raises(lr.L1RetirementError, match="unclassifiable"):
        lr.retire(corrupt, quarantine_dir=tmp_path / "q", confirm_retire=True)
    assert corrupt.read_bytes() == before


def test_classify_symlink_refused_or_skipped(tmp_path, db_path):
    link = tmp_path / "link.db"
    try:
        link.symlink_to(db_path)
    except OSError:
        pytest.skip("symlink creation unavailable on this host")
    with pytest.raises(lr.L1RetirementError, match="symlinked"):
        lr.classify(link)
