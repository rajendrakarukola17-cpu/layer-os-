"""Operator interface tests use temporary databases and never real user data."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def _db(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE items (value TEXT)")
    conn.execute("INSERT INTO items VALUES (?)", (value,))
    conn.commit()
    return conn


def _run(home, sources, destination, *flags):
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home),
           "PYTHONPATH": str(ROOT / "features/celina"), "PYTHONDONTWRITEBYTECODE": "1"}
    args = [sys.executable, "-m", "celina_pkg.db_cutover"]
    for source in sources:
        args += ["--source-dir", str(source)]
    args += ["--destination-dir", str(destination), *flags]
    return subprocess.run(args, env=env, cwd=home, text=True, capture_output=True, timeout=30)


def _contents(path):
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT value FROM items ORDER BY rowid").fetchall()


def _legacy_receipt(source, destination):
    """Fixture representing a receipt created before cutover was disabled."""
    from celina_pkg import db_migration
    assert db_migration.copy_sqlite_database(source, destination) == "copied"
    info = destination.stat()
    record = {"version": 1, "source": str(source.absolute()),
              "destination": str(destination.absolute()), "device": info.st_dev,
              "inode": info.st_ino, "source_state": db_migration._source_state(source)}
    db_migration._receipt_path(destination).write_text(json.dumps(record), encoding="utf-8")


def test_plan_is_read_only_and_lists_explicit_sources(tmp_path):
    source, dest = tmp_path / "legacy", tmp_path / "xdg/db"
    _db(source / "context.db", "legacy").close()
    result = _run(tmp_path, [source], dest)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["mode"] == "plan" and not data["conflicts"]
    assert data["entries"] == [{"source": str(source / "context.db"),
                                 "destination": str(dest / "context.db"), "status": "ready"}]
    assert not dest.exists()
    assert _contents(source / "context.db") == [("legacy",)]


def test_apply_is_disabled_without_writer_assertion(tmp_path):
    source, dest = tmp_path / "legacy", tmp_path / "xdg/db"
    _db(source / "context.db", "legacy").close()
    result = _run(tmp_path, [source], dest, "--apply")
    assert result.returncode != 0
    assert "disabled" in result.stderr.lower()
    assert not dest.exists()


def test_plan_with_live_wal_is_advisory_and_apply_refused(tmp_path):
    source, dest = tmp_path / "legacy", tmp_path / "xdg/db"
    conn = _db(source / "context.db", "before")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("INSERT INTO items VALUES ('wal')")
        conn.commit()
        assert (source / "context.db-wal").exists()
        plan = _run(tmp_path, [source], dest)
        assert plan.returncode == 0, plan.stderr
        assert json.loads(plan.stdout)["entries"][0]["status"] == "ready"
        refused = _run(tmp_path, [source], dest, "--apply", "--writers-stopped")
        assert refused.returncode != 0 and "disabled" in refused.stderr.lower()
        assert _contents(source / "context.db") == [("before",), ("wal",)]
        assert not dest.exists()
    finally:
        conn.close()


def test_duplicate_source_basenames_block_entire_batch(tmp_path):
    old1, old2, dest = tmp_path / "old1", tmp_path / "old2", tmp_path / "new/db"
    _db(old1 / "memory.db", "legacy one").close()
    _db(old1 / "context.db", "independent").close()
    _db(old2 / "memory.db", "legacy two").close()
    result = _run(tmp_path, [old1, old2], dest)
    assert result.returncode != 0
    assert "duplicate-source-name" in json.dumps(json.loads(result.stdout))
    assert not dest.exists()
    assert _contents(old1 / "memory.db") == [("legacy one",)]
    assert _contents(old2 / "memory.db") == [("legacy two",)]


def test_existing_target_or_receipt_blocks_all_copies(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new/db"
    _db(source / "one.db", "old one").close()
    _db(source / "two.db", "old two").close()
    _db(dest / "one.db", "different").close()
    result = _run(tmp_path, [source], dest)
    assert result.returncode != 0
    assert "destination-exists" in json.dumps(json.loads(result.stdout))
    assert _contents(dest / "one.db") == [("different",)]
    assert not (dest / "two.db").exists()


def test_orphan_wal_and_journal_block_before_any_copy(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new/db"
    _db(source / "good.db", "good").close()
    (source / "lost.db-wal").write_bytes(b"unreviewed wal")
    (source / "good.db-journal").write_bytes(b"unreviewed journal")
    result = _run(tmp_path, [source], dest)
    assert result.returncode != 0
    conflicts = json.dumps(json.loads(result.stdout))
    assert "orphan-sidecar" in conflicts and "rollback-journal" in conflicts
    assert not dest.exists()


def test_symlink_source_or_destination_ancestor_is_rejected(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new/db"
    _db(source / "real.db", "value").close()
    (source / "link.db").symlink_to(source / "real.db")
    result = _run(tmp_path, [source], dest)
    assert result.returncode != 0
    assert "symlink" in (result.stdout + result.stderr).lower()
    assert not dest.exists()
    (source / "link.db").unlink()
    (tmp_path / "alias").symlink_to(tmp_path, target_is_directory=True)
    result = _run(tmp_path, [source], tmp_path / "alias/new/db")
    assert result.returncode != 0
    assert "symlink" in (result.stdout + result.stderr).lower()
    assert not dest.exists()


def test_missing_source_directory_is_an_error(tmp_path):
    dest = tmp_path / "new/db"
    result = _run(tmp_path, [tmp_path / "missing"], dest)
    assert result.returncode != 0
    assert "source directory" in (result.stdout + result.stderr).lower()
    assert not dest.exists()


def test_orphan_destination_sidecars_block_new_target(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new/db"
    _db(source / "one.db", "old").close()
    dest.mkdir(parents=True)
    (dest / "one.db-wal").write_bytes(b"unreviewed target wal")
    result = _run(tmp_path, [source], dest)
    assert result.returncode != 0
    assert "destination-sidecar" in json.dumps(json.loads(result.stdout))
    assert not (dest / "one.db").exists()
    assert (dest / "one.db-wal").read_bytes() == b"unreviewed target wal"


def test_plan_does_not_verify_sqlite_integrity_and_apply_is_disabled(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new/db"
    _db(source / "a.db", "first").close()
    (source / "b.db").write_bytes(b"not-sqlite")
    _db(source / "c.db", "third").close()
    plan = _run(tmp_path, [source], dest)
    assert plan.returncode == 0
    assert {e["status"] for e in json.loads(plan.stdout)["entries"]} == {"ready"}
    refused = _run(tmp_path, [source], dest, "--apply", "--writers-stopped")
    assert refused.returncode != 0 and "disabled" in refused.stderr.lower()
    assert not dest.exists() and (source / "b.db").read_bytes() == b"not-sqlite"


def test_stale_receipt_or_changed_legacy_is_a_conflict(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new/db"
    _db(source / "one.db", "old").close()
    _legacy_receipt(source / "one.db", dest / "one.db")
    with sqlite3.connect(source / "one.db") as conn:
        conn.execute("INSERT INTO items VALUES ('changed')")
    result = _run(tmp_path, [source], dest)
    assert result.returncode != 0
    assert "destination-exists" in json.dumps(json.loads(result.stdout))
    assert _contents(dest / "one.db") == [("old",)]
    assert _contents(source / "one.db") == [("old",), ("changed",)]


def test_apply_refuses_even_an_empty_inventory(tmp_path):
    source, dest = tmp_path / "empty", tmp_path / "new/db"
    source.mkdir()
    plan = _run(tmp_path, [source], dest)
    assert plan.returncode == 0 and json.loads(plan.stdout)["entries"] == []
    result = _run(tmp_path, [source], dest, "--apply", "--writers-stopped")
    assert result.returncode != 0 and "disabled" in result.stderr.lower()
    assert not dest.exists()


def test_nonregular_source_sidecar_blocks_read_only_plan(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new/db"
    _db(source / "one.db", "old").close()
    os.mkfifo(source / "one.db-wal")
    result = _run(tmp_path, [source], dest)
    assert result.returncode != 0
    assert "nonfile-sidecar" in json.dumps(json.loads(result.stdout))
    assert not dest.exists()


def test_explicit_mapping_plans_two_memory_databases_as_distinct_targets(tmp_path):
    old1, old2, dest = tmp_path / "old1", tmp_path / "old2", tmp_path / "new/db"
    _db(old1 / "memory.db", "primary").close()
    _db(old2 / "memory.db", "gear zero").close()
    flags = ("--map-name", str(old2 / "memory.db"), "gear0-memory.db")
    plan = _run(tmp_path, [old1, old2], dest, *flags)
    assert plan.returncode == 0, plan.stderr
    entries = json.loads(plan.stdout)["entries"]
    assert {(e["source"], e["destination"]) for e in entries} == {
        (str(old1 / "memory.db"), str(dest / "memory.db")),
        (str(old2 / "memory.db"), str(dest / "gear0-memory.db")),
    }
    assert not dest.exists()
    apply = _run(tmp_path, [old1, old2], dest, *flags, "--apply", "--writers-stopped")
    assert apply.returncode != 0 and "disabled" in apply.stderr.lower()
    assert not dest.exists()
    assert _contents(old1 / "memory.db") == [("primary",)]
    assert _contents(old2 / "memory.db") == [("gear zero",)]


def test_explicit_mapping_cannot_collide_with_existing_source_target(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new"
    _db(source / "one.db", "one").close()
    _db(source / "two.db", "two").close()
    result = _run(tmp_path, [source], dest, "--map-name", str(source / "one.db"), "two.db")
    assert result.returncode != 0
    assert "duplicate-source-name" in result.stdout
    assert not dest.exists()


import pytest

@pytest.mark.parametrize("target", ["../escape.db", "/tmp/escape.db", "name", ".db", "sub/name.db", "name.db-wal"])
def test_explicit_mapping_rejects_unsafe_destination_names(tmp_path, target):
    source, dest = tmp_path / "old", tmp_path / "new"
    _db(source / "one.db", "one").close()
    result = _run(tmp_path, [source], dest, "--map-name", str(source / "one.db"), target)
    assert result.returncode != 0
    assert not dest.exists()


def test_explicit_mapping_rejects_uninventoried_or_duplicate_source(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new"
    _db(source / "one.db", "one").close()
    for flags in (("--map-name", str(source / "missing.db"), "new.db"),
                  ("--map-name", str(source / "one.db"), "first.db",
                   "--map-name", str(source / "one.db"), "second.db")):
        result = _run(tmp_path, [source], dest, *flags)
        assert result.returncode != 0
        assert not dest.exists()


def test_plan_can_recognize_legacy_receipt_but_apply_stays_disabled(tmp_path):
    source, dest = tmp_path / "old", tmp_path / "new"
    _db(source / "one.db", "old").close()
    _legacy_receipt(source / "one.db", dest / "one.db")
    plan = _run(tmp_path, [source], dest)
    assert plan.returncode == 0, plan.stderr
    assert json.loads(plan.stdout)["entries"][0]["status"] == "already-completed"
    refused = _run(tmp_path, [source], dest, "--apply", "--writers-stopped")
    assert refused.returncode != 0 and "disabled" in refused.stderr.lower()
    assert _contents(source / "one.db") == _contents(dest / "one.db") == [("old",)]
