# Runtime review findings disposition

This note records the disposition of the 15 findings in the attached review. It describes code/test work and verification only; it is not release or production-readiness evidence.

## P1 — failures and hangs

1. **Malformed MCP stdio line — addressed.** Invalid JSON stdout lines are debug-logged and skipped while awaiting the matching response. Regression coverage exercises a startup banner before the response.
2. **Global MCP lock held over blocking RPC — addressed.** Each stdio server serializes its own RPCs; the registry lock is released during I/O. Stdio writes use nonblocking pipe writes with a deadline. A child-process regression verifies an independent server can answer while another is slow.
3. **Dead MCP server never restarted — addressed.** A dead entry is discarded and the next request starts a replacement. A child-process test verifies the replacement serves the next request.
4. **Unbounded MCP response line — addressed.** The receive path rejects a line exceeding 8 MiB, including an unterminated line. A child-process test covers the latter.
5. **OS-events daemon exits on poll/refresh exception — addressed.** Poll and refresh scheduling failures are isolated and logged so the daemon loop continues. The daemon lifecycle regression now checks that a poll exception is logged and cleanup still releases the writer lease.
6. **TTS errors swallowed and child processes left behind — addressed for the reviewed Kokoro/Piper/espeak playback paths.** Backend failures are logged; started children are terminated/reaped in `finally`, and stale process registrations are pruned. Existing timeout/reaping tests pass. Other broad exception catches in voice input/model-loading code are unrelated to the reviewed playback paths and remain as intentional fallback/error reporting.

## P2 — performance and responsiveness

7. **Hybrid recall vector scan and graph work — partially addressed.** Recall now selects only result fields, caches native 128-dimensional vectors as a bounded NumPy matrix, uses a matrix product for cosine scores, invalidates on local memory writes, and checks SQLite `data_version` for external writes. The cache is capped at 64 MiB; if NumPy is unavailable, vectors have unsupported dimensions, or the cap is exceeded, retrieval falls back to the existing pure-Python scorer. The separate known-edge scan and per-seed graph walks still occur under the memory lock; further graph/index redesign was not attempted because the review supplied no safe query-equivalence test for changing graph recall semantics.
8. **Recall reinforcement writes one row at a time — addressed.** Reinforcement uses `executemany`.
9. **MinHash dedupe quadratic comparisons — addressed with exact candidate filtering.** For positive thresholds, signatures are indexed by same-position permutation values; any pair with positive estimated Jaccard must share at least one such value, so candidates are narrowed without dropping qualifying pairs. A zero threshold retains exhaustive semantics.
10. **FTS backfill and KG supersede row loops — addressed.** Backfills use `INSERT … SELECT`; conflicting KG rows use one predicate-scoped update, with batched FTS/vector cleanup.
11. **Spotlight indexing blocks event polling — addressed.** Daemon polling now schedules a background worker, coalesces overlapping requests, and holds the writer lease for the actual indexing work. Synchronous `maybe_refresh_spotlight` remains available for callers/tests that need its result.
12. **HTTP retry backoff blocks and ignores Retry-After/cancellation — partially addressed.** Retries honor numeric `Retry-After`, use bounded jittered backoff otherwise, and accept an optional cancellation event for interruptible waiting. The current router has no request-scoped cancellation event wired through its public call paths, so callers must supply the event where they have cancellation context; end-to-end barge-in cancellation is not claimed.
13. **Fixed sleeps in autonomy and automation — partially addressed.** `AutonomyEngine.run_forever` now waits on a stop event, so shutdown interrupts its idle/backoff wait. The remaining short sleeps in `automation.py` are deliberate sequencing delays between UI input actions (mouse, clipboard, key events), not recurring poll loops; converting them to stop-event waits without threading cancellation through action transactions could leave partial UI operations, so they were left unchanged.

## P3 — packaging and test assumptions

14. **Unconditional httpx import missing from dev requirements — addressed in dependency declaration.** `httpx==0.29.0` is now in `macubuntu/requirements-dev.txt`. The lifecycle-router audit tests passed after installing that declared version in the local test venv. The repository's optional requirements also declare this same version.
15. **Tests fail when run as root — environment-dependent; no blanket skip added.** This checkout runs as an unprivileged user, so root-only behavior could not be reproduced here. The review's listed failures stem from the root-run test environment and include deliberate installer/root-safety expectations. Adding broad root skips would hide those assertions; individual tests should be made root-aware only where a specific failure is reproduced and the expected behavior is clarified.

## Verification

Focused regression groups passed on the local Python 3.11 venv:

- MCP stdio resilience, OS-event writer gate/daemon lifecycle, voice subprocess reaping, unified hybrid memory, router retry, router escalation, and lifecycle-router PII tests.
- `macubuntu/tests/test_audit_p0_p1_fixes.py` passed in full with the venv on `PATH`.
- `git diff --check` and `compileall` passed for modified runtime and test modules.

The repository-wide suite was not run. Ruff over the modified set reported extensive pre-existing policy violations (including copyright/docstring, typing, private-member, and line-length findings); the import-order findings in files touched here were corrected, but no broad lint cleanup was undertaken. This verification does not establish CI status, release readiness, hardware behavior, live D-Bus/audio/MCP integration, or a clean install on the project's supported Python version.
