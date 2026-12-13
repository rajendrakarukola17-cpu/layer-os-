"""Adversarial table-identifier tests for SQLite query construction.

SQLite cannot bind identifiers, so these modules validate a name against a
strict grammar and the live schema before quoting it.
"""

from __future__ import annotations

import sqlite3

import pytest

from celina_pkg import backup_validation as bv
from celina_pkg import l1_retirement as l1

PAYLOADS = [
    'probe"; DROP TABLE probe; --',
    'probe" --',
    '"; SELECT 1; --',
    "probe' OR '1'='1",
    "probe; DROP TABLE probe",
    'probe" UNION SELECT 1 --',
    "",
    "probe table",
    "probe\x00",
    "a" * 129,
]


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "store.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE probe (value TEXT)")
    conn.execute("INSERT INTO probe VALUES ('kept')")
    conn.execute("CREATE TABLE l1_cache_v2 (embedder_id TEXT)")
    conn.execute('CREATE TABLE "weird-table name" (value TEXT)')
    conn.execute('INSERT INTO "weird-table name" VALUES (\'odd\')')
    conn.execute('CREATE TABLE "a""b" (value TEXT)')
    conn.execute('INSERT INTO "a""b" VALUES (\'quoted\')')
    conn.commit()
    conn.close()
    return path


@pytest.mark.parametrize("payload", PAYLOADS)
def test_probe_values_rejects_unsafe_identifiers(db, payload) -> None:
    with pytest.raises(bv.BackupValidationError):
        bv._probe_values(db, payload)
    conn = sqlite3.connect(db)
    assert conn.execute("SELECT COUNT(*) FROM probe").fetchone()[0] == 1
    conn.close()


@pytest.mark.parametrize("payload", PAYLOADS)
def test_validate_snapshot_rejects_unsafe_probe_table(db, payload) -> None:
    with pytest.raises(bv.BackupValidationError):
        bv.validate_snapshot(db, probe_table=payload)


def test_validate_snapshot_accepts_real_table(db) -> None:
    report = bv.validate_snapshot(db, probe_table="probe")
    assert report["ok"] is True
    assert report["probe_rows"] == 1


def test_probe_values_accepts_real_table(db) -> None:
    assert bv._probe_values(db, "probe") == {"kept"}


@pytest.mark.parametrize("payload", PAYLOADS)
def test_l1_count_rejects_unsafe_identifiers(db, payload) -> None:
    conn = sqlite3.connect(db)
    with pytest.raises(ValueError):
        l1._count(conn, payload)
    conn.close()


def test_l1_count_accepts_schema_table(db) -> None:
    conn = sqlite3.connect(db)
    assert l1._count(conn, "l1_cache_v2") == 0
    conn.close()


@pytest.mark.parametrize(
    ("name", "expected"), [("weird-table name", {"odd"}), ('a"b', {"quoted"})]
)
def test_legitimate_odd_table_names_are_supported(db, name, expected) -> None:
    """Names that exist in the schema stay usable even with spaces or quotes."""
    assert bv._probe_values(db, name) == expected
    report = bv.validate_snapshot(db, probe_table=name)
    assert report["ok"] is True
    assert report["probe_rows"] == 1
    conn = sqlite3.connect(db)
    assert l1._count(conn, name) == 1
    conn.close()
