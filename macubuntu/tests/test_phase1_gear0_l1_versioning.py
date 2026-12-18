"""L1 cache vectors must be versioned by embedder; legacy rows never compared.

Plan: PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md option A (quarantine + fresh
versioned table). New writes/lookups use only the current embedder's rows;
pre-existing unversioned rows stay untouched and are ignored (cache miss),
never deleted or migrated here. Disposable tmp DBs only.
"""
import hashlib
import json
import sqlite3
import sys
import time
import types

import pytest

try:  # config.py (protected) imports POSIX-only modules at import time.
    import fcntl  # noqa: F401
except ModuleNotFoundError:  # Windows-only test shim; inert on Linux.
    _fcntl_stub = types.ModuleType("fcntl")
    _fcntl_stub.LOCK_EX, _fcntl_stub.LOCK_UN = 2, 8
    _fcntl_stub.LOCK_SH, _fcntl_stub.LOCK_NB = 1, 4
    _fcntl_stub.flock = lambda *a, **k: (_ for _ in ()).throw(NotImplementedError("shim"))
    sys.modules["fcntl"] = _fcntl_stub
    _pwd_stub = types.ModuleType("pwd")
    _pwd_stub.getpwnam = lambda name: (_ for _ in ()).throw(KeyError(name))
    _pwd_stub.getpwuid = lambda uid: (_ for _ in ()).throw(KeyError(uid))
    sys.modules["pwd"] = _pwd_stub
    import os as _os

    if not hasattr(_os, "getuid"):
        _os.getuid = lambda: 0
        _os.geteuid = lambda: 0

from celina_pkg import config, gear0  # noqa: E402


@pytest.fixture(autouse=True)
def _enable_l1(monkeypatch):
    """L1 is opt-in; these tests exercise the enabled path."""
    monkeypatch.setattr(config, "L1_RESPONSE_CACHE_ENABLED", True)


def _legacy_row(db, text="how do I reset my password", response="legacy answer"):
    conn = sqlite3.connect(str(db))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS l1_cache (id INTEGER PRIMARY KEY AUTOINCREMENT,"
        " input_hash TEXT NOT NULL, embedding BLOB NOT NULL, response_json TEXT NOT NULL,"
        " created_at REAL NOT NULL)"
    )
    vec = gear0.embed(text)
    blob = vec.astype("float32").tobytes()
    conn.execute(
        "INSERT INTO l1_cache (input_hash, embedding, response_json, created_at)"
        " VALUES (?, ?, ?, ?)",
        (hashlib.sha256(text.strip().lower().encode()).hexdigest(), blob,
         json.dumps({"content": response}), time.time()),
    )
    conn.commit()
    conn.close()


def test_store_lookup_roundtrip_uses_current_embedder(tmp_path):
    db = tmp_path / "l0.db"
    gear0.cache_store("how do I reset my password", "Use Settings.", db_path=db)
    hit = gear0.cache_lookup("how can I reset my password", db_path=db)
    assert hit is not None and hit.content == "Use Settings."
    conn = sqlite3.connect(str(db))
    rows = conn.execute("SELECT embedder_id FROM l1_cache_v2").fetchall()
    conn.close()
    assert rows == [(gear0.EMBEDDER_ID,)]


def test_legacy_unversioned_rows_are_ignored_and_untouched(tmp_path):
    db = tmp_path / "l0.db"
    _legacy_row(db)
    assert gear0.cache_lookup("how can I reset my password", db_path=db) is None
    conn = sqlite3.connect(str(db))
    legacy = conn.execute("SELECT response_json FROM l1_cache").fetchall()
    conn.close()
    assert legacy == [(json.dumps({"content": "legacy answer"}),)]


def test_rows_with_other_embedder_id_are_ignored(tmp_path):
    db = tmp_path / "l0.db"
    gear0.cache_store("how do I reset my password", "current answer", db_path=db)
    conn = sqlite3.connect(str(db))
    conn.execute("UPDATE l1_cache_v2 SET embedder_id = 'onnx-hash-legacy'")
    conn.commit()
    conn.close()
    assert gear0.cache_lookup("how can I reset my password", db_path=db) is None


def test_corrupt_v2_blob_is_skipped_not_raised(tmp_path):
    db = tmp_path / "l0.db"
    gear0.cache_store("how do I reset my password", "Use Settings.", db_path=db)
    conn = sqlite3.connect(str(db))
    conn.execute("UPDATE l1_cache_v2 SET embedding = X'DEADBEEF'")
    conn.commit()
    conn.close()
    assert gear0.cache_lookup("how can I reset my password", db_path=db) is None


def test_store_does_not_create_legacy_table(tmp_path):
    db = tmp_path / "l0.db"
    gear0.cache_store("hello world", "hi", db_path=db)
    conn = sqlite3.connect(str(db))
    tables = {r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    conn.close()
    assert "l1_cache_v2" in tables
    assert "l1_cache" not in tables
    assert gear0.EMBEDDER_ID == "fallback-sha256-v1"
