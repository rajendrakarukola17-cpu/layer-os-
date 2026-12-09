"""Backup-validation harness (evidence only — restore stays disabled).

For every inventoried Celina store: take a WAL-safe snapshot, verify
SHA-256 + PRAGMA integrity_check + probe row counts, and prove that
corrupted snapshots are detected. Nothing here restores, migrates, or
writes to any live database (snapshots are taken through read-only
connections; live contents are asserted unchanged afterwards).
"""
import hashlib
import re
import sqlite3
from pathlib import Path

import pytest

from celina_pkg import backup_validation as bv

REPO_ROOT = Path(__file__).resolve().parent.parent
PKG = REPO_ROOT / "features" / "celina" / "celina_pkg"
DB_LITERAL = re.compile(r"[A-Za-z0-9_.-]+\.db(?![A-Za-z0-9_])")
LITERAL_SOURCES = ["gear0_storage.py", "state_ops.py", "config.py", "gear0.py", "memory.py"]


def _inventoried_db_names() -> list[str]:
    names = {"approval-spends.sqlite3"}  # inventoried non-.db store
    for name in LITERAL_SOURCES:
        names |= set(DB_LITERAL.findall((PKG / name).read_text(encoding="utf-8")))
    return sorted(names)


def _make_live_db(path: Path, rows=("before",)):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE probe (v TEXT)")
    conn.executemany("INSERT INTO probe VALUES (?)", [(r,) for r in rows])
    conn.commit()
    return conn  # caller keeps it open: WAL frames stay uncheckpointed


def _rows(path: Path):
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return [r[0] for r in conn.execute("SELECT v FROM probe ORDER BY v").fetchall()]
    finally:
        conn.close()


@pytest.mark.parametrize("db_name", _inventoried_db_names())
def test_snapshot_validates_for_each_inventoried_store(tmp_path, db_name):
    live = _make_live_db(tmp_path / "live" / db_name)
    try:
        snapshot = tmp_path / "snapshots" / db_name
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        digest = bv.snapshot_database(tmp_path / "live" / db_name, snapshot)
        result = bv.validate_snapshot(snapshot, expected_sha256=digest)
        assert result["ok"] is True, result
        assert result["hash_match"] is True
        assert result["integrity"] == "ok"
        assert result["probe_rows"] == 1
        assert _rows(snapshot) == ["before"]
        # Live DB logically unchanged by snapshotting.
        assert _rows(tmp_path / "live" / db_name) == ["before"]
    finally:
        live.close()


@pytest.mark.parametrize("db_name", _inventoried_db_names())
def test_byte_corruption_detected_for_each_store(tmp_path, db_name):
    live = _make_live_db(tmp_path / "live" / db_name)
    try:
        snapshot = tmp_path / "snapshots" / db_name
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        digest = bv.snapshot_database(tmp_path / "live" / db_name, snapshot)
        data = bytearray(snapshot.read_bytes())
        data[len(data) // 2] ^= 0xFF
        snapshot.write_bytes(bytes(data))
        result = bv.validate_snapshot(snapshot, expected_sha256=digest)
        assert result["ok"] is False, result
        assert result["hash_match"] is False
    finally:
        live.close()


def test_truncated_snapshot_detected(tmp_path):
    live = _make_live_db(tmp_path / "live" / "memory.db")
    try:
        snapshot = tmp_path / "snapshots" / "memory.db"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        digest = bv.snapshot_database(tmp_path / "live" / "memory.db", snapshot)
        data = snapshot.read_bytes()
        snapshot.write_bytes(data[: len(data) // 2])
        result = bv.validate_snapshot(snapshot, expected_sha256=digest)
        assert result["ok"] is False
        assert result["hash_match"] is False
    finally:
        live.close()


def test_wrong_expected_hash_and_missing_file_fail_closed(tmp_path):
    live = _make_live_db(tmp_path / "live" / "memory.db")
    try:
        snapshot = tmp_path / "snapshots" / "memory.db"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        bv.snapshot_database(tmp_path / "live" / "memory.db", snapshot)
        result = bv.validate_snapshot(snapshot, expected_sha256="0" * 64)
        assert result["ok"] is False and result["hash_match"] is False
        missing = bv.validate_snapshot(tmp_path / "nope.db", expected_sha256="0" * 64)
        assert missing["ok"] is False
    finally:
        live.close()


def test_snapshot_refuses_existing_destination_and_symlink_source(tmp_path):
    live = _make_live_db(tmp_path / "live" / "memory.db")
    try:
        snapshot = tmp_path / "snapshots" / "memory.db"
        snapshot.parent.mkdir(parents=True, exist_ok=True)
        bv.snapshot_database(tmp_path / "live" / "memory.db", snapshot)
        with pytest.raises(bv.BackupValidationError):
            bv.snapshot_database(tmp_path / "live" / "memory.db", snapshot)
        link = tmp_path / "link.db"
        try:
            link.symlink_to(tmp_path / "live" / "memory.db")
        except OSError:
            pytest.skip("symlink creation unavailable on this platform")
        with pytest.raises(bv.BackupValidationError):
            bv.snapshot_database(link, tmp_path / "snapshots" / "other.db")
    finally:
        live.close()
