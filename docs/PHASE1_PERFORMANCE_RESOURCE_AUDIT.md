# RayanOS Phase 1 — RAM and responsiveness audit

**Prepared:** 2026-12-16
**Scope:** repository evidence review of the checked-out Phase 1 tree plus the four user-supplied reference repositories.
**Verdict:** This is a targeted performance/resource audit, not an exhaustive manual review of every file. Follow-up changes have reduced temporary vector-ranking allocation, changed embedding micro-cache storage to compact float32, and removed Python-side bulk materialization during cache byte-limit eviction. Remaining findings are explicitly split into code-path issues that still need profiling and evidence that requires supported hardware or model runtime access. Nothing in this work ports RayanOS to Rust.

## Executive summary

### Recommended plan, in order

1. **Preserve reproducible evidence (P0).** Pin source/config/model/runtime identity and collect cold/warm latency, p50/p95, peak RSS/cgroup memory, RAM/PSI/swap and output correctness. Target hardware coverage (8/16/32-GB systems and GPU hosts) remains unavailable from this sandbox.
2. **Profile production retrieval (P1).** The production vector path fetches at most 2,000 vectors and ranks in Python/NumPy. The checked-in SQLite/FAISS benchmark has a method mismatch with this path; establish a production-equivalent benchmark before choosing thresholds or replacing SQLite.
3. **Bound semantic-cache candidate work (P1).** The lookup is capped at 200 rows, so it is already bounded; measure its actual cost before further optimization. Cache cleanup bulk materialization has been changed to a SQLite-side cumulative eviction query.
4. **Measure embedding concurrency and model lifecycle (P1).** Model2Vec initialization/encode still share a lock. No lock-scope change was made because backend thread-safety and user-visible contention are unverified. Compact micro-cache storage is now implemented.
5. **Use behavioral parity and controlled trials (P2).** Apply replay, correctness checks, A/A noise controls, confidence reporting, and memory-cost reporting. No blanket Rust rewrite is justified by the supplied references.
6. **Run tests and hardware profiling (P2).** Focused tests ran after installing temporary test dependencies; full CI, target hardware, real model inference, GPU, PSI and supported-tier testing remain outstanding.

**Top actionable opportunity:** SQLite vector search has direct measured evidence of a scaling bottleneck, while the optional FAISS comparison demonstrates a large latency-versus-RSS tradeoff. **Top RAM uncertainty:** the `celina-eventd` idle soak is healthy in its documented VM, but there is no equivalent concurrent model-load/GPU/desktop-pressure measurement yet.

## Scope and confidence

- Local tree identity is `2815ffa07a1dda0e371d4acd34d1b2e7a5e886c3` (current branch base/head reported for this inspection). Repository working tree was clean at inspection start.
- Inventory at review: about **862 Python files** under `macubuntu/`; about **498 Python paths matching test naming** (count is a file-pattern inventory, not a guaranteed test count). Repository size on disk is about 22 MB. Large parts of the project are Python-based, but file counts alone are not evidence of runtime RAM or CPU cost.
- Reviewed resource/performance documentation, Celina embedding/cache/memory/vector code, and targeted source locations. This was **not** a line-by-line audit of every source file and not a full runtime benchmark.
- Attempted focused tests:
  `python -m pytest macubuntu/tests/test_l0_cache.py macubuntu/tests/test_l0_cache_conversation_scope.py macubuntu/tests/test_embeddings_http_retry.py macubuntu/tests/test_faiss_backend.py macubuntu/tests/test_unified_hybrid_memory.py -q`
  **Not run:** environment returned `/usr/bin/python: No module named pytest`. No test pass/fail conclusion can be inferred.
- Findings distinguish (a) direct code structure, (b) measurements already checked into this repository, and (c) unverified risks. Estimates and reference-project claims are not treated as RayanOS results.

## Autonomous action taken (2026-12-16)

A narrow, evidence-backed change was made in `macubuntu/features/celina/celina_pkg/embeddings.py` and covered by new tests in `macubuntu/tests/test_embedding_vector_ranking.py`. In the NumPy ranking path, packed float16 vectors were individually converted into float32 arrays and then copied again by `numpy.vstack`. The implementation now retains views over the packed candidate BLOBs and copies them once into a single preallocated float32 matrix. The standard-library fallback and score/sort/filter logic are unchanged.

