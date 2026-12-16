# FAISS vector backend benchmark (2026-12-16)

Optional `faiss-cpu 1.16.1` (isolated target install) compared with the default
SQLite brute-force retrieval path used by `MemoryDB._vector_search_locked`.
384 dimensions, k=10, 100/50/20/5 queries for 1k/10k/50k/100k vectors.
Reproduce with:

```bash
PYTHONPATH=macubuntu/features/celina:/home/tester/tools/faiss \
  python3 macubuntu/tools/bench_faiss_vs_sqlite.py 1000,10000,50000,100000
```

| vectors | backend | recall@10 | p50 ms | p95 ms | build s | RSS delta MB |
|---|---|---|---|---|---|---|
| 1,000 | sqlite | 1.000 | 22.2 | 22.7 | 0.03 | 1.2 |
| 1,000 | faiss-flat | 1.000 | 0.03 | 0.05 | 0.00 | 5.3 |
| 10,000 | sqlite | 1.000 | 225.8 | 229.6 | 0.28 | 2.9 |
| 10,000 | faiss-flat | 1.000 | 0.30 | 0.53 | 0.00 | 10.9 |
| 50,000 | sqlite | 1.000 | 1200.4 | 1234.8 | 1.44 | 70.7 |
| 50,000 | faiss-flat | 1.000 | 3.35 | 3.75 | 0.05 | 77.0 |
| 100,000 | sqlite | 1.000 | 2552.4 | 2700.9 | 2.92 | 104.0 |
| 100,000 | faiss-flat | 1.000 | 15.92 | 20.50 | 0.08 | 146.5 |

## Conclusion

FAISS is 160x-750x faster at identical recall, but uses more resident memory
and is an optional dependency. SQLite stays the default; FAISS remains opt-in
behind `celina_pkg.faiss_backend` with a headroom-derived vector budget. These
numbers justify *offering* the backend, not enabling it by default.
