"""Phase 1 semantic-memory tests. All databases are disposable fixtures."""

from __future__ import annotations

import sqlite3
import sys
import types

import pytest

from celina_pkg import gear0_memory as memory


@pytest.fixture
def memory_db(tmp_path, monkeypatch):
    path = tmp_path / "semantic_memory.db"
    monkeypatch.setattr(memory, "_MEMORY_DB_PATH", path)
    # Exercise the deterministic offline backend, not a real model or download.
    monkeypatch.setitem(sys.modules, "sentence_transformers", None)
    return path


def test_signed_vectors_store_and_find_identical_content(memory_db):
    text = "hello Celina remember this task"
    assert memory.memory_store(text).startswith("Stored:")
    results = memory.memory_search(text)
    assert results and results[0]["content"] == text
    assert results[0]["similarity"] > 0.99


def test_note_reports_index_failure_without_losing_saved_note(memory_db, monkeypatch):
    monkeypatch.setattr(
        memory, "memory_store", lambda *a, **kw: "Failed to store memory: simulated"
    )
    result = memory.memory_note_add("title", "note content")
    assert "saved" in result.lower() and "index" in result.lower()
    with sqlite3.connect(memory_db) as conn:
        assert conn.execute("SELECT title, content FROM notes").fetchall() == [
            ("title", "note content")
        ]


def test_incompatible_vector_backend_is_never_compared(memory_db, monkeypatch):
    monkeypatch.setattr(memory, "_embed_with_backend", lambda text: ([0.5, -0.5], "backend-a"))
    assert memory.memory_store("first").startswith("Stored:")
    monkeypatch.setattr(memory, "_embed_with_backend", lambda text: ([0.5, -0.5], "backend-b"))
    assert memory.memory_search("first") == []
    monkeypatch.setattr(memory, "_embed_with_backend", lambda text: ([0.5, -0.5], "backend-a"))
    assert memory.memory_search("first")[0]["content"] == "first"


def test_legacy_unmarked_and_corrupt_vectors_not_deleted_or_compared(memory_db, monkeypatch):
    monkeypatch.setattr(memory, "_embed_with_backend", lambda text: ([1.0, 0.0], "backend-a"))
    conn = memory._get_conn()
    conn.execute(
        "INSERT INTO memory_vectors (content_hash, content, embedding) VALUES (?, ?, ?)",
        ("old", "legacy", b"\x7f\x00"),
    )
    conn.execute(
        "INSERT INTO memory_vectors (content_hash, content, embedding) VALUES (?, ?, ?)",
        ("bad", "bad", b"CGV1\x00"),
    )
    conn.commit()
    conn.close()
    assert memory.memory_store("valid").startswith("Stored:")
    assert [x["content"] for x in memory.memory_search("valid")] == ["valid"]
    assert memory.memory_summary()["legacy_or_invalid_vectors"] == 2
    with sqlite3.connect(memory_db) as conn:
        assert conn.execute(
            "SELECT content, embedding FROM memory_vectors WHERE content='legacy'"
        ).fetchone() == ("legacy", b"\x7f\x00")
        assert conn.execute("SELECT COUNT(*) FROM memory_vectors").fetchone()[0] == 3


def test_duplicate_legacy_row_reports_manual_reindex(memory_db):
    text = "previously stored"
    import hashlib

    conn = memory._get_conn()
    conn.execute(
        "INSERT INTO memory_vectors (content_hash, content, embedding) VALUES (?, ?, ?)",
        (hashlib.sha256(text.encode()).hexdigest()[:16], text, b"\x01\x02"),
    )
    conn.commit()
    conn.close()
    message = memory.memory_store(text).lower()
    assert "already" in message and ("legacy" in message or "reindex" in message)
    with sqlite3.connect(memory_db) as conn:
        assert conn.execute("SELECT embedding FROM memory_vectors").fetchone()[0] == b"\x01\x02"