**Local synthetic measurement:** same process, same 256-dimensional float16 fixture per size, old and new implementations, three repeats, Python `tracemalloc` peak during ranking. At 1k candidates, traced peak was 2.23 MB old / 1.63 MB new; at 10k, 22.22 / 16.24 MB; at 50k, 111.10 / 81.21 MB. This is a 27%-ish reduction in traced temporary allocation for these fixture sizes. Timing was not improved: at 50k, median was 552.62 ms old / 564.46 ms new under tracemalloc; 1k was 9.45 / 9.49 ms and 10k 107.09 / 115.73 ms. Small timing differences under tracemalloc are noisy and this change should be treated as an allocation reduction only, **not a speedup**. These synthetic sizes exceed the production retrieval's current 2,000-row query cap and do not model DB fetch allocation or real workloads; confirm with broader profiling before any broader claim. No RSS/cgroup peak claim is made.

**Tests:** installed the required test tools into `/tmp` only (nothing added to project dependencies), then ran the new vector ranking tests plus the selected cache, embedding retry, FAISS adapter and unified memory tests: **36 passed, 4 skipped**. Pytest warned that `asyncio_mode` is unknown because `pytest-asyncio` was not included in this focused isolated environment. The test command did not exercise inference models or hardware. The original test attempt's missing-pytest limitation is thereby resolved for this focused suite only; full CI remains unrun.

## Follow-up autonomous fixes (2026-12-16)

After the first committed ranking change, I addressed two additional code-level RAM findings:

1. **Cache cleanup:** `cache.py` no longer fetches every `(cache_key, size_bytes)` row and constructs a Python list for byte-limit eviction. SQLite now uses a windowed cumulative-byte query to delete the oldest entries until the cache reaches its existing 80% target. `test_cache_resource_bounds.py` seeds five 300-byte rows under a 1,000-byte cap and verifies three oldest rows are evicted and 600 bytes remain. The test caught SQLite's `rowcount=-1` behavior for CTE deletes; production code now uses connection-local `changes()` and verifies expected eviction counts.
2. **Embedding micro-cache:** `_one_cache` stores each vector as `array('f')` rather than a Python list of boxed floats. Cache hits still return a list for existing callers. `test_embedding_vector_ranking.py` checks float32 compact storage and cache hit behavior. Values are quantized to float32 in the cache, matching the existing float32 matrix scoring representation; exact Python-double values are not retained by the cache.

The report's earlier concern that the embedding micro-cache was *thread-local* was incorrect: source inspection shows it is an instance-level `OrderedDict` protected by the engine lock. I corrected the claim and removed the unverified “~16 KB per turn” assertion. Cold Model2Vec load/concurrent inference resource claims remain unmeasured and are not being changed without real workload evidence.

**Latest focused test run:** vector ranking + cache resource bound (including semantic-hit parity) + cache scope + embedding retry + FAISS adapter + hybrid memory: **47 passed**. This run used temporary pytest, pytest-timeout, pytest-asyncio, requests, NumPy and FAISS installs under `/tmp`, not project dependencies. pytest-asyncio emitted a deprecation warning that its default fixture loop scope is unset.

**Full local test discovery/run:** after installing several test dependencies under `/tmp`, `pytest macubuntu/tests -q` reached the end: **7,207 passed, 35 skipped, 21 failed, 4 subtests passed**. The remaining failures include tests that explicitly require Python 3.12+ while this runner only has Python 3.11.2, subprocess tests that deliberately clear `PYTHONPATH`/`PATH` and therefore cannot see packages installed under `/tmp`, and isolated test-smoke/release-gate environment assumptions. This result is not a clean full-suite pass; the repository declares `requires-python >=3.12`, so full CI must run under the supported interpreter and declared dependency environment. The failed tests and output are environment validation findings, not presumed performance regressions.

