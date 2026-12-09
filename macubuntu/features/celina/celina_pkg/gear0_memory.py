"""Celina AI (Celly) - Gear 0 local semantic memory.

Embeddings are stored in SQLite and compared locally. Tagged vectors are only
compared within the same backend and model revision; untagged legacy vectors
are preserved but skipped until an explicitly reviewed reindex. A cached
sentence-transformer requires a known revision, and is never downloaded here.
The optional sqlite-vec package is detected but not used by this module.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import re
import sqlite3
import struct
from contextlib import closing
from pathlib import Path
from typing import Any

try:
    # Presence of the optional package, not proof that an extension is loaded.
    _HAS_SQLITE_VEC = importlib.util.find_spec("sqlite_vec") is not None
except (ImportError, ValueError):
    _HAS_SQLITE_VEC = False

try:
    import numpy as np  # type: ignore

    _HAS_NUMPY = True
except Exception:
    _HAS_NUMPY = False


_MEMORY_DB_PATH = Path.home() / ".celina" / "storage" / "shared" / "semantic_memory.db"


def _get_conn() -> sqlite3.Connection:
    _MEMORY_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(_MEMORY_DB_PATH))
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=3000")
    conn.execute("PRAGMA synchronous=NORMAL")

    # Schema comes from the migration registry (PRAGMA user_version).
    from .schema_migrations import migrate

    migrate(conn, "gear0_memory")

    conn.commit()
    return conn


_VECTOR_MAGIC = b"CGV1"
_MAX_VECTOR_DIM = 4096
_HASH_BACKEND = "hash-sha256-384-v1"
_SENTENCE_MODEL = "all-MiniLM-L6-v2"


def _embed_with_backend(text: str) -> tuple[list[float], str]:
    """Return an embedding and its model identity without downloading models.

    A cached sentence-transformer is used only when it exposes an immutable
    revision; otherwise deterministic offline hashing is used. The revision is
    a compatibility identifier, not an authenticity check of the local files.
    """
    try:
        from sentence_transformers import SentenceTransformer  # type: ignore

        model = SentenceTransformer(_SENTENCE_MODEL, local_files_only=True)
        revision = getattr(
            getattr(getattr(model[0], "auto_model", None), "config", None), "_commit_hash", None
        )
        if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-fA-F]{40}", revision):
            raise ValueError("cached embedding model has no immutable revision")
        values = [float(value) for value in model.encode(text).tolist()]
        return values, f"sentence-transformers:{_SENTENCE_MODEL}@{revision.lower()}"
    except Exception:
        pass

    # Preserve the existing deterministic fallback algorithm and identify it
    # separately from model-backed embeddings. No network or ML dependency.
    dims = 384
    vec = [0.0] * dims
    for word in text.lower().split():
        h = int(hashlib.sha256(word.encode()).hexdigest(), 16)
        for i in range(dims):
            bit = (h >> i) & 1
            vec[i] += 1.0 if bit else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec], _HASH_BACKEND


def _embed_text(text: str) -> list[float]:
    """Compatibility wrapper for callers that only need the embedding."""
    return _embed_with_backend(text)[0]


def _pack_embedding(values: list[float], backend: str) -> bytes:
    """Versioned signed float32 vector with its embedding-space identity."""
    label = backend.encode("utf-8")
    if not label or len(label) > 1024 or not 0 < len(values) <= _MAX_VECTOR_DIM:
        raise ValueError("invalid embedding identity or dimensions")
    if not all(math.isfinite(value) for value in values):
        raise ValueError("embedding contains a non-finite value")
    return (
        _VECTOR_MAGIC
        + struct.pack("<HH", len(label), len(values))
        + label
        + struct.pack(f"<{len(values)}f", *values)
    )


def _unpack_embedding(blob: bytes) -> tuple[list[float], str] | None:
    """Decode tagged vectors; preserve but do not compare unknown old blobs."""
    if not isinstance(blob, bytes) or not blob.startswith(_VECTOR_MAGIC) or len(blob) < 8:
        return None
    label_len, dims = struct.unpack_from("<HH", blob, 4)
    if not 0 < label_len <= 1024 or not 0 < dims <= _MAX_VECTOR_DIM:
        return None
    if len(blob) != 8 + label_len + dims * 4:
        return None
    try:
        label = blob[8 : 8 + label_len].decode("utf-8")
        values = list(struct.unpack_from(f"<{dims}f", blob, 8 + label_len))
    except (UnicodeDecodeError, struct.error):
        return None
    if not label or not all(math.isfinite(value) for value in values):
        return None
    return values, label


def _cosine_sim(a: list[float], b: list[float]) -> float:
    if _HAS_NUMPY:
        va = np.array(a)
        vb = np.array(b)
        return float(np.dot(va, vb) / (np.linalg.norm(va) * np.linalg.norm(vb) + 1e-12))
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb + 1e-12)


def memory_store(content: str, metadata: dict[str, Any] | None = None) -> str:
    """Store a text snippet with its embedding for semantic search."""
    try:
        with closing(_get_conn()) as conn:
            content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]
            existing = conn.execute(
                "SELECT id, embedding FROM memory_vectors WHERE content_hash = ?",
                (content_hash,),
            ).fetchone()
            if existing:
                decoded = _unpack_embedding(existing[1])
                if decoded is None:
                    return f"Already stored (id={existing[0]}); legacy vector requires manual reindex review."
                values, stored_backend = decoded
                current_values, current_backend = _embed_with_backend(content)
                if stored_backend != current_backend or len(values) != len(current_values):
                    return f"Already stored (id={existing[0]}); embedding backend changed; manual reindex review required."
                return f"Already stored (id={existing[0]})."

            embedding, backend = _embed_with_backend(content)
            embedding_blob = _pack_embedding(embedding, backend)
            conn.execute(
                "INSERT INTO memory_vectors (content_hash, content, embedding, metadata) VALUES (?, ?, ?, ?)",
                (content_hash, content, embedding_blob, json.dumps(metadata or {})),
            )
            conn.commit()
        return f"Stored: {content[:50]}..."
    except Exception as exc:
        return f"Failed to store memory: {exc}"


def memory_search(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """Semantic search — find stored content similar to query."""
    try:
        conn = _get_conn()
        rows = conn.execute(
            "SELECT content, embedding, metadata, created_at FROM memory_vectors",
        ).fetchall()
        conn.close()

        if not rows:
            return []

        query_emb, query_backend = _embed_with_backend(query)
        results = []
        for content, emb_blob, metadata_json, created_at in rows:
            decoded = _unpack_embedding(emb_blob)
            if decoded is None:
                continue  # Legacy/invalid blobs are preserved, not guessed or rewritten.
            emb, backend = decoded
            if backend != query_backend or len(emb) != len(query_emb):
                continue  # Never compare different models or dimensions.
            try:
                metadata = json.loads(metadata_json or "{}")
            except (TypeError, ValueError):
                continue
            sim = _cosine_sim(query_emb, emb)
            if sim > 0.3:  # Threshold
                results.append(
                    {
                        "content": content,
                        "similarity": round(sim, 3),
                        "metadata": metadata,
                        "created_at": created_at,
                    }
                )

        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:top_k]
    except Exception:
        return []


def memory_note_add(title: str, content: str, tags: list[str] | None = None) -> str:
    """Add a personal note."""
    try:
        conn = _get_conn()
        conn.execute(
            "INSERT INTO notes (title, content, tags, updated_at) VALUES (?, ?, ?, datetime('now'))",
            (title, content, json.dumps(tags or [])),
        )
        conn.commit()
        conn.close()
        # A saved note and its separate semantic index are different operations.
        try:
            index_result = memory_store(f"{title}: {content}", {"type": "note"})
        except Exception as exc:
            return f"Note saved: {title}; semantic indexing incomplete: {exc}"
        if index_result.startswith("Failed") or "reindex review" in index_result:
            return f"Note saved: {title}; semantic indexing incomplete: {index_result}"
        return f"Note saved: {title}"
    except Exception as exc:
        return f"Failed to save note: {exc}"


def memory_note_search(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """Search personal notes semantically."""
    try:
        conn = _get_conn()
        rows = conn.execute("SELECT title, content, tags, created_at FROM notes").fetchall()
        conn.close()

        if not rows:
            return []

        query_emb, query_backend = _embed_with_backend(query)
        results = []
        for title, content, tags_json, created_at in rows:
            combined = f"{title}: {content}"
            emb, backend = _embed_with_backend(combined)
            if backend != query_backend or len(emb) != len(query_emb):
                continue
            sim = _cosine_sim(query_emb, emb)
            if sim > 0.3:
                results.append(
                    {
                        "title": title,
                        "content": content[:200],
                        "tags": json.loads(tags_json or "[]"),
                        "similarity": round(sim, 3),
                        "created_at": created_at,
                    }
                )

        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:top_k]
    except Exception:
        return []


def memory_summary() -> dict[str, Any]:
    """Summary of semantic memory."""
    try:
        conn = _get_conn()
        vec_count = conn.execute("SELECT COUNT(*) FROM memory_vectors").fetchone()[0]
        note_count = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
        legacy_count = sum(
            1
            for (blob,) in conn.execute("SELECT embedding FROM memory_vectors")
            if _unpack_embedding(blob) is None
        )
        conn.close()
        return {
            "vectors": vec_count,
            "notes": note_count,
            "legacy_or_invalid_vectors": legacy_count,
            "db_path": str(_MEMORY_DB_PATH),
            "sqlite_vec_available": _HAS_SQLITE_VEC,
        }
    except Exception:
        return {}


__all__ = [
    "memory_note_add",
    "memory_note_search",
    "memory_search",
    "memory_store",
    "memory_summary",
]
