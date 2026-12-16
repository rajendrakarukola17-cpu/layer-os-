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
from celina_pkg.embeddings import cosine_similarity, pack_vector, unpack_vector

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
    rows = conn.execute("SELECT id, blob FROM v").fetchall()
    latencies = []
    for q in queries:
        t0 = time.perf_counter()
        scored = [
            (cosine_similarity(q.tolist(), unpack_vector(blob)), i) for i, blob in rows
        ]
        scored.sort(reverse=True)
        _ = scored[:K]
        latencies.append((time.perf_counter() - t0) * 1000)
    after = rss_mb()
    conn.close()
    return {
        "build_s": build,
        "p50_ms": statistics.median(latencies),
        "p95_ms": sorted(latencies)[max(0, int(len(latencies) * 0.95) - 1)],
        "rss_delta_mb": after - before,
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
    print("| vectors | backend | recall@k | p50 ms | p95 ms | build s | RSS delta MB |")
    print("|---|---|---|---|---|---|---|")
    for n in SIZES:
        v = rng.normal(size=(n, DIM)).astype("float32")
        v /= np.linalg.norm(v, axis=1, keepdims=True)
        q = v[rng.choice(n, size=QUERIES.get(n, 20), replace=False)]
        s = sqlite_bench(v, q)
        print(
            f"| {n} | sqlite | 1.000 | {s['p50_ms']:.1f} | {s['p95_ms']:.1f} "
            f"| {s['build_s']:.2f} | {s['rss_delta_mb']:.1f} |"
        )
        f = faiss_bench(v, q)
        if f:
            print(
                f"| {n} | faiss-flat | {f['recall']:.3f} | {f['p50_ms']:.2f} | {f['p95_ms']:.2f} "
                f"| {f['build_s']:.2f} | {f['rss_delta_mb']:.1f} |"
            )


if __name__ == "__main__":
    main()