**Production-shaped SQLite/FAISS retrieval benchmark:** the tool now measures production `rank_vector_blobs()` on packed float16 candidates, with both backends using the same newest-at-most-2,000 candidate set and float16 round-tripped vectors. Local run: `python3 macubuntu/tools/bench_faiss_vs_sqlite.py 1000,2000,10000` (Python 3.11.2, temporary NumPy 2.x and FAISS 1.16.1). Results (20 queries per size): 1,000 rows/candidates: SQLite recall@10 1.000, p50 1.53 ms / p95 1.79 ms; FAISS recall@10 1.000, p50 0.04 / p95 0.10 ms. 2,000/2,000: SQLite 1.000, 3.43 / 3.60 ms; FAISS 1.000, 0.14 / 0.18 ms. 10,000/2,000: SQLite 1.000, 3.90 / 4.04 ms; FAISS 1.000, 0.16 / 0.23 ms. This synthetic in-memory run supports that FAISS ranks these candidates faster at identical recall, but it does **not** establish end-to-end benefit in Celina: production integration, index build/update/eviction, cgroup headroom policy and real corpus behavior still matter. RSS deltas printed by the process-status method were order-dependent/noisy and are not used as evidence of memory savings. No default backend change is justified by this timing-only synthetic run.

No full CI, target machine, model inference, GPU, PSI, or supported-RAM-tier test was run. Those external evidence gates cannot be completed from this sandbox; the audit does not claim otherwise.

## Completion status: what is and is not fixed

| Finding/action from this audit | Status | Evidence / limit |
|---|---|---|
| Extra float32 copies while ranking packed vectors | **Fixed** | One preallocated matrix; synthetic allocation comparison documented above. No measured speed win. |
| Python-side all-row materialization during cache size pruning | **Fixed** | SQLite cumulative-byte eviction; regression test verifies oldest rows removed and byte target reached. |
| Embedding micro-cache boxed-float overhead | **Fixed in implementation** | Stores `array('f')`; focused test checks compact representation. No process RSS measurement. |
| Semantic cache vector candidates | **Reduced allocation duplication** | Query now materializes only key/vector candidates (max 200), ranks those, then fetches the winning value/meta row; no value/meta payload is duplicated across all candidates. Semantic behavior remains bounded and preserves same ranking threshold. |
| SQLite vector backend performance/default selection | **Benchmark corrected; policy unchanged** | The benchmark now calls the production `rank_vector_blobs()` path and applies the same 2,000 candidate cap to SQLite and FAISS. A small local run is recorded below. No default backend change was justified. |
| Model2Vec lock scope / concurrent model load | **Not changed** | No verified contention or backend thread-safety evidence. Changing lock ownership blindly could introduce races. |
| End-to-end desktop, GPU, 8/16/32-GB memory pressure | **Not verified** | Requires supported physical hardware, installed model/runtime, and permissioned workload evidence unavailable here. |
| Entire repository / all possible RAM and latency issues | **Not exhaustively audited** | Reviewed targeted paths and evidence docs; no claim of exhaustive source-level coverage. |
| Port to Rust | **Not done and not indicated** | Code changes are Python. Reference repos inform test/measurement technique, not an instruction to rewrite RayanOS. |

The bounded review does not support claiming “everything” is fixed. Verified local code issues have been addressed and the benchmark mismatch has been corrected. Hardware-/workload-dependent conclusions remain open until evidence can be collected on the supported systems; no local-only test can substitute for that evidence.

## Rust migration assessment: selective, not a rewrite

**Result: no new Rust port is justified by the current evidence.** The clearest measured CPU path in this audit is packed-vector ranking. With NumPy enabled, production already performs matrix-vector work in native NumPy code; the micro-allocation issue was fixed in Python by avoiding duplicate float32 temporaries. The corrected synthetic comparison shows FAISS is faster than the NumPy ranker for 1k–2k vectors, but FAISS is a native C++ library and has not been integrated into production memory lifecycle or verified against real RAM headroom. Rewriting this path in Rust without a measured benchmark against both NumPy and FAISS would be speculative.

