"""Optional FAISS vector index behind a Celina-owned interface.

SQLite + FTS5 stays the default memory backend; this adapter is opt-in and
degrades to "unavailable" when ``faiss`` is not installed. The vector cap is
derived from cgroup-aware headroom and is an estimate, not a reservation.
"""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

try:  # optional dependency: never required for a normal install
    import faiss
    import numpy as np
except ImportError:  # pragma: no cover - exercised only without faiss
    faiss = None
    np = None

FAISS_AVAILABLE = faiss is not None and np is not None

DEFAULT_DIM = 384
# Per-vector cost estimate: float32 payload plus FAISS bookkeeping.
_OVERHEAD_BYTES = 64
# Leave room for the rest of the process before growing the index.
MIN_BUDGET_MB = 64


def available() -> bool:
    """True when the optional FAISS dependency is importable."""
    return FAISS_AVAILABLE


def max_vectors_for_budget(dim: int = DEFAULT_DIM, available_mb: int | None = None) -> int:
    """Vector cap from current headroom (estimate; not a guarantee).

    ``available_mb`` is host MemAvailable bounded by cgroup limits. The cap
    keeps ``MIN_BUDGET_MB`` free for everything else in the process.
    """
    if available_mb is None:
        from .resource_headroom import effective_available_mb

        available_mb = effective_available_mb()
    usable_mb = max(0, int(available_mb) - MIN_BUDGET_MB)
    per_vector = max(1, int(dim) * 4 + _OVERHEAD_BYTES)
    return usable_mb * 1024 * 1024 // per_vector


class FaissVectorIndex:
    """Small FAISS wrapper: exact inner-product search with a budget cap."""

    def __init__(self, dim: int = DEFAULT_DIM) -> None:
        if not available():
            raise RuntimeError("faiss is not installed; keep using the SQLite backend")
        self.dim = int(dim)
        self._index = faiss.IndexFlatIP(self.dim)
        self._mmap = False

    def __len__(self) -> int:
        return int(self._index.ntotal)

    def _as_matrix(self, vectors: Sequence[Sequence[float]]):
        matrix = np.asarray(vectors, dtype="float32")
        if matrix.ndim != 2 or matrix.shape[1] != self.dim:
            raise ValueError(f"expected a 2-D array with {self.dim} columns")
        return matrix

    def add(self, vectors: Sequence[Sequence[float]]) -> int:
        """Add vectors, refusing to grow past the headroom-derived cap."""
        matrix = self._as_matrix(vectors)
        cap = max_vectors_for_budget(self.dim)
        if len(self) + len(matrix) > cap:
            raise RuntimeError(
                f"vector budget exceeded: {len(self) + len(matrix)} > {cap} "
                "(cgroup-aware estimate; close other work or use SQLite)"
            )
        self._index.add(matrix)
        return len(self)

    def search(self, query: Sequence[float], k: int = 10) -> list[tuple[int, float]]:
        """Return (row index, similarity) pairs, best first."""
        if len(self) == 0:
            return []
        q = np.asarray(query, dtype="float32").reshape(1, -1)
        if q.shape[1] != self.dim:
            raise ValueError(f"query must have {self.dim} dimensions")
        scores, ids = self._index.search(q, min(int(k), len(self)))
        return [
            (int(i), float(s))
            for i, s in zip(ids[0], scores[0])
            if i >= 0
        ]

    def save(self, path: str | Path) -> None:
        faiss.write_index(self._index, str(path))

    def load(self, path: str | Path) -> None:
        self._index = faiss.read_index(str(path))
        self._mmap = False

    def load_mmap(self, path: str | Path) -> None:
        """Map an on-disk IVF index instead of loading it into anonymous RAM.

        FAISS only supports IO_FLAG_MMAP for IVF-backed indexes; a flat index
        raises, which callers must handle.
        """
        self._index = faiss.read_index(str(path), faiss.IO_FLAG_MMAP)
        self._mmap = True

    @property
    def mmap(self) -> bool:
        return self._mmap
