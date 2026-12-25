# BENCH — measured on this VM (2026-12-18)

Local measurements, not CI sign-off and not hardware claims. The host is the
VirtualBox VM: Ubuntu 26.04, kernel 7.0.0-48-generic, 8 GB RAM, 6 vCPUs,
CPU-only (llvmpipe, no usable GPU), Python 3.12.16 test venv.

## Startup / idle memory

`macubuntu/features/celina/tools/bench_startup.py --n 3`

| Metric | Value |
| --- | --- |
| Bare interpreter (median) | 13.9 ms |
| `import celina_pkg.router` (median) | 425.4 ms |
| Celina-only import cost (median) | 411.5 ms |
| Idle RSS after import | 49.0 MB |
| After `CelinaRouter()` construction | 51.0 MB |
| After one Gear 0 request | 51.1 MB |

## Gear 0 / micro-tier latency

`macubuntu/features/celina/tools/bench_latency.py --n 3 --warmup 1`
(selected rows, p50 warm)

| Case | p50 |
| --- | --- |
| `gear0_focus` | 0.0011 ms |
| `gear0_clipboard` | 0.0011 ms |
| `gear0_audit` | 0.0012 ms |
| `gear0_dual` | 0.0013 ms |
| `gear0_status` | 0.0011 ms |
| `gear0_iot` | 0.0014 ms |
| `gear0_context` | 0.0013 ms |
| `gear0_5_micro` | 0.0028 ms |
| `gear0_ml_nlu` | 0.011 ms |
| `plugin4_os_shim` | 0.0034 ms |
| FULL-MISS traversal p99 (warm) | 3555.7 ms |
| FULL-MISS traversal p99 (cold) | 6732.0 ms |

The FULL-MISS numbers are the dead-end walk with no local model answer
available (each absent tier still probes its endpoint); they are not inference
latency. Real model latency requires a model and is **NOT VERIFIED** here.

## FAISS vs SQLite ranking

Recorded in `docs/FAISS_BACKEND_BENCHMARK.md` from the production-shaped
`rank_vector_blobs()` benchmark. Synthetic ranking only; no default backend
change is justified by it.

## What this does not measure

- GPU/NPU inference, VRAM allocation/release (no usable GPU on this host).
- 8/16/32 GB memory-pressure behaviour during model load.
- Real ASR/TTS/voice E2E (models absent).
- End-to-end desktop responsiveness under load.

`psutil` is not installed in the test venv, so the benchmark's RSS path used
`/proc` where available and skipped where not.