The repository already contains a selective Rust FFI implementation: `macubuntu/features/celina/celina_rust/src/lib.rs` exports SHA/MD5/base64 and Damerau-Levenshtein; `gear0_utils.py:43-76, 113-130, 521-550` lazily loads the shared object and uses Rust Damerau-Levenshtein when available, with a Python fallback. The fallback is quadratic in string lengths. A synthetic direct microbenchmark of `_damerau_levenshtein_py` on Python 3.11.2 (100 calls per sample, 7 samples; single pair per call) measured p50 around 0.024 ms at 8 chars, 0.38 ms at 32, 1.54 ms at 64, 6.13 ms at 128, and 24.90 ms at 256. These are deliberately constructed equal-length strings, not an application workload. Repository-wide search found no production call site for `gear0_fuzzy_match` beyond its definition/export, so this is **not currently evidenced as a live application hotspot**. The `.so` is not present in the inspected package and this environment has no `cargo`/`rustc`, so I could not build or benchmark the Rust path. Existing FFI caps strings at 2,048 Unicode characters and falls back for larger requests. The actionable Rust task is therefore **confirm whether fuzzy matching is used by downstream consumers; if yes, build and differential-benchmark the already-written Rust FFI under supported packaging**, not add a new port. Its real call frequency and wall-time impact remain unverified.

Other observed high-cost areas are not immediate Rust candidates: `gear0_routines.py` performs SQLite, filesystem and subprocess work (I/O-bound); Model2Vec delegates inference to its backend; and vector ranking already uses NumPy/native matrix operations. Rust becomes a candidate only if profiling shows a sustained pure-Python CPU hotspot that dominates a real workload after algorithmic improvements, and the candidate passes behavior replay, integration, packaging, and peak-memory comparisons. There is no evidence here to port all of Celina/RayanOS.

## Ubuntu work list — explicitly not completed in this sandbox

Repository support documentation distinguishes **Ubuntu 24.04 LTS + Python 3.12 CI** from **Ubuntu 26.04 LTS Wayland/GNOME bare-metal verification** (`macubuntu/COMPATIBILITY.md:4`; `macubuntu/README.md:8-10`). These are the specific remaining Ubuntu tasks:

1. **Supported CI test pass (Ubuntu 24.04, Python 3.12):** reproduce the pinned `macubuntu/tools/requirements-ci.txt` environment and run the full Celina suite and CI gates. Record commit SHA, Python/dependency versions, full command, pass/fail/skip counts and logs. The sandbox only has Python 3.11.2. Its full run was 7,207 passed, 35 skipped, 21 failed and 4 subtests; that is not an Ubuntu 24.04 CI pass. Attempting to provision Python 3.12 here failed TLS certificate verification when downloading the standalone runtime.
2. **Bare-metal desktop/low-memory validation (Ubuntu 26.04, Wayland/GNOME):** use supported physical machines at 8, 16 and 32 GB RAM. Capture cold/warm assistant startup and request latency, interactive desktop latency/frame pacing while Celina loads and serves a model, process RSS/PSS, systemd cgroup MemoryCurrent/MemoryPeak, `/proc/pressure/memory`, swap/ZRAM, CPU load, temperatures/power where available, and recovery after model unload or process failure. Record hardware, model revision/quantization, runtime, kernel, workload, sample counts and raw outputs. Do not infer hardware behavior from the sandbox's idle VM soak.
3. **Discrete GPU/NPU validation (Ubuntu 26.04 hardware):** verify actual device/backend discovery; measure GPU/NPU memory allocation and release, inference latency, host RAM, and desktop responsiveness during concurrent activity. Record backend errors and fallback behavior. This sandbox has no usable physical GPU/NPU.
4. **Rust FFI build/parity (Ubuntu package target):** first confirm whether downstream integrations call `gear0_fuzzy_match`; current repository search finds only its definition/export. If it is used, build `macubuntu/features/celina/celina_rust` with supported Rust/Cargo, test packaging/load/fallback, and compare Python vs Rust across Unicode, transposition, empty, NUL, invalid/oversized inputs. Report call frequency and repeated p50/p95 latency. No Rust compiler is installed here and the `.so` is absent.
5. **Optional FAISS production decision (Ubuntu 8/16/32 GB under cgroups):** synthetic ranking-only results showed faster FAISS search but did not measure production index lifecycle. Before enabling it, validate real `MemoryDB` corpus ingestion, persistence/rebuild, updates/deletes, restart recovery, fallback, peak cgroup memory/PSI and recall against SQLite on each tier. Do not change the default solely from synthetic latency.

**Required evidence to close these Ubuntu items:** attach raw logs/artifacts, exact source and model identities, machine inventory, repeatable commands, correctness/recall checks, latency distributions and memory/pressure traces to the relevant release gates. These tasks require actual supported Ubuntu images and physical hardware; they cannot be completed by further edits or tests inside this sandbox.

