#!/usr/bin/env python3
"""Benchmark SQLite brute-force retrieval against optional FAISS.

Run with the repo's Celina path and the isolated faiss target, e.g.:

    PYTHONPATH=macubuntu/features/celina:/home/tester/tools/faiss \
        python3 macubuntu/tools/bench_faiss_vs_sqlite.py

SQLite is the default backend; this script only measures whether FAISS is
worth activating. Sizes can be overridden: bench_faiss_vs_sqlite.py 1000,10000
"""

from __future__ import annotations

import gc
import sqlite3
import statistics
import sys
import time

import numpy as np

from celina_pkg import faiss_backend as fb
from celina_pkg.embeddings import pack_vector, rank_vector_blobs, unpack_vector

DIM = fb.DEFAULT_DIM
SIZES = [int(x) for x in (sys.argv[1].split(",") if len(sys.argv) > 1 else ["1000", "10000", "50000", "100000"])]
QUERIES = {1000: 100, 10000: 50, 50000: 20, 100000: 5}
K = 10


def rss_mb() -> float:
    with open("/proc/self/status", encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    return 0.0


def sqlite_bench(vectors: np.ndarray, queries: np.ndarray) -> dict:
    """Measure production-shaped SQLite fetch + packed-vector ranking.

    Production MemoryDB selects at most the newest 2,000 rows, materializes
    (key, blob) pairs, then calls rank_vector_blobs(). Keep that behavior here
    instead of comparing against a different per-row cosine implementation.
    """
    gc.collect()
    before = rss_mb()
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE v (id INTEGER PRIMARY KEY, blob BLOB)")
    t0 = time.perf_counter()
    conn.executemany(
        "INSERT INTO v (id, blob) VALUES (?, ?)",
        [(i, pack_vector(row.tolist(), DIM)) for i, row in enumerate(vectors)],
    )
    conn.commit()
    build = time.perf_counter() - t0
    candidate_cap = 2000
    query_count = min(len(queries), 20)
    candidate_rows = conn.execute(
        "SELECT id, blob FROM v ORDER BY id DESC LIMIT ?", (candidate_cap,)
    ).fetchall()
    candidates = [(str(row[0]), bytes(row[1])) for row in candidate_rows]
    local_ids = [int(key) for key, _blob in candidates]
    local_matrix = np.asarray([unpack_vector(blob) for _key, blob in candidates], dtype="float32")
    local_matrix /= np.maximum(np.linalg.norm(local_matrix, axis=1, keepdims=True), 1e-12)
    query_rows = queries[:query_count]
    ground = np.argsort(-(query_rows @ local_matrix.T), axis=1)[:, :K]
    latencies = []
    correct = 0
    for query_index, q in enumerate(query_rows):
        t0 = time.perf_counter()
        hits = rank_vector_blobs(q.tolist(), candidates, top_k=K, min_sim=-1.0)
        latencies.append((time.perf_counter() - t0) * 1000)
        hit_ids = {int(key) for key, _score in hits}
        expected = {local_ids[j] for j in ground[query_index]}
        correct += len(hit_ids & expected)
    after = rss_mb()
    conn.close()
    return {
        "build_s": build,
        "p50_ms": statistics.median(latencies),
        "p95_ms": sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)],
        "rss_delta_mb": after - before,
        "recall": correct / (len(query_rows) * K),
        "candidate_count": len(candidates),
    }


def faiss_bench(vectors: np.ndarray, queries: np.ndarray) -> dict | None:
    if not fb.available():
        return None
    gc.collect()
    before = rss_mb()
    t0 = time.perf_counter()
    index = fb.FaissVectorIndex(DIM)
    index.add(vectors)
    build = time.perf_counter() - t0
    latencies = []
    ground = np.argsort(-(queries @ vectors.T), axis=1)[:, :K]
    correct = 0
    for row, q in enumerate(queries):
        t0 = time.perf_counter()
        hits = index.search(q, k=K)
        latencies.append((time.perf_counter() - t0) * 1000)
        correct += len({i for i, _ in hits} & set(ground[row].tolist()))
    after = rss_mb()
    return {
        "build_s": build,
        "p50_ms": statistics.median(latencies),
        "p95_ms": sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)],
        "rss_delta_mb": after - before,
        "recall": correct / (len(queries) * K),
    }


def main() -> None:
    rng = np.random.default_rng(42)
    print(f"dim={DIM} k={K} faiss_available={fb.available()}")
    print("| corpus rows | candidates/query | backend | recall@k | p50 ms | p95 ms | build s | RSS delta MB |")
    print("|---|---:|---|---:|---:|---:|---:|---:|")
    for n in SIZES:
        v = rng.normal(size=(n, DIM)).astype("float32")
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        q = v[rng.choice(n, size=QUERIES.get(n, 20), replace=False)]
        s = sqlite_bench(v, q)
        print(
            f"| {n} | {s['candidate_count']} | sqlite+production-ranker | {s['recall']:.3f} "
            f"| {s['p50_ms']:.2f} | {s['p95_ms']:.2f} | {s['build_s']:.2f} "
            f"| {s['rss_delta_mb']:.1f} |"
        )
        candidate_vectors = np.asarray(
            [unpack_vector(pack_vector(row.tolist(), DIM)) for row in v[-2000:]],
            dtype="float32",
        )
        candidate_vectors /= np.maximum(
            np.linalg.norm(candidate_vectors, axis=1, keepdims=True), 1e-12
        )
        f = faiss_bench(candidate_vectors, q)
        if f:
            print(
                f"| {n} | {min(n, 2000)} | faiss-flat | {f['recall']:.3f} "
                f"| {f['p50_ms']:.2f} | {f['p95_ms']:.2f} | {f['build_s']:.2f} "
                f"| {f['rss_delta_mb']:.1f} |"
            )


if __name__ == "__main__":
    main()
