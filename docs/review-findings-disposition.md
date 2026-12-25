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

7. **Hybrid recall vector scan and graph work — addressed with bounded fallbacks.** Recall selects only scoring columns for the full candidate set and fetches text/metadata only for final hits. Native vectors use a 64 MiB-bounded NumPy matrix cache with local-write and SQLite `data_version` invalidation; scoring and RRF sorting happen outside the DB lock. Graph retrieval now evaluates all seeds in one recursive CTE and one entity join rather than repeating full-memory scans, while known-edge substring matching returns only matches. SQL snapshot construction and the recursive graph query still require the connection lock; unsupported/missing NumPy or oversized caches retain the safe pure-Python fallback.
8. **Recall reinforcement writes one row at a time — addressed.** Reinforcement uses `executemany`.
9. **MinHash dedupe quadratic comparisons — addressed with exact candidate filtering.** For positive thresholds, signatures are indexed by same-position permutation values; any pair with positive estimated Jaccard must share at least one such value, so candidates are narrowed without dropping qualifying pairs. A zero threshold retains exhaustive semantics.
10. **FTS backfill and KG supersede row loops — addressed.** Backfills use `INSERT … SELECT`; conflicting KG rows use one predicate-scoped update, with batched FTS/vector cleanup.
11. **Spotlight indexing blocks event polling — addressed.** Daemon polling now schedules a background worker, coalesces overlapping requests, and holds the writer lease for the actual indexing work. Synchronous `maybe_refresh_spotlight` remains available for callers/tests that need its result.
12. **HTTP retry backoff blocks and ignores Retry-After/cancellation — addressed at request/retry boundaries.** Retries parse both delta-seconds and HTTP-date `Retry-After` values, use bounded jittered backoff otherwise, and wait on a request-scoped cancellation event. Every `ask()` has a tracked cancellation event; Escape or a new voice-input attempt cancels active router requests, and retry waits / later network attempts observe cancellation. A currently blocked synchronous network call can only stop when its configured request timeout returns; this does not claim immediate socket interruption.
13. **Fixed sleeps in autonomy and automation — addressed.** `AutonomyEngine.run_forever` waits on its stop event. Automation sequencing delays now use the automation stop event, abort subsequent actions when cancelled, restore clipboard state on cancellation, and release the mouse button in a `finally` block if a drag is interrupted.

## P3 — packaging and test assumptions

14. **Unconditional httpx import missing from dev requirements — addressed in dependency declaration.** `httpx==0.29.0` is now in `macubuntu/requirements-dev.txt`. The lifecycle-router audit tests passed after installing that declared version in the local test venv. The repository's optional requirements also declare this same version.
15. **Tests fail when run as root — root-aware handling added for the reported causes.** Installer argument-validation tests now skip when root because `install.sh` deliberately rejects root before argument parsing; a root-only regression asserts that refusal. The chmod-based unwritable-WAL test skips under root because root can write through mode 0444. InputBroker behavior tests spoof a matching unprivileged UID to keep testing the intended refusal reasons, and a root-only test verifies the privileged-session refusal. This checkout is unprivileged, so the root-only assertions are collected but skipped here; they still need execution in a root CI job.

## Verification

Focused regression groups passed on the local Python 3.11 venv:

- MCP stdio resilience, OS-event writer gate/daemon lifecycle, voice subprocess reaping, unified hybrid memory (including multi-seed graph equivalence and writer responsiveness), router retry/cancellation, automation stop waits/drag cleanup, InputBroker root-aware checks, installer input validation, L1 retirement, router escalation, lifecycle-router PII, and audit fixes.
- The combined focused run passed; root-only checks were skipped as expected on this unprivileged runner.
- `git diff --check` and `compileall` passed for modified runtime and test modules.

The repository-wide suite was not run. Ruff over the modified set reported extensive pre-existing policy violations (including copyright/docstring, typing, private-member, and line-length findings); the import-order findings in files touched here were corrected, but no broad lint cleanup was undertaken. This verification does not establish CI status, release readiness, hardware behavior, live D-Bus/audio/MCP integration, or a clean install on the project's supported Python version.

## PR #69 integration follow-up (2026-12-16)

- Fixed the CI fallback-guard failure by lazily initializing router cancellation state for normally and partially constructed `CelinaRouter` instances. The router fallback guard, router retry/cancellation, and module-boundary suites passed locally; the module classification generator/check is current (327 modules, zero boundary violations).
- After merging the updated `main` into the PR branch to clear the GitHub merge conflict, aligned the Gear 0 status display/test with the current `configured-unverified` backend label, formatted the affected runtime files, and documented two parameterized SQL fragments as B608-safe because only fixed SQL/placeholder syntax is interpolated and all values remain bound. The targeted Gear 0/router/relocation/memory/event tests passed; Ruff F/E9/B, Ruff format, Bandit Medium+, module-map validation, and the PR's baseline, ops-layer install/rollback/health, and macubuntu test-suite checks passed on the latest pushed revision.
- **Unresolved blocker — dependency audit.** The current hash lock pins Pillow 13.0.0; the configured `pip-audit` advisory feed flags CVE-2026-137940 and reports no fixed versions. The advisory concerns ImageMath integer division/modulo overflow; the Celina source tree does not import `PIL.ImageMath`, but no upstream fixed Pillow version is presently available from the configured package index. The CI gate is intentionally fail-on-vulnerability, so this has not been suppressed or waived. Do not merge until the dependency can be updated to a verified fixed version or the repository owner/security reviewer explicitly provides a policy-approved resolution.
- **Review/merge state:** PR #69 remains open. GitHub reports `reviewDecision=REVIEW_REQUIRED`; no approval is recorded. Do not self-approve or bypass protection. Latest CI failures are the two pip-audit checks above; merge remains unsafe until the audit and required review are satisfied.
