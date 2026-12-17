"""Regression tests for packed-vector ranking across NumPy and stdlib paths."""

from __future__ import annotations

import array
import struct

from celina_pkg import embeddings


def test_rank_vector_blobs_orders_f16_and_f32_candidates() -> None:
    query = [1.0, 0.0]
    candidates = [
        ("negative", embeddings.pack_vector([-1.0, 0.0], 2)),
        ("close", embeddings.pack_vector([0.9, 0.1], 2)),
        ("exact-f32", b"CF32" + struct.pack("<2f", 1.0, 0.0)),
        ("bad-magic", b"NOPE" + b"\0" * 4),
        ("wrong-dim", embeddings.pack_vector([1.0, 0.0, 0.0], 3)),
    ]

    ranked = embeddings.rank_vector_blobs(query, candidates, top_k=3, min_sim=0.0)

    assert [key for key, _score in ranked] == ["exact-f32", "close"]
    assert ranked[0][1] == 1.0
    assert ranked[1][1] > 0.99


def test_numpy_and_stdlib_ranking_paths_match(monkeypatch) -> None:
    candidates = [
        ("a", embeddings.pack_vector([0.7, 0.3, 0.1], 3)),
        ("b", embeddings.pack_vector([0.1, 0.7, 0.2], 3)),
        ("c", b"CF32" + struct.pack("<3f", 0.0, 0.0, 1.0)),
    ]
    query = [0.7, 0.3, 0.1]
    numpy_path = embeddings.rank_vector_blobs(query, candidates, top_k=3, min_sim=-1.0)

    monkeypatch.setattr(embeddings, "_np", None)
    stdlib_path = embeddings.rank_vector_blobs(query, candidates, top_k=3, min_sim=-1.0)

    assert [key for key, _score in numpy_path] == [key for key, _score in stdlib_path]
    for (_key_a, score_a), (_key_b, score_b) in zip(numpy_path, stdlib_path, strict=True):
        assert abs(score_a - score_b) < 0.002


def test_rank_vector_blobs_empty_and_top_k_floor() -> None:
    assert embeddings.rank_vector_blobs([], [("a", b"CF32" + b"\0" * 4)]) == []
    assert embeddings.rank_vector_blobs([1.0], [], top_k=0) == []


def test_embedding_microcache_uses_compact_float32_storage() -> None:
    engine = embeddings.EmbeddingEngine(embed_fn=lambda _texts: [[0.25] * 256])

    first = engine.embed_one("same prompt")
    second = engine.embed_one("same prompt")

    assert first == second
    stored = engine._one_cache["same prompt"][1]
    assert isinstance(stored, array.array)
    assert stored.typecode == "f"
    assert len(stored) == 256
