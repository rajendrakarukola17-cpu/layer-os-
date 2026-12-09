"""Bounded legacy receipt inspection and ordinary file-race detection."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sqlite3

import pytest

from celina_pkg import db_migration as migration


def fixture_receipt(tmp_path):
    source, destination = tmp_path / "old.db", tmp_path / "new.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE sample (value TEXT)")
        conn.execute("INSERT INTO sample VALUES ('fixture')")
    assert migration.copy_sqlite_database(source, destination) == "copied"
    info = destination.stat()
    record = {"version": 1, "source": str(source.absolute()),
              "destination": str(destination.absolute()), "device": info.st_dev,
              "inode": info.st_ino, "source_state": migration._source_state(source)}
    receipt = migration._receipt_path(destination)
    receipt.write_text(json.dumps(record), encoding="utf-8")
    assert migration._receipt_matches(source, destination)
    return source, destination, receipt, record


def test_oversize_receipt_refused_before_hashing_databases(tmp_path, monkeypatch):
    source, destination, receipt, _ = fixture_receipt(tmp_path)
    receipt.write_bytes(b"{" + b" " * 70_000 + b"}")
    def forbidden(*args, **kwargs):
        raise AssertionError("oversize receipt must be rejected before hashing")
    monkeypatch.setattr(migration, "_source_state", forbidden)
    assert not migration._receipt_matches(source, destination)
    assert receipt.stat().st_size > 65_536


@pytest.mark.parametrize("change", ["duplicate", "boolean-version", "wrong-source", "malformed-state"])
def test_invalid_receipt_is_refused_before_source_hashing(tmp_path, monkeypatch, change):
    source, destination, receipt, record = fixture_receipt(tmp_path)
    if change == "duplicate":
        text = '{"version": 1, ' + json.dumps(record)[1:]
    else:
        if change == "boolean-version":
            record["version"] = True
        elif change == "wrong-source":
            record["source"] = str(tmp_path / "different.db")
        else:
            record["source_state"] = ["not-a-fingerprint", None]
        text = json.dumps(record)
    receipt.write_text(text, encoding="utf-8")
    def forbidden(*args, **kwargs):
        raise AssertionError("invalid receipt must be rejected before hashing")
    monkeypatch.setattr(migration, "_source_state", forbidden)
    assert not migration._receipt_matches(source, destination)
    assert receipt.read_text(encoding="utf-8") == text


def test_receipt_symlink_swap_at_open_is_refused(tmp_path, monkeypatch):
    source, destination, receipt, _ = fixture_receipt(tmp_path)
    external = tmp_path / "operator-kept-copy"
    external.write_bytes(receipt.read_bytes())
    old_open = os.open
    old_read = Path.read_text
    swapped = False
    def replace():
        nonlocal swapped
        if not swapped:
            receipt.rename(tmp_path / "operator-kept-receipt")
            receipt.symlink_to(external)
            swapped = True
    def guarded_open(path, flags, *args, **kwargs):
        if Path(path) == receipt:
            replace()
        return old_open(path, flags, *args, **kwargs)
    def guarded_read(path, *args, **kwargs):
        if path == receipt:
            replace()
        return old_read(path, *args, **kwargs)
    monkeypatch.setattr(os, "open", guarded_open)
    monkeypatch.setattr(Path, "read_text", guarded_read)
    assert not migration._receipt_matches(source, destination)
    assert swapped and receipt.is_symlink()
    assert external.read_bytes() == (tmp_path / "operator-kept-receipt").read_bytes()


def test_source_symlink_swap_at_open_is_refused(tmp_path, monkeypatch):
    source, destination, _, _ = fixture_receipt(tmp_path)
    external = tmp_path / "outside-copy.db"
    external.write_bytes(source.read_bytes())
    old_stat = Path.stat
    old_open = os.open
    swapped = False
    def replace():
        nonlocal swapped
        if not swapped:
            source.rename(tmp_path / "operator-kept-source.db")
            source.symlink_to(external)
            swapped = True
    def guarded_stat(path, *args, **kwargs):
        value = old_stat(path, *args, **kwargs)
        if path == source and kwargs.get("follow_symlinks", True):
            replace()
        return value
    def guarded_open(path, flags, *args, **kwargs):
        if Path(path) == source:
            replace()
        return old_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(Path, "stat", guarded_stat)
    monkeypatch.setattr(os, "open", guarded_open)
    assert not migration._receipt_matches(source, destination)
    assert swapped and source.is_symlink()
    assert external.read_bytes() == (tmp_path / "operator-kept-source.db").read_bytes()


def test_valid_legacy_receipt_remains_supported(tmp_path):
    source, destination, _, _ = fixture_receipt(tmp_path)
    assert migration.resolve_database_path(source, destination) == destination


@pytest.mark.parametrize("changed", ["source", "receipt", "destination"])
def test_file_changed_after_hash_started_is_refused(tmp_path, monkeypatch, changed):
    source, destination, receipt, _ = fixture_receipt(tmp_path)
    target = {"source": source, "receipt": receipt, "destination": destination}[changed]
    real_hash = migration.hashlib.file_digest
    modified = False
    def hash_then_change(*args, **kwargs):
        nonlocal modified
        digest = real_hash(*args, **kwargs)
        if not modified:
            if changed == "receipt":
                old = target.read_bytes()
                target.rename(tmp_path / "retained-old-receipt")
                target.write_bytes(old)
            else:
                with target.open("ab") as stream:
                    stream.write(b"fixture change")
            modified = True
        return digest
    monkeypatch.setattr(migration.hashlib, "file_digest", hash_then_change)
    assert not migration._receipt_matches(source, destination)
    assert modified and target.exists()


def test_legacy_receipt_does_not_authenticate_prior_in_place_destination_changes(tmp_path):
    source, destination, _, _ = fixture_receipt(tmp_path)
    # V1 receipts record destination identity, not destination contents.
    with destination.open("ab") as stream:
        stream.write(b"changed after prior cutover")
    assert migration._receipt_matches(source, destination)
    assert migration.resolve_database_path(source, destination) == destination


def test_deeply_nested_receipt_is_refused_without_exposing_content(tmp_path):
    source, destination, receipt, _ = fixture_receipt(tmp_path)
    data = b"[" * 2000 + b"0" + b"]" * 2000
    receipt.write_bytes(data)
    assert not migration._receipt_matches(source, destination)
    with pytest.raises(PermissionError, match="cutover"):
        migration.resolve_database_path(source, destination)
    assert receipt.read_bytes() == data


def test_planner_reports_oversize_receipt_as_conflict_without_contents(tmp_path):
    from celina_pkg.db_cutover import plan
    old_dir, new_dir = tmp_path / "old", tmp_path / "new"
    old_dir.mkdir()
    new_dir.mkdir()
    source, destination = old_dir / "memory.db", new_dir / "memory.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE sample (value TEXT)")
    with sqlite3.connect(destination) as conn:
        conn.execute("CREATE TABLE sample (value TEXT)")
    receipt = migration._receipt_path(destination)
    receipt.write_bytes(b"x" * 70_000)
    report = plan([old_dir], new_dir)
    assert report["conflicts"][0]["kind"] == "destination-exists"
    assert report["entries"][0]["status"] == "conflict"
    assert "x" * 10 not in json.dumps(report)
    assert receipt.stat().st_size == 70_000


def test_v1_receipt_with_existing_source_wal_remains_supported(tmp_path):
    source, destination = tmp_path / "source.db", tmp_path / "destination.db"
    conn = sqlite3.connect(source)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA wal_autocheckpoint=0")
        conn.execute("CREATE TABLE sample (value TEXT)")
        conn.execute("INSERT INTO sample VALUES ('live-wal fixture')")
        conn.commit()
        assert source.with_name(source.name + "-wal").exists()
        assert migration.copy_sqlite_database(source, destination) == "copied"
        info = destination.stat()
        record = {"version": 1, "source": str(source.absolute()),
                  "destination": str(destination.absolute()), "device": info.st_dev,
                  "inode": info.st_ino, "source_state": migration._source_state(source)}
        receipt = migration._receipt_path(destination)
        receipt.write_text(json.dumps(record), encoding="utf-8")
        assert record["source_state"][1] is not None
        assert migration.resolve_database_path(source, destination) == destination
    finally:
        conn.close()