def test_no_unpinned_model_download(memory_db, monkeypatch):
    calls = []

    class FakeSentenceTransformer:
        def __init__(self, *args, **kwargs):
            calls.append(kwargs)
            raise FileNotFoundError("model not cached")

    monkeypatch.setitem(
        sys.modules,
        "sentence_transformers",
        types.SimpleNamespace(SentenceTransformer=FakeSentenceTransformer),
    )
    assert memory.memory_store("no automatic download").startswith("Stored:")
    assert calls and calls[0].get("local_files_only") is True


def test_nan_embedding_rejected_without_storing(memory_db, monkeypatch):
    monkeypatch.setattr(
        memory, "_embed_with_backend", lambda text: ([float("nan"), 1.0], "backend-a")
    )
    assert memory.memory_store("bad vector").startswith("Failed to store memory:")
    with sqlite3.connect(memory_db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM memory_vectors").fetchone()[0] == 0


def test_malformed_metadata_skips_one_row_not_all(memory_db, monkeypatch):
    monkeypatch.setattr(memory, "_embed_with_backend", lambda text: ([1.0, 0.0], "backend-a"))
    assert memory.memory_store("good").startswith("Stored:")
    assert memory.memory_store("invalid-meta").startswith("Stored:")
    with sqlite3.connect(memory_db) as conn:
        conn.execute("UPDATE memory_vectors SET metadata='not json' WHERE content='invalid-meta'")
        conn.commit()
    assert [r["content"] for r in memory.memory_search("good")] == ["good"]


def test_duplicate_different_backend_is_reported_and_preserved(memory_db, monkeypatch):
    monkeypatch.setattr(memory, "_embed_with_backend", lambda text: ([1.0, 0.0], "backend-a"))
    assert memory.memory_store("same text").startswith("Stored:")
    with sqlite3.connect(memory_db) as conn:
        before = conn.execute("SELECT embedding FROM memory_vectors").fetchone()[0]
    monkeypatch.setattr(memory, "_embed_with_backend", lambda text: ([1.0, 0.0], "backend-b"))
    assert "reindex review" in memory.memory_store("same text")
    with sqlite3.connect(memory_db) as conn:
        assert conn.execute("SELECT embedding FROM memory_vectors").fetchone()[0] == before


def test_note_exception_after_save_is_reported_as_index_failure(memory_db, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("index unavailable")

    monkeypatch.setattr(memory, "memory_store", fail)
    result = memory.memory_note_add("important", "preserve this")
    assert "Note saved" in result and "indexing incomplete" in result
    with sqlite3.connect(memory_db) as conn:
        assert conn.execute("SELECT title, content FROM notes").fetchone() == (
            "important",
            "preserve this",
        )


def test_local_model_identity_requires_revision(memory_db, monkeypatch):
    class FakeModel:
        def __init__(self, model, *, local_files_only):
            assert local_files_only is True

        def __getitem__(self, index):
            return types.SimpleNamespace(
                auto_model=types.SimpleNamespace(config=types.SimpleNamespace(_commit_hash=None))
            )

        def encode(self, text):
            pytest.fail("model without known revision must not be used")

    monkeypatch.setitem(
        sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeModel)
    )
    _, backend = memory._embed_with_backend("example")
    assert backend == memory._HASH_BACKEND


def test_local_model_revision_is_tagged(memory_db, monkeypatch):
    class FakeModel:
        def __init__(self, model, *, local_files_only):
            assert local_files_only is True

        def __getitem__(self, index):
            return types.SimpleNamespace(
                auto_model=types.SimpleNamespace(
                    config=types.SimpleNamespace(_commit_hash="a" * 40)
                )
            )

        def encode(self, text):
            return types.SimpleNamespace(tolist=lambda: [0.5, -0.5])

    monkeypatch.setitem(
        sys.modules, "sentence_transformers", types.SimpleNamespace(SentenceTransformer=FakeModel)
    )
    vector, backend = memory._embed_with_backend("example")
    assert vector == [0.5, -0.5]
    assert backend.endswith("@" + "a" * 40)
    assert memory.memory_store("example").startswith("Stored:")
    assert memory.memory_search("example")[0]["content"] == "example"
