"""Optional FAISS adapter: budget math, guarded import, exact search, mmap."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from celina_pkg import faiss_backend as fb


def test_budget_scales_with_headroom() -> None:
    # 164 MiB - 64 MiB reserve = 100 MiB usable; 384 floats + 64 B overhead.
    assert fb.max_vectors_for_budget(384, 164) == 100 * 1024 * 1024 // (384 * 4 + 64)


def test_budget_is_zero_below_reserve() -> None:
    assert fb.max_vectors_for_budget(384, 64) == 0
    assert fb.max_vectors_for_budget(384, 0) == 0
    assert fb.max_vectors_for_budget(384, -10) == 0


def test_search_rejects_mismatched_ids_and_scores(monkeypatch) -> None:
    import numpy as np

    class MismatchedIndex:
        ntotal = 2

        def search(self, query, k):
            return [[0.9, 0.8]], [[1]]

    monkeypatch.setattr(fb, "FAISS_AVAILABLE", True)
    monkeypatch.setattr(fb, "faiss", SimpleNamespace(IndexFlatIP=lambda _dim: MismatchedIndex()))
    monkeypatch.setattr(fb, "np", np)
    index = fb.FaissVectorIndex(dim=2)

    with pytest.raises(ValueError):
        index.search([1.0, 0.0], k=2)


def test_constructor_refuses_without_faiss(monkeypatch) -> None:
    monkeypatch.setattr(fb, "FAISS_AVAILABLE", False)
    with pytest.raises(RuntimeError, match="not installed"):
        fb.FaissVectorIndex()


@pytest.mark.skipif(not fb.available(), reason="optional faiss-cpu not installed")
def test_add_and_exact_search() -> None:
    import numpy as np

    rng = np.random.default_rng(7)
    vectors = rng.normal(size=(32, fb.DEFAULT_DIM)).astype("float32")
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    index = fb.FaissVectorIndex()
    assert index.add(vectors) == 32
    hits = index.search(vectors[5], k=3)
    assert hits[0][0] == 5
    assert hits[0][1] == pytest.approx(1.0, rel=1e-5)


@pytest.mark.skipif(not fb.available(), reason="optional faiss-cpu not installed")
def test_budget_refusal(monkeypatch) -> None:
    import numpy as np

    monkeypatch.setattr(fb, "max_vectors_for_budget", lambda *a, **k: 2)
    index = fb.FaissVectorIndex()
    with pytest.raises(RuntimeError, match="vector budget exceeded"):
        index.add(np.zeros((3, fb.DEFAULT_DIM), dtype="float32"))


@pytest.mark.skipif(not fb.available(), reason="optional faiss-cpu not installed")
def test_save_and_load_roundtrip(tmp_path) -> None:
    import numpy as np

    vectors = np.eye(fb.DEFAULT_DIM, dtype="float32")[:4]
    index = fb.FaissVectorIndex()
    index.add(vectors)
    path = tmp_path / "index.faiss"
    index.save(path)
    other = fb.FaissVectorIndex()
    other.load(path)
    assert len(other) == 4
    assert other.search(vectors[2], k=1)[0][0] == 2


@pytest.mark.skipif(not fb.available(), reason="optional faiss-cpu not installed")
def test_mmap_load_roundtrip(tmp_path) -> None:
    """On this FAISS version mmap works for flat indexes too; assert observed behavior."""
    import numpy as np

    vectors = np.eye(fb.DEFAULT_DIM, dtype="float32")[:4]
    index = fb.FaissVectorIndex()
    index.add(vectors)
    path = tmp_path / "flat.faiss"
    index.save(path)
    mapped = fb.FaissVectorIndex()
    mapped.load_mmap(path)
    assert mapped.mmap is True
    assert len(mapped) == 4
    assert mapped.search(vectors[2], k=1)[0][0] == 2