## Evidence-led findings

### P1 — SQLite vector scan performs bounded but repeated Python-side ranking

**Evidence:** `macubuntu/features/celina/celina_pkg/memory.py:586-615` queries `memory_vectors` ordered by `updated_at DESC`, with `LIMIT 2000`; it then `.fetchall()`s rows, converts each vector BLOB to Python `bytes`, constructs a second `pairs` list, and calls `embeddings.rank_vector_blobs()` in Python. Therefore each search can retain both fetched row objects and transformed vector pairs while ranking. The top-2,000 cap bounds one call, but this work repeats for each search and may have significant cost at scale.

**Previously checked-in benchmark evidence:** `docs/FAISS_BACKEND_BENCHMARK.md` and its earlier measurements used a per-row cosine loop, not the production NumPy path. It remains historical evidence about that implementation only and should not be treated as production latency. The benchmark tool has since been corrected and a production-shaped local run is recorded in the follow-up section above. The production retrieval still caps each query at 2,000 candidates, so corpus growth beyond that cap affects candidate selection/build/storage but not ranking candidate count.

**Recommendation/status:** parity benchmarking was completed synthetically. Additional release-grade benchmark runs should use isolated processes and real persisted databases, with candidate set/ordering matching Celina's live query. Do not change the default to FAISS on these timing-only figures: index construction, persistence, update/eviction behavior and RAM headroom under real workloads are not measured.

### P1 — Semantic cache candidate payload duplication (fixed)

**Evidence and action:** `cache.py` now selects only `cache_key` and `prompt_vec` for at most 200 candidates, ranks that compact list, and fetches the selected entry's value/meta only after a winner is known. This removes materializing all candidate response strings and metadata alongside vectors. A regression test confirms the semantic hit still returns the expected cached response and similarity metadata. The candidate cap and similarity threshold remain unchanged. No separate production p95 benchmark/hit-rate measurement was collected; this bounded path is improved for allocation by construction, not claimed faster end-to-end.

### P2 — Cache byte-limit maintenance allocation (fixed)

**Evidence and action:** `cache.py` no longer calls `.fetchall()` on every cache key/size or builds a Python deletion list during over-cap cleanup. SQLite's windowed cumulative-byte query now selects and deletes the oldest entries to the existing 80% target. `test_cache_resource_bounds.py` verifies that five 300-byte rows under a 1,000-byte cap evict the three oldest and leave 600 bytes. This verifies semantics and avoids Python-side row-list materialization; SQLite's internal execution memory and behavior on large production databases still require profiling.

**Recommendation:** reproduce with an oversized synthetic disposable DB and profile cleanup RSS/time. Consider a SQL-limited batch deletion or cursor iteration within explicit transaction and maintenance budget. Keep LRU semantics and test concurrency/rollback. Confirm the method's schedule/callers before changing it.

### P2 — Embedding micro-cache retained heap was overstated in the source comment

**Evidence:** `embeddings.py:248-261` has an instance-level `OrderedDict` with a 32-entry limit, protected by the engine lock; it is not thread-local. Before the follow-up fix, cached vectors were Python lists of boxed floats and the source described the cache as ~16 KB without a defined dimension/measurement. The follow-up change stores cached values as compact float32 `array('f')` buffers, while preserving list results at the public `embed_one()` boundary. This reduces per-entry object overhead; exact RSS saving depends on vector size and allocator behavior and has not been measured at process level. `_embed_via_model2vec()` lines 282-303 still performs initialization and encode while holding the instance lock, so concurrent calls may serialize.

**Recommendation:** test cold/warm concurrent latency with the configured model and production worker count. Change lock scope only after proving the backend's thread-safety; this audit has no evidence that lock contention is currently a user-visible bottleneck.

### P2 — Cold model footprint needs concurrent workload evidence

**Evidence:** the implementation describes itself as lazy (`embeddings.py:218-225`) and initializes Model2Vec on first use (`282-295`). Existing `docs/G08_RUNTIME_MEASUREMENTS.md` provides useful cgroup data for services and an idle soak: Celina 53.6 MB, event daemon 56.1 MB, and event daemon 60-minute RSS slope 0.21 MB/h, peak around 96 MB. The document explicitly says this is **not** a full G08 pass: no concurrent model-load pressure, no active ZRAM for that run, no 16/32-GB tier, and no discrete-GPU/VRAM evidence. It also records no available hardware GPU in that VM.

