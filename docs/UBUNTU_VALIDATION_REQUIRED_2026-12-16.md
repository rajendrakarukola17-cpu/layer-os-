# Ubuntu validation: completed checks and remaining work

**Assessment date:** 2026-12-16 (UTC)
**Repository:** `rajendrakarukola17-cpu/rayanos-phase1`
**PR:** [#27](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/27)
**Release verdict:** **NOT RELEASE-VERIFIED / NO-GO**

This report separates checks that can be run safely in the current sandbox from evidence that requires the supported Ubuntu target, a disposable VM, authorized hardware, or a release owner. It is not a request to run destructive commands on a daily-use host.

## Current checkout and evidence identity

- Local environment: Debian GNU/Linux 12, non-root user, Python 3.11.2. It is **not** the documented Ubuntu target and does not provide the project's supported Python 3.12+ runtime.
- The local branch was safely fast-forwarded to PR head `b96376555c3fb2137a962596829c707eb25e243d`, then this report and handoff corrections were committed and pushed as `64d5ddbd0c5ed197893142a26f004f2f1c4a373e`. A prior workspace snapshot remains preserved in a local stash; it was not force-applied over remote changes.
- Current PR head is `64d5ddbd0c5ed197893142a26f004f2f1c4a373e`. GitHub reports PR #27 **BEHIND** `main`; checks triggered for the docs update were queued at last observation. Do not claim those checks passed.
- On earlier PR SHA `c732341cfdfdc1d3a5714eb6e1fe3f0a3062476e`, GitHub's Celina CI (including Groups A+B, P0, and lazy-import gate) and baseline checks completed successfully. Checks for current PR head `b963765...` were queued at last observation, so that is not evidence of the current head passing.

## Fixes and safe checks completed

The previous increment addressed the following reproducible issues:

1. FAISS search now rejects mismatched result-ID and score arrays rather than silently truncating pairs.
2. Plugin installation uses no-follow file/directory traversal, rejects unsafe link/special-file inputs, checks source stability, and verifies the installed manifest. Regressions cover hard links and a file changed to a symlink after validation.
3. Evidence artifacts V5/V9 are valid standalone JSON; PASS labels are JSON fields and were not presented as new hardware results.
4. Plugin cleanup uses `tempfile.TemporaryDirectory` instead of an explicit recursive-delete call, preserving the strict B1/P0 source scans while automatically cleaning failed staging copies.
5. This turn reproduced an import-gate failure because the installer uses stdlib `stat`, then added `stat` to the measured light-stdlib allowlist. The allowlist gate now passes locally; the fetched PR branch already includes the same allowlist correction in commit `c732341`.

Safe tests run in this sandbox:

| Check | Result | Limits |
| --- | --- | --- |
| Critical Groups A+B script | **16 PASS, 0 FAIL, 2 SKIP** | Contacts DB absent; update signing deferred to Phase 5. |
| P0 regression script | **14 PASS, 0 FAIL, 3 SKIP** | Three storage checks require a provisioned user installation. |
| Focused Celina runtime/backend/plugin tests (nine files) | **114 passed, 4 skipped** | Python 3.11.2 with temporary NumPy 2.4.6 compatibility pin; no installed FAISS backend, so optional FAISS cases skip. |
| Lazy-import gate | **41 modules audited, 0 violations** | Static/source gate, not target import-latency measurement. |
| Lazy-import gate unit tests | **7 passed** | Same host limitation. |
| `bash macubuntu/ops/bin/verify_layer.sh` | **exit 0** | ShellCheck, Python 3.12 imports, target-host dependency/preflight, and pytest checks skipped on this Debian host. |
| Protected hashes | **6/6 match** | Does not validate runtime behavior. |
| `python3 macubuntu/tools/unit_hardening_review.py --gate` | **pass; no unexplained findings** | Offline unit-file review, not live systemd activation. |
| Changed-file compile / JSON / `git diff --check` | **pass** | Static validation only. |

The first focused pytest invocation lacked NumPy and failed at import; NumPy 2.4.6 was then installed into a temporary test-only target and the nine-file focused suite passed. This was an environment setup failure, not an observed product regression. The full suite was not repeated: Python 3.11 is below the required floor, and prior full-suite evidence records the stage-00 floor-gate failure. Do not weaken that Python requirement to force a local green run. The current PR head is the docs-only follow-up `64d5ddbd0c5ed197893142a26f004f2f1c4a373e`; its CI checks were queued at last observation.

## Work requiring Ubuntu VM or supported hardware

Use a disposable VM with snapshots and synthetic or copied test data. Capture OS/image, kernel, Python, hardware, exact commit, test command, logs, exit status, and rollback outcome. Never run destructive/recovery tests against a user's live installation.

| Priority / gate | Ubuntu validation still required | Evidence needed before closure |
| --- | --- | --- |
| **P0 – G10: current CI head** | Wait for and inspect all required checks on exact PR head `b963765...`; resolve the PR's BEHIND-main state, then rerun on the resulting exact candidate. | GitHub run IDs, completed job conclusions, and final tested SHA. Queued jobs are not passes. |
| **P0 – G02/G03: admission, installer and update lifecycle** | On a clean supported Ubuntu VM, trace all actual callers and systemd user/system services, sockets and timers. Exercise clean install/upgrade, controlled interruption at documented safe test points, rollback, uninstall, reboot, and re-install using disposable state. | No unexplained writers bypassing the gate; exact service lifecycle logs; preserved synthetic user config/data; classified recovery state and verified rollback. Current prototypes are not a demonstrated end-to-end transaction. |
| **P0 – G04/G13: backup, restore and data compatibility** | On copies of representative legacy/current SQLite stores, test WAL/SHM handling, multi-store consistency, backup verification, restore, downgrade/undo and interrupted operations. Keep apply paths disabled until reviewed and tested. | Input/output hashes, schema/version identity, integrity checks, clear handling of divergence and crash states, no-loss restore evidence. Do not touch real user databases. |
| **P0 – G06: privilege and approval boundaries** | On a disposable Ubuntu VM, test allowed and denied broker/approval paths, user/root boundaries, direct/legacy entry points, replay/stale approval, malformed arguments, and service restart. | Threat-model coverage and independent security review; every denial remains fail-closed; no bypass through older scripts or binaries. Requires a security owner/reviewer, not just a test run. |
| **P0 – G07: artifact and dependency provenance** | On the target Ubuntu/Python version, verify locked install inputs, each enabled/downloaded model's immutable revision, digest, license and source; test corrupt, interrupted and unavailable downloads without accepting partial artifacts. | Verified provenance/digest/license records and fail-closed tamper/interruption tests. Proposed pins with null/unverified values are not sufficient. |
| **P1 – G05/G11: recovery and failure injection** | In disposable Ubuntu snapshots, inject service/process failure, interrupted download/install, invalid config, permission denial, disk/resource pressure, reboot and offline recovery. Do not simulate power-loss on a non-disposable host. | Reproducible failure matrix, logs, recovery classification, user-data preservation, documented operator intervention and rollback. Existing fixtures do not prove real systemd/power-loss recovery. |
| **P1 – G08/G12: real runtime and hardware support** | On authorized supported Ubuntu systems, test actual approved model loading/inference and teardown across the declared CPU/GPU/RAM tiers (including 8/16/32 GB where claimed), concurrency, low memory, switching, sleep/resume and reboot. Verify desktop/audio/network behavior for supported sessions. | Exact model identity/digest, measured latency and peak host/device memory, process and GPU cleanup, compatibility matrix, repeatable hardware/desktop evidence. Mock inference is not acceptance evidence. |
| **P1 – G14/G16: release artifact and pilot** | After engineering gates are closed, build and install the exact release candidate in a clean Ubuntu VM; test package/SBOM/signature/checksum and rollback; conduct an owner-approved limited pilot only after safety sign-off. | Candidate SHA/tree/build inputs, signed artifact evidence, required workflows green on that SHA, release-owner approval, pilot incident/recovery record. No candidate or sign-off is currently assigned. |

## Engineering that testing alone cannot close

- G02/G03 need integrated writer/admission and transaction/recovery behavior; existing fixture prototypes and directory re-list checks do not make publication atomic.
- G04/G13 need a reviewed admission-coordinated restore/migration/undo protocol. Existing apply/restore paths are intentionally disabled pending that work.
- G06 needs a complete independently trusted approval/broker path and bypass coverage, plus independent review.
- G07 needs verified immutable artifact metadata and provenance for every shipped/enabled artifact; a test cannot invent missing source trust or licensing facts.
- G11 needs implemented recovery behavior plus real fault-injection evidence. G12/G16 need a declared support matrix and authorized hardware/users.

Until these engineering prerequisites and Ubuntu evidence exist, keep the relevant gates blocked and features fail-closed/default-off. The current local tests and prior successful CI do not constitute production approval.