**Recommendation:** do not infer the Model2Vec/Ollama/LLM RAM footprint from those service numbers. Add separate cold-load, warm inference, simultaneous desktop activity, idle-release and repeated-unload trials; capture process RSS/PSS, cgroup `MemoryPeak`, PSI, swap/ZRAM and GPU VRAM where supported. Retain current lazy-load behavior unless data shows a specific lifecycle issue.

### P3 — Existing latency baseline has a visible outlier but narrow scope

**Evidence:** `macubuntu/features/celina/bench_latency_results.md` reports 2,000 samples and 200 warmups on a Linux 6.1.189 x86_64, 2-CPU environment. Most listed dispatch-hit p50 values are below 1 ms, but `dispatch_hit::gear0_routines` is 11.4583 ms cold p50 and 11.6535 ms warm p50; the per-block probe table lists `gear0_routines` p50 0.1675 ms / p99 0.3486 ms. This difference suggests the top-level case includes other work beyond block probe time and should be decomposed. The benchmark environment has unknown processor/session and is not representative desktop proof.

**Recommendation:** profile the whole gear0_routines dispatch case and callers, not just its block probe. Include cold/warm split, allocation and call counts; retain raw samples and specify the benchmark command/code revision. Set a regression threshold only after noise/repeatability is understood.

## Strengths to preserve

- `docs/G08_RUNTIME_MEASUREMENTS.md` clearly labels incomplete evidence and documents service memory limits, soak metrics, VM limitations and remaining hardware coverage.
- L0 cache uses an explicit maximum entry count (`l0_cache.py:23-30`, `115-149`) and the embedding micro-cache has a count and TTL limit (`embeddings.py:255-261`). These bounds are useful but should be measured in bytes as actual payloads vary.
- FAISS is optional and explicitly budgeted (`faiss_backend.py:1-5, 34-47, 68-78`); SQLite remains default. Preserve the lower-memory default and explicit fallback.
- The repository already contains tests named for L0 cache, embeddings retries, FAISS, unified hybrid memory and related behavior. Test presence is not proof the tests ran in this environment.

## Reference-project lessons (not direct performance proof for RayanOS)

| Reference | Useful practice to adapt | Limits / what not to copy blindly |
|---|---|---|
| [rust-anything](https://github.com/erkamyaman/rust-anything) | Differential replay: capture original program behavior and compare candidate behavior; report tested input coverage, differences and skipped/uncovered cases. Its README describes 4,812/4,812 matching calls across 15 selected functions and a deliberately broken Bézier case caught after adding inputs. | Its test is for verifying language ports, not a RayanOS RAM profiler. Passing replay coverage does not establish untested behavior or target hardware speed. Do not conclude Rust rewrite is warranted. |
| [REA](https://github.com/morluto/rea) | Evidence-first analysis: make claims traceable to inspected implementation and distinguish observed facts from inference/limitations. | REA is reverse-engineering tooling, not a performance benchmark suite. Its feature set does not establish RayanOS speed. |
| [fast-anything](https://github.com/EL4CTEO/fast-anything) | Best direct process reference: compare isolated trials and controls; measure peak memory as well as time; keep inconclusive findings inconclusive; run correctness checks and use noise/confidence intervals. Its published benchmark page describes interleaved baseline/trial/control runs and reports peak-memory ratio and confidence intervals. | Its published numbers apply only to its Windows host/workloads and its own tool; no transfer of speedups to RayanOS. Avoid trusting claims without reproducing target workloads. |
| [EmbedAnything](https://github.com/StarlightSearch/EmbedAnything) | Streaming ingestion, separating preprocessing from inference, and modular backend integration can reduce queueing/temporary accumulation for embedding pipelines. | Its README's performance/memory assertions are project claims, not independent measurements for Celina. RayanOS should retain privacy, resource caps, backpressure, ordering and failure behavior in any adaptation. |

## Implementation and measurement plan

### Phase A — Benchmark design and reproducibility (P0)

- Define a small workload matrix: assistant startup/idle; L0/cache hit and miss; memory/FTS recall; vector recall at increasing corpus sizes; embedding cold load and warm inference; semantic cache hit/miss; simultaneous UI plus model activity.
- Record exact commit, config, optional backend, model revision/quantization, input fixture hash, OS/kernel, CPU/RAM/GPU, runtime/dependencies, power/thermal state, sample count, warmup, background load and cache state.
- Report p50/p95 (and p99 for interaction-critical paths), throughput where meaningful, peak process RSS/PSS and cgroup peak, CPU time, allocations if available, PSI/swap and VRAM where supported. Store raw machine-readable output under the repo's existing evidence conventions, excluding private prompts and user data.
- Run baseline and candidate interleaved on the same host; use control/A-A runs to estimate noise. Require correctness parity before interpreting faster timings. Keep small changes isolated and reversible.

### Phase B — Confirm and fix demonstrated scaling costs (P1)

- Reproduce SQLite vector benchmark from `docs/FAISS_BACKEND_BENCHMARK.md`; include current revision, p95, memory and recall, then audit production path parity.
- Profile cache semantic candidate materialization and cache cleanup separately. Add high-cardinality synthetic tests that assert caps and bounded behavior.
- Test embedding calls at production concurrency and models. Quantify per-thread cache bytes and cold-model resident growth before altering cache capacity or locking.
- Make any resulting change opt-in or threshold-based where RAM trade-offs exist. Run targeted tests plus full project CI when available.

### Phase C — Streaming/backpressure design (P2)

- For bulk file/document or memory ingestion, process bounded batches and stream results into the DB/index rather than holding all intermediate documents/embeddings. This is a design evaluation based on EmbedAnything's vector-streaming architecture, not a recommendation to port its implementation.
- Specify queue capacity, cancellation, retry, partial-failure recovery, persistence boundaries, deduplication and memory ceiling. Test producer/consumer imbalance and resource-pressure behavior.

### Phase D — Release evidence and decision (P2)

- Compare before/after results with confidence/noise and memory costs. Reject speedups that exceed the memory budget, regress correctness, or are too noisy/inconclusive.
- Repeat representative workloads on supported low-memory 8-GB and 16/32-GB tiers, and real GPU hardware for GPU-specific conclusions. Verify ZRAM and desktop pressure under actual intended configuration.
- Update `docs/G08_RUNTIME_MEASUREMENTS.md`, test results and production readiness gate. Treat the G08 status as incomplete until documented requirements pass.

## Acceptance criteria

- Every claim identifies the source/line or benchmark artifact, exact workload, environment and whether it is measured, code-inferred or unverified.
- Baseline artifacts include raw timing/resource samples, output correctness checks, control/noise estimates and exact source/config/model identity.
- No new default backend or preload policy unless representative data establishes a meaningful benefit within a documented peak-memory budget and fallback path.
- Regression tests cover large vector stores, cache limits, semantic recall, multithread embedding, cleanup interruption and memory pressure.
- No claims of overall OS speedup or supported-hardware RAM usage based only on microbenchmarks, README statements or VM idle tests.

## Sources

**Local evidence:**
- `docs/G08_RUNTIME_MEASUREMENTS.md`
- `docs/FAISS_BACKEND_BENCHMARK.md`
- `macubuntu/features/celina/bench_latency_results.md`
- `macubuntu/features/celina/celina_pkg/memory.py:586-615`
- `macubuntu/features/celina/celina_pkg/cache.py:302-349, 450-505`
- `macubuntu/features/celina/celina_pkg/embeddings.py:218-261, 282-303, 381-430`
- `macubuntu/features/celina/celina_pkg/faiss_backend.py:1-5, 34-47, 68-78`
- Test files: `macubuntu/tests/test_l0_cache.py`, `test_l0_cache_conversation_scope.py`, `test_embeddings_http_retry.py`, `test_faiss_backend.py`, `test_unified_hybrid_memory.py`.

**External references (GitHub repository documentation, accessed 2026-12-16):**
- https://github.com/erkamyaman/rust-anything
- https://github.com/morluto/rea
- https://github.com/EL4CTEO/fast-anything
- https://github.com/EL4CTEO/fast-anything/blob/main/docs/benchmarks.md
- https://github.com/StarlightSearch/EmbedAnything
