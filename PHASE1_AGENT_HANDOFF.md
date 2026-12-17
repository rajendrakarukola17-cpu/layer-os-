# Phase 1 agent handoff — what is done, what is not, and where to continue

**Purpose:** a single, current status file so the next agent (or a future
session) can see exactly how far Phase 1 has been completed, what evidence
exists, and what remains — without having to reconstruct it from the long
historical logs. **Update this file after every increment** (add a row to
the update log at the bottom and adjust the backlog), and keep
`../Work_Notes/PHASE_1_PROGRESS.md` as the detailed chronological record.

> **Active Arena checkout — 2026-12-16:** This file's detailed status below was
> written for a different Windows/local-`main` checkout. Do not use its old
> paths, branch identity, ahead/dirty counts, or machine-specific test claims as
> facts about the active workspace. The active repository is
> `/home/user/rayanos-phase1`, branch `arena/1c7ea201-rayanos-phase1`, based on
> `9fd817e76860e533e4ac85dd46fc4180e9bb9449`. Current changes include the
> audit report, handoff clarification, strict-JSON regression and two evidence
> formatting fixes, plus FAISS strict ID/score pairing with a reproduced
> regression, two lint-confirmed unused-import removals, and Ruff formatting of
> six source files. Verification on this checkout: focused FAISS/plugin/resource
> suites **43 passed, 4 skipped**; evidence JSON test **1 passed, 7 subtests**;
> strict JSON **39/39**; protected hashes **6/6**; unit-hardening gate passed.
> Full local suite on Python 3.11.2 with `numpy==2.4.6` (the pinned 2.5.5
> requires Python >=3.12): **7,244 passed, 38 skipped, 1 failed, 11 subtests
> passed**. The only failure is stage-00 because the installer correctly refuses
> Python 3.11; this is not authoritative CI evidence. Ruff `F,E9,B` and format
> checks passed; Bandit passed; the ops-layer verifier passed with two host gates
> skipped. Full Python 3.12 runtime imports and ShellCheck remain unavailable. A
> Python 3.12 standalone bootstrap was blocked by TLS/network; a CPython
> 3.12.12 source build lacked host development headers for OpenSSL, zlib,
> SQLite, bz2 and lzma, so it could not run the full suite. Its interpreter
> core parsed **883/883** tracked Python files, and `check_imports.py --static`
> passed (**350 modules, 180 third-party imports**); these do not substitute for
> 3.12 runtime tests. No system packages were installed. See
> [`docs/PHASE1_EXTERNAL_REFERENCE_AUDIT_PLAN_2026-12-16.md`](docs/PHASE1_EXTERNAL_REFERENCE_AUDIT_PLAN_2026-12-16.md).

**Overall verdict (unchanged): NOT PRODUCTION-READY / NO-GO.** No release
candidate exists (candidate SHA unassigned, owners unassigned). Fixture
passes below are *not* full CI, Linux, VM or hardware validation.

## Historical status snapshot — 2026-12-10 (not this Arena checkout)

**Checkout vs old baseline (distinguish before acting):**
- **Current checkout:** `C:\Users\USER\Downloads\workspace-01a259ba-d310-7824-9b6a-22760d5464eb\RayanOS`, branch `main` @ `228ec2682b2afb93c7b02d6cbe3108d1e3220d04` (HEAD `228ec26`: handoff correction commit), **65 commits ahead of `origin/main`**, **not pushed**. Working tree dirty: 3 modified tracked + 9 untracked (all docs — no uncommitted code). WSL Ubuntu 26.04 available for full-suite testing at `/home/tester/rayanos-test/macubuntu/` (full suite: 6804 passed, 127 failed, 19 skipped, 8 errors — all pre-existing environment issues from POSIX-only imports in `config.py`; full suite not runnable on Windows). No WSL started for W2.
- **Old baseline (historical only):** `/home/user/RayanOS`, branch `local/phase1-foundation` @ `cbcac8341e8e0b751087ee135ec37735e6c4942b`, dirty, not a release identity. Preserved in `Work_Notes/PHASE_1_PROGRESS.md` history; do not treat it as the current tree.
- **Gear 0 decode fix A3:** **COMMITTED** as `80bda68` (exactly `gear0.py` + `test_phase1_gear0_decode_fix.py`, +286/−8 across 2 files). Verified via `git show 80bda68`. Not applied-uncommitted; it is in HEAD. Rollback = revert `80bda68`. Nothing was ever pushed.
- Commit nothing further without explicit owner approval (standing instruction). (Incident note: an earlier commit attempt `c42a26f` accidentally swept the two doc modifications in via shell quoting; it was soft-reset and recommitted as `80bda68` with exactly `gear0.py` + its test — nothing was pushed at any point.)
- **Uncommitted pending files (docs only):** `PHASE1_COMPLETION_AUDIT.md`,
  `PHASE1_UNINSTALL_OWNERSHIP_AUDIT.md`, `PHASE1_GEAR0_INVESTIGATION.md`,
  modified `PHASE1_PINNING_RESEARCH.md`, `PHASE1_AGENT_HANDOFF.md` (this file),
  `docs/PHASE2_SUPPLEMENT.md`, `docs/PHASE2_BASELINE.md`,
  `docs/PHASE2_P2_00_BASELINE_REVIEW.md`, `docs/PHASE2_P2_01_VOICE_TRACE.md`,
  `docs/PHASE2_P2_05_TRUSTED_PATH_TRACE.md`, `docs/PHASE2_OVERCLAIM_REVIEW.md`
  (all in-repo); workspace-root
  `OPENCODE_RAYANOS_HANDOFF_PHASE1_CLOSEOUT.md` +
  `OPENCODE_PHASE_2_SUPPLEMENT.md` (outside repo, not versioned).
  Additionally `OPENCODE_NEXT_AGENT_HANDOFF.md` is untracked inside this repo
  (see §5 / the next-agent handoff).
- **Whisper download gate candidate (unapplied, disposable only):**
  `_whisper_load_kwargs()` local-only by default, `CELINA_ALLOW_MODEL_DOWNLOAD=1`
  consent opt-in; both WhisperModel sites + selector strings. Fixture
  run: gate tests + voice suites **105 passed** (WSL disposable). Awaiting
  apply approval; no downloads/mic/code changes made.
- **W2 candidate FIXTURE-COMPLETED, UNAPPLIED (2026-12-10; completed 2026-12-11 UTC):**
  the W2 disposable-copy test launch and follow-up host checks timed
  out at the shell layer; the **cause remains UNKNOWN** (a distro-entry
  wait message was observed, then entry later succeeded — queued
  commands evidently proceeded once unblocked, but W2's own progress
  is unestablished). Later completions: the read-only status check
  finally ran inside the distro (in-distro date Fri Dec 11 05:34:39
  UTC 2026) and observed PID 2752 `bash …/wsl-whisperfix2.sh`
  etime 00:00 with `/home/tester/whisperfix2.log` not yet created
  (NO_LOG_YET; check exit 1 from the missing log, not a test result);
  the trivial probe completed `DISTRO_ALIVE` RC=0. **The W2 run
  itself then completed: `PYTEST_RC=0`, **108 passed**, 2 warnings
(unknown pytest config options `timeout`/`timeout_method` in the
venv — harness noise, not failures), `WHISPERFIX_DONE`. That is the
disposable-copy W2 gate (7 tests) + voice suites set; candidate W2
remains **unapplied** to the real tree awaiting owner apply
decision. Nothing was terminated and no
  duplicate run was started; any W2 completion will be reported
  verbatim before further action. Owner to inspect the host/WSL
  state interactively on the host console when able.
- **P2-00 stance (owner-directed):** installer gate constants are
  refusal thresholds, **not** a supported-hardware promise — Ubuntu/
  GNOME/disk/8-16-32 GB profiles recorded UNVERIFIED until tested;
  cloud off by default, explicit consent required before engaging.
- **P2-01 voice trace done (read-only):** mock-ASR guard verified
  (`allow_mock=False` default raises; TTS mock never played); real
  SenseVoice/Svara binaries+models absent (no install path in-tree);
  faster-whisper first-use download behaviour flagged. Doc:
  `docs/PHASE2_P2_01_VOICE_TRACE.md`.
- **P2-05 trusted-path trace done (read-only, revised 2026-12-10):**
  scoped per-path findings only — in the paths inspected, Tier-2
  execution denies at named points because `_trusted_issuer_available()`
  / `approval_broker_available()` are hardcoded False and no broker
  client is wired in the inspected tree; broker daemon code exists
  (standalone, default-off, zero-action default) but is **not**
  integrated or live-tested. Coverage is partial: scripted inventory
  counts 144 `subprocess.*` + 76 `run_command(` sites across 70 files
  in `celina_pkg`, most **not yet traced per-function (UNKNOWN list
  in doc)**; sampled non-approval surfaces noted (D-Bus methods
  beyond `ask_prompt` are UID-gated only; everyday lock exec is
  dead-by-dry-run-contract). Sandbox denylist+bwrap verified in
  `code_sandbox` (unsandboxed hatch reachable only post-approval;
  flagged for wiring time); eval simulated-issuer seam flagged.
  Doc: `docs/PHASE2_P2_05_TRUSTED_PATH_TRACE.md`; overclaim review:
  `docs/PHASE2_OVERCLAIM_REVIEW.md`.
- **Gear 0 decode fix (A3) COMMITTED as `80bda68`** (2 files only:
  `gear0.py` + `test_phase1_gear0_decode_fix.py`; owner-approved after
  A→A2→A3 fixture iterations; disposable-copy runs: focused+broad
  **55 passed**). Ambiguous dual-valid rows skip; legit
  `[`-starting float rows are accepted losses (safe misses).
  Rollback = revert `80bda68` (restores the numpy-less miss; rows
  valid under both versions). Docs below remain uncommitted.
- **Phase 1 verdict:** substantial fixture work is complete; remaining
  coverage and local work are not fully established. NOT complete as a
  gate (0/16 PASS). See `PHASE1_COMPLETION_AUDIT.md` (incl. the four
  addition workstreams: gears PARTIAL, Performance Lab/Guardian/
  Launch Optimizer NOT STARTED as code, Rayan Connect PROPOSAL only,
  productionization = guarded matrix, no promotions).
- **Evidence anchors (exact):** whole-repo **6911 passed / 17 skipped /
  0 failed on tree `107ef19`** (not HEAD — see audit provenance);
  cluster **390 passed**; stages 19/19 fixture-verified (44 tests,
  stubbed mutators); cognition traced 9/9 (13 tests, fakes only);
  Gear 0 investigation measured (determinism ✓, cross-encoding
  asymmetry FOUND, corrupt rows silently skipped — fix proposed,
  diff-first, NOT applied).
- **Standing holds (owner decisions):** no push · no VM · no downloads
  (Q12=C) · no real keys (Q14=B fixture-only) · no production wiring
  (Q3 design-only, Q4/Q6/Q7 deferred) · D-06 HELD at v3 (receipt-based
  redesign direction recorded in uninstall audit §5; `cmp` is NOT
  ownership proof) · Q13 key backend undecided · Q15/Q17
  candidate/pilot not yet · 401s = unresolved access failures, no
  token requested/stored.
- **Awaiting owner:** (1) commit approval for pending docs (Gear 0 fix A3
  is committed as `80bda68`; only docs remain uncommitted);
  (2) Phase 2 first increment choice (P2-01 voice trace / P2-00
  contract decisions). Gear 0 fix diff was presented and approved
  (owner: "proceed with this narrow fix", A3 revision) and is committed.
- **Phase 2:** started at baseline only (`docs/PHASE2_BASELINE.md`
  maps P2-00…P2-08 to current source/evidence; supplement preserved
  verbatim in `docs/PHASE2_SUPPLEMENT.md`). Historical
  `rayanos-phase2-*` artifacts are **absent** from this workspace —
  do not invent their contents.

## Read these first (in order)

1. This file.
2. `../OPENCODE_RAYANOS_HANDOFF.md` (workspace root) — operating boundaries.
3. `AGENTS.md` — productionization rule (never claim production-ready without evidence).
4. `PRODUCTION_READINESS.md` — the 16 gates; **no gate is PASS**.
5. `docs/RAYANOS_MASTER_IMPLEMENTATION_PLAN.md` — workstreams A–I.
6. `../Work_Notes/PHASE_1_PROGRESS.md` — newest entries first; detailed evidence.
7. `macubuntu/features/celina/docs/PHASE1_GEAR05_LIFECYCLE_FINDINGS.md` — Gear 0.5 design/limits.

Treat older README/status/CI claims as historical until re-verified on the
current tree. If anything below conflicts with the actual tree, trust the
tree and update this file.

## Working-tree identity (recheck before acting — it is dirty)

- Project: `RayanOS/` (in this workspace download:
  `C:\Users\USER\Downloads\workspace-01a259ba-d310-7824-9b6a-22760d5464eb\RayanOS`;
  originally `/home/user/RayanOS`).
- Branch: **`main`** (user instruction: always commit Phase 1 changes
  directly to `main` files; no separate branches for this work). Base for
  the long-uncommitted Phase 1 tree was
  `cbcac8341e8e0b751087ee135ec37735e6c4942b` (local `main`, `origin/main`
  and the former `local/phase1-foundation` all pointed there).
- Per explicit user approval ("commit all ... applied to main files"),
  the accumulated Phase 1 working tree (97 modified + 84 untracked at
  commit time) was committed directly onto **local `main`**. It was
  **not pushed** to `origin/main` — pushing still requires explicit
  approval. Record the new HEAD SHA in the update log below after
  committing; until then this file's commit-time text is intentionally
  SHA-free. Never reset/clean/overwrite uncommitted work without approval.
- Protected files (do not edit without explicit approval + pin update):
  `approval.py`, `config.py`, `connectors/base.py`, `evidence.py`,
  `landlock_policy.py`, `net_policy.py` under
  `macubuntu/features/celina/celina_pkg/` (pins in
  `macubuntu/selfimprove/protected_hashes.json`; check with
  `python3 macubuntu/tools/update_protected_hashes.py --root macubuntu --check`).
  The whole `celina_pkg/tools/` directory is also L7-sensitive.
- Preserve `../Previous_Work/` and its backup untouched.

## What has been completed (cumulative Phase 1, newest last)

Earlier increments (before this handoff file existed) are detailed in
`../Work_Notes/PHASE_1_PROGRESS.md`. In summary they delivered, all with
Linux disposable-copy fixture evidence recorded there: strict model-sleep
observation; conservative dispatch RAM accounting; reconstructed dispatch
RAM input validation; same-turn cleanup-routing (`can_retry_main_brain`);
Gear 0 reranker lexical fallback; bounded L0 integer fast path; authorized
executable-mode restoration; config dry-run permission fix (protected,
user-approved); legacy updater and DB cutover apply disabled fail-closed;
installer venv-copy/journal/config-preservation/app-publish hardening;
messaging/clipboard truthfulness fix (user-approved, sensitive paths).

### Increment A — Gear 0.5 owned lifecycle (this series of sessions)

Files: `macubuntu/features/celina/celina_pkg/gear05.py`,
`.../router.py` (`_model_retry_blocked` only),
`macubuntu/tests/test_phase1_gear05_lifecycle.py` (new), doubles updated in
`test_gear05_short.py`, `test_gear05_json_mode.py`, acceptance spy.

- `_llama_generate` now starts an **owned** per-request server
  (`start_ready()`), requires `running()` and a matching served-model
  identity, chats once, then always `unload()`s and requires exactly
  `True`. Absent/false/raising cleanup raises `CleanupUnconfirmed`,
  discards the answer, and yields empty text with
  `cleanup_uncertain=True`, `can_retry_main_brain=False`.
- `execute_short` forwards the manifest worker `keep_alive` (was never
  passed, so nothing unloaded). Warm reuse of a pre-existing endpoint and
  `keep_alive>0`-keeps-process were **intentionally removed**; servers
  reporting no model identity are refused by Gear 0.5.
- **Persistent cleanup latch:** an unconfirmed cleanup latches that model
  path for the process lifetime; later `execute_short`/`retry_reasoning`/
  `_llama_generate` calls fail closed without starting a server until an
  operator verifies the worker stopped and calls
  `gear05.clear_cleanup_latch(path)` (never kills anything itself).
  Inspect with `gear05.cleanup_uncertain_models()`.
- Evidence: RED 19 failed/2 passed → GREEN. See verification section.

### Increment B — Gear 0 embed fallback

Files: `macubuntu/features/celina/celina_pkg/gear0.py`,
`macubuntu/tests/test_phase1_gear0_embed_fallback.py` (new),
assertion updated in `test_phase1_gear0_rerank_fallback.py`.

- `embed()` no longer opens the Bekko ONNX session or builds token IDs
  from randomized `hash()`; always the deterministic sha256 fallback.
  `backend_status()["embed"]` is always `"fallback"` (session not opened).
- **No stored vector was migrated/deleted.** Pre-change ONNX-era L1 rows
  remain unversioned and incomparable; a reviewed rebuild/rollback plan is
  still required before any storage/schema change (handoff rule).
- Evidence: RED 4 failed → GREEN (incl. cross-`PYTHONHASHSEED` determinism).

### Increment D — Latch operator visibility

`router.gear05_status()` now surfaces `cleanup_latched` (bool) and
`cleanup_uncertain_models` (list) alongside existing keys — diagnostics
only, never clears/signals anything. RED first (1 failed), then GREEN.
Operator recovery remains manual: verify the worker process stopped,
then call `gear05.clear_cleanup_latch(path)` in the owning process
(documented in `PHASE1_GEAR05_LIFECYCLE_FINDINGS.md`); there is no
UI/CLI for this yet.

### Increment E — Gear 0 vector rebuild plan (document only)

Created `macubuntu/features/celina/docs/PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md`:
recommended quarantine + fresh versioned table (`embedder_id`), with
prerequisites (admission-coordinated window, disposable rehearsal,
operator-approved backup), rollback, downgrade hazards, and verification
requirements. **Proposal only — not approved, no storage changed.**

### Increment F — Production feature matrix v1 (document only)

Created `docs/PRODUCTION_FEATURE_MATRIX.md`: initial traced inventory
(ops registry defaults, Gear 0/0.5, dispatch, cognition conflict, voice,
broker fail-closed, LocalSend/AirPlay/mirroring defaults, installer,
Tier B research, n8n unit, blocked model manifest) with per-row entry
points, defaults, degraded behavior, and evidence still needed. All
runtime availability remains NOT VERIFIED; v1 is not a comprehensive
audit of every installer stage/desktop tweak.

### Increment G — Versioned L1 cache (plan option A) + smolLM latch gate

`gear0` L1 cache now writes/reads only `l1_cache_v2` rows stamped
`EMBEDDER_ID = "fallback-sha256-v1"`; legacy unversioned rows are ignored
(cache miss) and left untouched — no migration/deletion of any real DB
(`test_phase1_gear0_l1_versioning.py`). Downgrade note: old binaries read
only the legacy table, so v2 rows are invisible to them (safe direction).
Router Tier 0.5 smolLM dispatch (llama-cli subprocess, otherwise
hash-verified/short-lived) is now blocked while a Gear 0.5 cleanup latch
is active; dry-run (no dispatch) remains allowed. RED first (5+1 failed),
then GREEN in the combined run below.

### Increment C — Release source-copy race (prototype only)

File: `macubuntu/features/celina/celina_pkg/release_prepare.py` (**still
unintegrated/default-off prototype — do not use on a real installation**).

- `_copy_directory_contents` captures the visible entry list before
  copying and re-lists after; any added/removed visible entry raises
  `ValueError("Source directory changed during copying")` before READY.
  This catches the reproduced fixture (`test_new_source_entry_during_copy_prevents_ready`
  in `test_phase1_release_source_safety.py`), where metadata alone missed
  the new entry. Entries added *after* the final re-listing are still not
  detected — this narrows, not closes, the race; it is not an atomic snapshot.
- **Verified on Linux (WSL Ubuntu 26.04.1, Python 3.14.4):**
  `test_phase1_release_source_safety.py` +
  `test_phase1_release_prepare.py` = **28 passed**, including
  `test_new_source_entry_during_copy_prevents_ready`. Residual race
  (entry added after the final listing) remains documented above.

## Verification evidence (exact scope of each claim)

All runs below used fake servers/objects only — no real model, server,
network service, hardware, installer execution, live data, or commit.

| Run | Environment | Result | Log |
|---|---|---|---|
| Gear 0.5 + embed RED | Windows, Py 3.12.10, pytest 9.0.3 | gear05 19F/2P; embed 4F | (session output; see progress) |
| Combined relevant suite (increments A+B) | Windows host, same | **326 passed, 1 skipped**, 3 warnings | `../Work_Notes/phase1-gear05-gear0-win-green.log` |
| Combined suite after latch (A+B+latch) | Windows host, same | **331 passed, 1 skipped**, 3 warnings | `../Work_Notes/phase1-gear05-latch-win-green.log` |
| Combined suite after latch visibility (D) | Windows host, same | **332 passed, 1 skipped**, 3 warnings | `../Work_Notes/phase1-status-visibility-win-green.log` |
| Combined suite after L1 v2 + smolLM gate (G) | Windows host, same | **341 passed, 1 skipped**, 3 warnings | `../Work_Notes/phase1-l1v2-smollm-win-green.log` |
| Release source safety (increment C) | Windows | collection error (Linux-only APIs); `py_compile` OK | — superseded by Linux rows below |
| Release source safety + prepare (C) | **Linux: WSL Ubuntu 26.04.1, Py 3.14.4, pytest 9.0.3** | **28 passed**, 3 warnings | `../Work_Notes/phase1-linux-release.log` |
| Combined relevant suite (A+B+D+G) | **Linux (same WSL env)** | **341 passed, 1 skipped**, 3 warnings | `../Work_Notes/phase1-linux-green.log` |
| `test_control.py` | **Linux (same WSL env)** | **11 passed**, 3 warnings (real `flock`; Windows shim exclusion resolved) | session output 2026-12-09 |
| Full Phase 1 fileset (39 files: `test_phase1_*.py` + `test_*phase1*.py`), non-root `tester` user, `jq` installed, `PYTHONPATH=macubuntu/features/celina` exported | **Linux (same WSL env)** | **679 passed, 0 failed**, 3 warnings (single clean run; first attempt 646/33 all harness-env: missing `jq`/`PYTHONPATH` for subprocess tests, rerun of affected files 191 passed) | `../Work_Notes/phase1-linux-phase1suite-clean.log` |
| Whole repo suite `macubuntu/tests` (final run after hygiene/bwrap/audit fixes) | **Linux (same WSL env, tester)** | **6648 passed, 17 skipped, 2 failed** — both failures pass on isolated rerun (2 passed): L2 verifier smoke needs venv `pytest` on PATH (harness), install-journal lock test flaked at setup flock. Earlier pre-fix run was 6620 passed/30 failed; all 30 triaged (harness env, outdated clipboard/export test contracts, hygiene `BaseException` sites, genuine bwrap writable-root bug) | `../Work_Notes/phase1-linux-fullsuite.log`, `phase1-linux-affected-rerun.log`, `phase1-linux-bwrap-rerun.log`, `phase1-linux-two-rerun.log` |

The 1 skip is an opt-in real-model test. The combined suite is:
lifecycle, gear05 short/json/tool/synthesis, gear0 embed + rerank fallback,
cleanup routing, dispatch RAM validation/observation, model sleep
observation, meta-orchestrator, dispatch RAM (full file list is in the log
header command in `PHASE_1_PROGRESS.md`).

**Windows quirk:** protected `config.py` imports POSIX-only
`fcntl`/`pwd`/`os.getuid`, so standalone Linux-targeted test files fail to
import on Windows. The embed-fallback test installs a loud test-only shim
(raises if `flock` is ever exercised; inert on Linux) — running that file
first in a combined invocation lets `router`/`gear0` import on Windows.
Standalone on Windows, `test_phase1_gear05_lifecycle.py` = 19 passed +
2 skipped (escalation cases); with the shim carrier they pass.

**Proper Linux verification (do this next):** disposable copy/home,
`HOME`/XDG redirected (see `macubuntu/tests/conftest.py`), e.g.
`python3 -m pytest macubuntu/tests/test_phase1_release_source_safety.py macubuntu/tests/test_phase1_release_prepare.py macubuntu/tests/test_phase1_gear05_lifecycle.py macubuntu/tests/test_phase1_gear0_embed_fallback.py -o addopts='' -p no:cacheprovider -q`
with CI deps from `macubuntu/tools/requirements-ci.txt`, then the broader
selected suite as recorded in `PHASE_1_PROGRESS.md`. Record exclusions
(socket-dependent cases etc.) honestly; never merge counts across runs.

## What is NOT done — remaining Phase 1 backlog (priority order)

1. **Exact-candidate CI + VM/hardware validation.** Done: relevant
   suites, the 39-file Phase 1 fileset (679 passed), and the whole-repo
   suite (6648 passed; 2 harness/transient failures pass on rerun) on
   Linux in WSL (tester user, venv `/root/venv` shared, disposable copies
   at `/root/rt/RayanOS` and `/home/tester/work/RayanOS` — recreate if
   wiped; harness needs `jq`, system `python3-defusedxml`, `sudo`,
   `pytest-asyncio`, exported `PYTHONPATH` and venv `PATH`; DNS fix is a
   regular-file `/etc/resolv.conf` → 8.8.8.8/1.1.1.1). Still missing:
   CI on an exact candidate SHA, VM/hardware checks, signed artifacts
   (G10–G12, G14, G16).
2. **Gear 0.5 residuals:** endpoint-to-child binding is still only a
   name assertion (strict identity parsing now preferred by Gear 0.5 —
   duplicate/conflicting/multi-model ambiguity refused — but a swapped
   or lying endpoint can still assert the right name; needs a mechanism
   the pinned server actually supports); latch is visible in
   `gear05_status()` and recovery has verified operator helpers
   (`verify_latched_worker_stopped` + `recover_latched_worker`
   requiring explicit verification and a silent port) but still no
   UI/CLI/daemon command; smolLM dispatch is
   latch-gated and the micro path is deterministic (no model server);
   real pinned-server load/sleep/wake/crash evidence missing (G01, G08).
3. **Gear 0 stored-vector compatibility (G13):** versioned v2 cache is
   implemented (increment G; legacy rows ignored/untouched). Still open:
   admission-coordinated real-install rollout, operator-approved
   archive/deletion of the legacy table, VM evidence. Tokenizer
   investigation complete: no ONNX artifacts exist locally, all three
   Gear 0 models are BLOCKED/unpinned, zero tokenizer machinery in
   code — contract is NOT VERIFIED and cannot be determined offline
   (see `PHASE1_GEAR0_TOKENIZER_CONTRACT.md` for the exact evidence
   protocol required before any neural path may be re-enabled); the
   extract path's misleading `onnx` status is fixed (regex-only,
   session never opened).
4. **Release/admission (Workstream C, G02–G03):** the writer/child/service
   inventory is complete and machine-checked (coverage section in
   `PHASE1_ADMISSION_ENROLLMENT_CRASH.md` + `test_phase1_writer_inventory.py`:
   35 DB openers, only `dbus_service`/`os_events` lease participants, 14
   spawners, all systemd units by launch path); increment C narrows the
   source race in an unintegrated prototype only; and the admission state
   machine now exists as a default-off single-process prototype
   (`celina_pkg/admission_gate.py`, 10 tests, not imported by any runtime
   path — no cross-process atomicity, fictional exclusion, oracle verify);
   a cross-process flock-guarded prototype also exists
   (`admission_gate_xproc.py`: shared record/participants/active-token
   files, atomic admit across cooperating processes, resumable durable
   CLOSING, controller-only stale-token pruning, pid-tracked controller
   ownership with fail-closed `recover_controller` after controller
   death; subprocess tests pass on Linux). Still open: production wiring
   incl. pre-import enrollment (protected `config.py` change needs
   approval), durable controller ownership/crash recovery beyond the
   label record, selective-restart production authorization (prototype
   single-use service/generation/boot/expiry-bound restart tokens
   implemented + tested, reopen gated on outstanding tokens; protected
   token delivery + service binding still undesigned; root
   reconciliation and launcher shared-lock semantics implemented),
   recoverable installer transaction across app+venv+units+services+data
   (journaled publish prototype exists — `install_coordinator.py` +
   `PHASE1_INSTALL_TRANSACTION_DESIGN.md`: prepared→publishing→committed
   journal around the pointer flip, crash classification, pre-commit
   rollback, and gate-serialized publish under `maintenance_exclusion`
   via split `_activate_locked`; unit files now journaled/applied/
   restored and data snapshots journaled/verified (never
   auto-restored) inside the transaction; services, data mutation,
   and schema remain outside it; legacy migration is planned +
   rehearsed with the retirement step prototyped behind an explicit
   `enable_cutover` opt-in (identity-verified move-aside + restore,
   publish-failure auto-restore — disposable fixtures only; production
   enablement still needs approval + VM validation).
   Prototypes/models exist (`writer_gate.py`, `maintenance_simulator.py`,
   admission design docs) — none is integrated enforcement.
5. **Data recovery (Workstream D, G04–G05):** apply paths intentionally
   remain disabled/fail-closed. The storage ownership inventory is now
   complete and machine-checked (`PHASE1_STORAGE_OWNERSHIP.md` coverage
   section + `test_phase1_storage_inventory.py`: every DB opener named
   with root/override, every `.db` literal in the storage/export modules
   inventoried, checkpoint fixed list enumerated; `gear0_iot.py` live
   path explicitly untraced), a WAL-safe snapshot+validation harness
   exists (`backup_validation.py`: hash+integrity+probe verification,
   corruption detected, no restore path), and snapshots can be bound
   to identity with HMAC-signed manifests (caller-held key file, hashes
   only persisted; tamper/wrong-key verification fails closed), and a
   sandbox-only restore rehearsal exists (verified snapshot → separate
   sandbox, live store byte-untouched; in-place restore still disabled).
   Still required: production key custody/delivery, in-place restore/
   migration protocol + disposable-dataset rehearsals of it, WAL/SHM +
   cross-file consistency (signed snapshot *sets* with referential
   link checks now detect drift, and capture can run under admission
   exclusion with cooperating writers refused during capture;
   coordinated point-in-time capture across stores — incl.
   non-cooperating writers — still does not exist).
6. **Security/supply chain (Workstream E, G06–G07):** keep broker/approval
   fail-closed; `models/pins.proposed.json` (32 BLOCKED, null hashes) still
   needs trusted provenance before any download/use. Independent review
   outstanding.
7. **Feature/Connect/performance (later workstreams):** read-only
   inventory/planning only; do not enable by default or expand first-release
   scope without owner decisions (owners still unassigned). Cognition
   reachability traced and docs corrected (2026-12-09): the 9 entries
   are execution-registered with empty model_path, never
   dispatch-selected by default, `candidates_for` has no production
   caller, helpers run via router/meta_orchestrator imports only.

## Rules for the next agent

- Small, safety-first, test-first increments; reproduce before fixing;
  rerun focused + broader tests; record failures/exclusions, not just passes.
- Ask the user before: protected/sensitive-file edits, pin/hash changes,
  installs, network, real models/data, migration/deletion, hardware/VM
  tests, commits/pushes/merges/deployment. Prior approvals do not carry over.
- Never present mocks/fixtures as real inference, voice, service or
  recovery behavior; never invent hashes, licenses, benchmarks or results.
- Update this file, `PHASE_1_PROGRESS.md`, the relevant findings/design
  doc, and `PRODUCTION_READINESS.md` after each increment. A gate moves
  only with evidence on one exact candidate SHA + sign-off.

## Update log

| Date | Agent session | Completed | Evidence |
|---|---|---|---|
| 2026-12-16 | Arena branch `arena/1c7ea201-rayanos-phase1` | Fixed archived evidence JSON format; added strict-format regression; applied lint-confirmed unused-import cleanup, explicit FAISS result-length checking with regression, and Ruff formatting. | Evidence regression red→green; FAISS mismatch regression red→green; focused backend/plugin/resource suites 43 passed / 4 optional skips; full local Python 3.11.2 suite 7,244 passed / 38 skipped / 1 expected Python-floor failure / 11 subtests. Ruff F,E9,B + format, Bandit, ops verify, protected hashes and unit-hardening pass; no Python 3.12 CI/hardware validation. Details: `docs/PHASE1_EXTERNAL_REFERENCE_AUDIT_PLAN_2026-12-16.md`. |
| 2026-12-09 | (this series) | Increments A+B (Gear 0.5 owned lifecycle, Gear 0 embed fallback) | 326 passed, 1 skipped (Windows fixtures) |
| 2026-12-09 | (this series) | Increment C (release copy re-list check) + Gear 0.5 persistent latch; this handoff file created | 331 passed, 1 skipped (Windows fixtures); release fix compile-only, Linux run pending |
| 2026-12-09 | (this series) | Increment D (latch in `gear05_status`), E (vector rebuild plan doc), F (feature matrix v1) | 332 passed, 1 skipped (Windows fixtures); E/F are documents, no storage/default changes |
| 2026-12-09 | (this series) | User directed: commit all Phase 1 changes directly to local `main` (no separate branches, no push). Entire dirty tree committed onto `main` | See git log on `main` for the commit SHA; verify with `git status` (clean) + focused tests |
| 2026-12-09 | (this series) | Increment G (L1 v2 by `EMBEDDER_ID`; smolLM blocked while Gear 0.5 cleanup latched), committed directly to local `main`, not pushed | 341 passed, 1 skipped (Windows fixtures, `phase1-l1v2-smollm-win-green.log`); `test_control.py::test_set_persists_via_atomic_writer` excluded on Windows (real `flock` vs loud shim) |
| 2026-12-09 | (this series) | WSL2 + Ubuntu 26.04 installed (user-requested); DNS stub fixed (public resolvers); Linux verification of increments A–C/D/G relevant suites | Release 28 passed; combined 341 passed/1 skipped; `test_control` 11 passed (Linux logs `phase1-linux-*.log`) |
| 2026-12-09 | (this series) | Broader Linux regression: full 39-file Phase 1 fileset as non-root `tester` (jq + PYTHONPATH harness fixes; first run 646/33 all env-caused, clean rerun single pass) | **679 passed, 0 failed** (`phase1-linux-phase1suite-clean.log`) |
| 2026-12-09 | (this series) | Whole-repo Linux suite + fixes: hygiene `BaseException`→`finally` (db_migration/gear0_storage/state_ops/gear05/release_prepare + subprocess timeouts), bwrap tmpfs-root remount-ro, audit clipboard/compose doubles, export-output paths, privilege-test absolute source path | Final run **6648 passed, 17 skipped, 2 failed** (both pass isolated: PATH harness + lock flake); logs `phase1-linux-{fullsuite,affected-rerun,bwrap-rerun,two-rerun}.log` |
| 2026-12-09 | (this series) | Admission writer inventory completed + machine-checked guard test (DB/lease/spawn signal scan, all systemd units, launch-path grouping; stale `celina.service` row corrected) | New inventory test 5 passed (Windows + Linux); admission cluster on Linux **125 passed** (`phase1-linux-inventory.log`) |
| 2026-12-09 | (this series) | Default-off admission-gate prototype (`celina_pkg/admission_gate.py`): enrollment/tokens, controller-claimed close, drain-gated fictional exclusion, verified reopen, review state, checksummed record recovering fail-closed; not imported by runtime paths | Prototype tests 10 passed (Windows + Linux); Linux admission+hygiene cluster **165 passed** (`phase1-linux-admission2.log`) |
| 2026-12-09 | (this series) | Cross-process admission prototype V2 (`admission_gate_xproc.py`): flock-guarded shared record/participants/active tokens, atomic admit across processes, resumable CLOSING (no auto-REVIEW on join), controller-only `prune_stale` for killed holders; readiness G03/G10/G14 evidence refreshed | Linux real-subprocess tests: xproc 3 + V1 10 + inventory 5 = **18 passed** (`phase1-linux-xproc.log`); Windows skips xproc (fcntl) |
| 2026-12-09 | (this series) | Xproc controller-crash hardening: pid-tracked ownership, dead-controller OPEN takeover via claim, mid-close death recovery to REVIEW via `recover_controller` (live pid blocks both), `refresh()` for cross-process state mirror | Linux xproc+V1+inventory **20 passed**; admission cluster regression **165 passed** (`phase1-linux-xproc2.log`, `phase1-linux-admission2.log`) |
| 2026-12-09 | (this series) | Xproc lock ordering: `maintenance_exclusion()` holds real install→writer flocks (nonblocking, reverse unwind, no re-entry), inventory doc updated for the new lease participant | Linux xproc+V1+inventory **25 passed**; admission cluster regression **165 passed** (`phase1-linux-xproc2.log`) |
| 2026-12-09 | (this series) | Xproc acquisition atomicity: admission flock held across state-check + install/writer acquisition (released before maintenance body); fault-injection subprocess test proves concurrent `enter_review` cannot interleave into the gap | Linux xproc+V1+inventory **27 passed**; admission cluster regression **165 passed**; hygiene scan clean (180 files) |
| 2026-12-09 | (this series) | Xproc root reconciliation + launcher shared-lock semantics: `expected_install_root` gate-root equality enforced at construction; shared-holder blocks maintenance until exit; shared restart lock available after maintenance while gate still EXCLUSION | Linux xproc+V1+inventory **31 passed**; admission cluster regression **165 passed** (`phase1-linux-xproc2.log`) |
| 2026-12-09 | (this series) | Selective-restart authorization prototype: single-use restart tokens (service+generation+boot+expiry bound, hashes only on disk), consume/revoke, reopen gated on outstanding tokens | Linux xproc+V1+inventory **36 passed**; admission cluster regression **165 passed** (`phase1-linux-xproc2.log`) |
| 2026-12-09 | (this series) | Journaled install-publish coordinator prototype (`install_coordinator.py` + `PHASE1_INSTALL_TRANSACTION_DESIGN.md`): prepared→publishing→committed journal around pointer flip, read-only crash classification, pre-commit rollback only, other-boot fail-closed | Linux coordinator tests **7 passed** (incl. real subprocess kill after flip); release cluster **101 passed** (`phase1-linux-coord.log`, `phase1-linux-release-cluster.log`); hygiene scan clean |
| 2026-12-09 | (this series) | Coordinator publish serialized under admission gate: `release_switch._activate_locked` split out; publish/rollback/commit_verify accept `gate=`+`controller_id=` (root-reconciled, journal+flip inside `maintenance_exclusion`); second publisher fails fast with no journal | Linux coordinator **11 passed**; release cluster **105 passed**; hygiene scan clean (181 files) |
| 2026-12-09 | (this series) | Transaction unit publication: staged unit hashes + live backups at prepare, hash-reverified apply before flip, `units_applied` journaled, restore-on-rollback, live-hash check at commit, `units_state` in recovery classification | Linux coordinator **17 passed**; release cluster **111 passed**; hygiene scan clean |
| 2026-12-09 | (this series) | Transaction data snapshots: WAL-safe online backups at prepare into `<txid>.data-snapshot/` (hashes journaled), crash-before-journal residue, hash+integrity verification at commit, rollback never restores data, `data_state` recovery classification | Linux coordinator **22 passed**; release cluster **116 passed**; hygiene scan clean |
| 2026-12-09 | (this series) | Full-protocol rehearsal (fixtures/subprocesses only): admission drain → gate-serialized publish with units+data → restart-token consumption by restarted process → revoke abandoned token → verified reopen → admissions resume | Linux coordinator **23 passed**; release cluster **117 passed** |
| 2026-12-09 | (this series) | Crash-matrix sweep: real subprocess killed at every publish hook point (data-snapshot/journal/publishing/units/pointer/before-commit) with units+data enabled; recovery classification and rollback/retry/commit actions asserted per point | Linux coordinator **29 passed**; release cluster **123 passed** (`phase1-linux-coord.log`) |
| 2026-12-09 | (this series) | Controller-death during maintenance/acquisition (SIGKILL subprocesses): OS flock release, live-pid takeover refusal, fail-closed `recover_controller` → REVIEW → reopen, fresh gate-serialized publish succeeds | Linux coordinator **31 passed**; release cluster **125 passed** (`phase1-linux-coord.log`) |
| 2026-12-09 | (this series) | Whole-protocol kill-matrix: participant killed during drain (prune then publish), publisher killed inside gate at `after_units` (rollback + reopen), restart consumer killed before consume (token outstanding blocks reopen) | Linux coordinator **34 passed**; release cluster **128 passed** |
| 2026-12-09 | (this series) | Storage ownership inventory completed + machine-checked guard (every DB opener named with root/override; every `.db` literal in storage/export modules inventoried; checkpoint fixed list enumerated; `gear0_iot` live path flagged untraced) | Guards 7 passed (Windows); Linux storage cluster **160 passed** (`phase1-linux-storage.log`) |
| 2026-12-09 | (this series) | Backup-validation harness (`backup_validation.py`): WAL-safe snapshots for every inventoried store, hash+integrity+probe verification, byte-corruption/truncation detection, existing-destination/symlink-source refusal; restore still disabled | Linux backup-validation tests pass per-store (47) within storage cluster **241 passed** (`phase1-linux-storage.log`) |
| 2026-12-09 | (this series) | HMAC-signed snapshot manifests: caller-held key file (16–1024 bytes, POSIX mode-checked, never stored with snapshot), tampered snapshot/manifest/wrong-key all fail verification, separate-process verify | Linux storage cluster **248 passed** (incl. manifest tests + POSIX world-readable-key refusal) |
| 2026-12-09 | (this series) | Sandbox restore rehearsal (`restore_snapshot_to_sandbox`): verified signed snapshot copied to separate sandbox (existing-destination refusal), restored copy re-validated, live store byte-identical; in-place restore still disabled | Linux storage cluster **251 passed** |
| 2026-12-09 | (this series) | Signed multi-store snapshot sets: per-store manifests + declared cross-store probe references, build-time inconsistency refusal, verify-time link re-checks (valid-signature drift detected), tampered member/wrong-key failures | Linux storage cluster **255 passed** |
| 2026-12-09 | (this series) | Gate-bound snapshot capture (`capture_snapshot_set`): live snapshots + set signing only inside `maintenance_exclusion`; pausing-holder subprocess proves cooperating writers refused during capture; wrong-state/wrong-controller refused before any snapshot | Linux storage cluster **258 passed**; Windows manifest tests 13 passed/4 skipped (POSIX-only gate tests) |
| 2026-12-09 | (this series) | Sandbox set-restore rehearsal (`restore_snapshot_set_to_sandbox`): verified set copied to separate sandbox (all-or-nothing destination pre-check), restored copies re-validated + links re-checked, originals untouched; validly-signed drift refused before any copy | Linux storage cluster **262 passed** |
| 2026-12-09 | (this series) | Tier B isolation machine-checked (no installer/stage/registry/unit/launcher reference, packaging deletes it, CI references dry-run-only, script self-guards pinned) + storage traces resolved (`iot.db` orphan checkpoint entry with no live owner; `token_speed` cache is distinct `token_cache/cache.db`) | Guards 13 passed (Windows); Linux storage cluster **271 passed** |
| 2026-12-09 | (this series) | Feature-matrix v2 stage audit: all 19 installer stages traced (purpose/toggles/failure behavior; Stage 00 hard-abort, `CONTINUE_ON_ERROR=true` + `default-8gb` defaults from init_defaults; Stage 60 dry-run flag noted unverified) with completeness guard test | Guards pass (Windows); Linux storage cluster **273 passed** |
| 2026-12-09 | (this series) | Per-toggle defaults audit: 77 canonical `common.sh` defaults + 4 profile-dependent toggles + orchestration pins machine-checked against matrix; undefaulted set pinned to the 3 stage-internal vars | Linux storage cluster **277 passed** |
| 2026-12-09 | (this series) | Stage 60 dry-run verification: fixture run with all opt-in toggles on — no stubbed mutating command fires, HOME byte-identical, keyd branch takes dry-run echoes; matrix Stage 60 row updated from unverified to verified | Linux stage60+dryrun suites **32 passed** (`phase1-linux-stage60.log`) |
| 2026-12-09 | (this series) | Destructive-class stages 34 (snap-removal, default-on) + 49 (mitigations-off, opt-in) dry-run proof: opted-in/default runs fire no mutating stub, HOME byte-identical; opt-out/default-off without dry-run fires no dangerous command (non-dry runtime-state `/tmp` housekeeping distinguished). Matrix rows for 34/49 updated from unverified to dry-run-verified | Linux destructive+stage60 **6 passed** (`phase1-linux-destructive.log`) |
| 2026-12-09 | (this series) | Stage 32 low-latency-kernel fixture proof: default posture (kernel off / sched_ext warn-only), xanmod dry-run echoes with zero stubs, liquorix unpinned-key fail-closed (exit 1 pre-download) + dry-run blocked warning, unknown-choice exit 1; Secure Boot detection pinned to efivars fixture. Matrix Stage 32 row updated. No kernel installed | Linux stage32+destructive+stage60 **11 passed** (`phase1-linux-stage32.log`) |
| 2026-12-09 | (this series) | Gear 0.5 latch operator surface: latch now persistent (`CELINA_GEAR05_LATCH_FILE`/`CELINA_STORAGE_DIR/gear05_latch.json`, atomic write, corrupt=fail-closed `"*"` sentinel, survives restart, daemon re-reads per check) + CLI `python3 -m celina_pkg gear05-latch status|check|recover|reset-corrupt` (no raw clear; recover needs `--verified-stopped` + silent port; never signals processes) + router status fields. Lifecycle findings doc updated. Semantics change (restart no longer clears) noted | Windows 37 passed/4 pre-existing fcntl skips; Linux **41 passed** (`phase1-linux-gear05-latch.log`) |
| 2026-12-09 | (this series) | Stages 10/20/25 fixture dry-run proof (apt/flatpak/pipx, pinned theme clones + island copy + HiDPI opt-in, extensions/gsettings/shortcuts/EasyEffects): zero stubs fire, HOME byte-identical. Fix: Stage 25 fractional-scaling no longer runs real `gsettings get` under dry-run (echo-only). Matrix rows updated | Linux **4 passed** (`phase1-linux-stages102025.log`, bash -n OK) |
| 2026-12-09 | (this series) | Stages 30/33/35 fixture dry-run proof: Stage 30 gsettings/fonts + HiDPI-merge/uinput opt-in echoes; Stage 33 SATA-probe fixture dry plan + opt-out; Stage 35 zram/sysctl/QoS/slice/fstrim/oomd/user-drop-in echoes — all zero stubs, HOME byte-identical. No stage changes needed (all writes helper-routed earlier) | Linux **5 passed** (`phase1-linux-stages303335.log`) |
| 2026-12-09 | (this series) | Stages 40/45/46 fixture dry-run proof: Stage 40 defaults + all-continuity-opt-ins (flatpak/apt/autostart/shairport/UFW-LAN echo-only; openssl/modprobe unreachable); Stage 45 defaults + Distrobox/Snapper(non-btrfs warn-only)/Ulauncher/gnome-indexer; Stage 46 no-profile skip + seeded-profile echo-only user.js/Ozone/VA-API + opt-out — all zero stubs, HOME byte-identical | Linux **7 passed** (`phase1-linux-stages404546.log`) |
| 2026-12-09 | (this series) | Stages 50/55/61 fixture dry-run proof: Stage 50 PPD/TLP + charge-limit/VA-API/SafeSleep echoes, TLP+S0ix+silent-boot opt-ins, unknown-backend recorded fail; Stage 55 advise-only TPM/LUKS + all-off opt-in gates refuse + biometrics/parental/DNS/vault opt-in echoes; Stage 61 timesnap btrfs-only skip, Snapper-owns-timeshift, warn-only snapper verify, self-heal opt-in — all zero stubs, HOME byte-identical. **Stage dry-run sweep now covers 16/19 stages** (remaining: 00 preflight gates, 70 celina feature, 99 verify — different by nature: gate/verify scripts, not mutation stages) | Linux **8 passed** (`phase1-linux-stages505561.log`) |
| 2026-12-09 | (this series) | Stages 00/99 gate+verify fixtures (ARCH gate hard-abort pre-everything, logged MACUBUNTU_SKIP_GATES overrides, real parity gate pass, fake-python3 PYTHON gate + logged override; Stage 99 read-only probes, dry preview exit 0 despite required failures, banner non-dry only). **Stage dry-run sweep complete for all mutation/gate/verify stages (18/19; 70 covered by its own suites)**. Full Linux storage-cluster regression incl. all session suites **365 passed** | Linux **6 passed** (`phase1-linux-stages0099.log`); cluster **365 passed** (`phase1-linux-storage.log`) |
| 2026-12-09 | (this series) | Whole-repo Linux suite re-run + triage of 4 failures (6875 passed): module-boundary manifest regenerated in WSL for the 4 Phase 1 prototype modules (296 total/140 optional, POSIX root); backup-destination connects in `backup_validation`/`install_coordinator` routed through `init_production_db` with journal converted back to DELETE (single-file evidence format preserved); `test_real_pytest_smoke` confirmed PATH-environment (`pytest` missing from tester PATH in that script), passes with venv on PATH. Affected suites rerun **134 passed** | Linux whole repo **6875 passed, 4 failed→fixed, 17 skipped** (`phase1-linux-fullsuite.log`, `phase1-linux-triage-rerun.log`) |
| 2026-12-09 | (this series) | Readiness-tracker consistency audit: `PRODUCTION_READINESS.md` updated to current identity (local `main` @ `415872b`, 49 ahead, clean, not pushed), latest-evidence bullet (6875 whole-repo / 365 cluster / 134 triage rerun), persistent latch+CLI wording, and G01/G02/G03/G04/G10/G14 evidence cells; older numbers marked superseded. G07 re-verified by execution (32/32 BLOCKED, null hashes). **All 16 gate statuses unchanged — 0 PASS** | Doc-only; facts verified by git/json execution |
| 2026-12-09 | (this series) | Stage 70 fixture dry-run proof (final stage): unconditional `install.sh --check-upgrade` proven read-only (exits before staging at line 198), slice/XDG/ollama-pull dry echoes with the real standalone installer `--dry-run` executed, voice opt-in + OLLAMA_MODEL override, `ENABLE_CELINA=false` top-gate exits before any installer invocation — zero stubs, HOME byte-identical. **Stage dry-run sweep complete: 19/19 stages fixture-verified** | Linux **3 passed** (`phase1-linux-stage70.log`) |
| 2026-12-09 | (this series) | Cognition per-module verification: traced all 9 registry specialists to backing modules, manifest classes, exact AST importer sets, and router reachability (`CELINA_ESCALATION=orchestrator` default-off; `evolution`/`embodied` have zero production importers); fallback behavior fixture-executed per module (tom all-None, narrative pass-through, causal neutral/combined, verifier default-deny, embodied double-gate, evolution window/threshold, reactree pure, world-model identity, orchestrator no-brain + verifier block). Doc `PHASE1_COGNITION_MODULES.md` + guard test (13 tests) | Windows 10 passed/3 fcntl-skips; Linux **13 passed** (`phase1-linux-cognition-modules.log`) |
| 2026-12-09 | (this series) | Legacy L1 retirement prototype (`celina_pkg/l1_retirement.py`, default-off, not wired in): classify (fail-closed) → explicit confirm → WAL-safe validated quarantine snapshot + prepared manifest → transactional DROP with in-txn verification (rollback on mismatch) → best-effort VACUUM → post-verify/completed manifest; idempotent; restore refuses unconfirmed/diverged (post-retirement writes)/uncheckpointed-WAL and replaces only via verified temp copy. Doc `PHASE1_L1_RETIREMENT.md`; readiness G13 updated. Admission-window obligation remains caller's (documented, not enforced by prototype) | Windows 11 passed incl. sqlite-connect guard; Linux **59 passed** (`phase1-linux-l1-retirement.log`) |
| 2026-12-09 | (this series) | HMAC key-custody design + guards: `key_fingerprint`/`key_id` recorded in single+set manifests (backward/forward compatible), CSPRNG `generate_key_file` (create-exclusive, 0600 POSIX, no-overwrite, size bounds); custody doc (threat model, symmetric-HMAC honesty, separation/rotation/revocation/loss procedures, Windows ACL caveat). Module manifest regenerated in WSL for `l1_retirement` (297 total) | Windows 76 passed; Linux **85 passed** (`phase1-linux-key-custody.log`), boundary **26 passed** |
| 2026-12-09 | (this series) | Full storage-cluster regression incl. all session suites **390 passed** (2 inventory-guard failures found+fixed: `l1_retirement.py` added to storage-ownership + writer-inventory docs with accurate classification). Endpoint-binding feasibility recon: no llama-server binary or `.gguf` exists anywhere in the checkout (`models/` = pins/docs only) — proof remains blocked on G07 pinning + authorized hardware, recorded in lifecycle findings; matrix Gear 0 row updated for retirement prototype | Linux cluster **390 passed** (`phase1-linux-storage.log`) |
| 2026-12-09 | (this series) | Whole-repo suite re-run at current HEAD: **6910 passed, 17 skipped, 1 failed** — the failure was a hygiene-gate `except BaseException` in the new `generate_key_file`, refactored to try/finally (the repo's established pattern); targeted rerun (hygiene + key-custody + backup-manifest) **30 passed**. Readiness counts updated (6910/390). Note: full suite not re-run after the one-line fix; targeted rerun covers the failing test and all direct consumers | Linux whole repo **6910 passed** (`phase1-linux-fullsuite.log`), hygiene rerun **30 passed** (`phase1-linux-hygiene-rerun.log`) |
| 2026-12-09 | (this series) | Full whole-repo suite re-run after the hygiene fix at HEAD `107ef19`: **6911 passed, 17 skipped, 0 failed** — clean full green replaces the targeted-only caveat above. Readiness counts updated to 6911 | Linux whole repo **6911 passed** (`phase1-linux-fullsuite.log`) |
| 2026-12-09 | (user-approved) | Approval bundle executed within bounds (1B 2A-diff-first 3B 4C 5A 6C 7C 8C 9C 10B 11A 12C 13-undecided 14B 15C 16A 17C): verified main @a5425ef clean/58-ahead/not-pushed; Q3 enrollment DESIGN doc (env-gated hook in protected config.py, fail-closed, pin procedure — no code changed); Q5 token delivery/binding DESIGN doc (file-inbox recommended, binding rules, polkit helper for system services — no code changed); Q11 pinning RESEARCH (metadata-only HF/GitHub API, no downloads): 8 pins resolved with SHA-256/size/revision (filename corrections required), 4 not-present-as-pinned, 20 gated 401, llama.cpp latest release has no binary assets; `pins.proposed.json` UNCHANGED pending sign-off. Q2 D-06: most checklist items already fixed in current source; remaining real gaps (ydotool.service user unit, celina-self-heal.service, ~14 stage-installed /etc files, bluetooth edits note) drafted as temp-copy diff (bash-n/py-compile clean) — **presented for approval, NOT applied** | Docs/research committed locally; no push/downloads/wiring/keys/VM |
| 2026-12-09 | (this series) | VM/power-loss/hardware evidence PLAN (`PHASE1_VM_EVIDENCE_PLAN.md`, design only, nothing executed): evidence-identity requirements, prerequisites P1–P4 (D-06 uninstall fixes, G07 pinning, per-step approval, D-04 waiver), claim→procedure map V1–V15 (installer/gates/kernel/destructive stages, real Gear 0.5 lifecycle+endpoint-binding artifacts, admission+coordinator crash/power-loss matrix, latch across reboot, backup/L1/key drills, cognition/voice/D-Bus) with pass criteria + gate mapping + phased sequencing; complements existing G4 checklist/harnesses without duplicating them. Guard test pins V1–V15/P1–P4/disclaimer/referenced-path existence; readiness G11 pointer added | Windows guard **2 passed** (text-only); no VM execution claimed |
| 2026-12-09 | (this series) | Cognition reachability trace: 9 entries execution-registered with empty model_path, never default-dispatched, `candidates_for` uncalled in production, helpers via router/orchestrator only; stale registry/dispatch/README/matrix docs corrected | Characterization tests 5 passed (Windows); Linux registry/dispatch/cognition suites **489 passed** |
| 2026-12-09 | (this series) | Non-cooperating-writer capture boundary proven: gate-ignoring subprocess mutates traces between per-store snapshots during gate capture (unblocked), signed-set build refuses the torn combination | Linux storage cluster **263 passed** |
| 2026-12-09 | (this series) | Strict served-model identity: `LlamaServer.served_model_strict()` (duplicate-key rejection, conflicting-field and multi-model ambiguity refused) preferred by Gear 0.5 over lenient parsing, whose last-wins/first-wins behaviour is pinned by characterization tests | Windows strict+lifecycle 34 passed/4 skipped; Linux llama/gear05 suites **203 passed**; hygiene clean |
| 2026-12-09 | (this series) | Latch operator recovery helpers: port-silence verification (refusal or repeated loopback timeout; non-loopback timeouts fail closed) + `recover_latched_worker` requiring explicit operator verification, procedure documented in findings | Windows lifecycle 29 passed/4 skipped; Linux llama/gear05 suites **207 passed** |
| 2026-12-09 | (this series) | Gear 0 tokenizer-contract investigation: no ONNX artifacts locally, all 3 models BLOCKED/unpinned, zero tokenizer machinery; extract status/docstring corrected to regex-only truth (session never opened) | Windows gear0 fallback tests 11 passed; evidence protocol in `PHASE1_GEAR0_TOKENIZER_CONTRACT.md` |
| 2026-12-09 | (this series) | Legacy migration planning prototype: read-only layout classification (legacy-only/partial/managed-only/mixed/neither + identities), step plan with cutover hard-disabled, publish-into-legacy refusal preserved (journal aborted-not-flipped, legacy byte-untouched) | Linux coordinator **37 passed**; release cluster **131 passed** |
| 2026-12-09 | (this series) | Legacy retirement/cutover prototype behind explicit opt-in: identity-verified journaled move-aside + restore, `execute_legacy_migration` (retire → gate-serialized publish → auto-restore on failure), retirement recovery classifier | Linux coordinator **42 passed**; release cluster **136 passed**; hygiene clean |
| 2026-12-09 | (this series) | Gear 0 read-only investigation (owner-approved fixture scope): determinism across hash seeds verified, onnxruntime not loaded by gear0 import, `_onnx_session` dead code (zero callers); measured cosines (identical 1.0000001 float32 overshoot, collisions structural — distinct tokens tok8/tok16 cosine 1.0); **cross-encoding asymmetry found** (JSON-stored→float lookup hits, float-stored→numpy-less lookup misses); corrupt rows silently skipped; legacy rows never read. Findings doc `PHASE1_GEAR0_INVESTIGATION.md`; fix proposal (numpy-less float decode + skipped-row telemetry) presented diff-first, NOT applied | Disposable tmp DBs/subprocesses (WSL venv); no code/DB/pin changes |
| 2026-12-09 | (owner-directed) | Documentation corrections per owner review: completion audit reworded (“substantial fixture work is complete; remaining coverage and local work are not fully established” replaces fixture-complete/every-item claims; 6911 attributed to `107ef19` tree, explicitly not regression-free proof); uninstall audit corrected (snapshot recoverability = verify-per-snapshot only; ops markers downgraded to installer attestation with provenance review; race-free claim withdrawn; exact loop counts 41/23/29; garbled paragraph fixed; manifest non-atomicity noted); pinning research 401s reworded as unresolved access failures (no token requested/stored) | Docs only, still uncommitted pending approval |

Working-tree SHA-256 at last update (not a candidate): `gear05.py`
`9bcdd7745a977c828d9657d225f2a51aa31fc75f7341dc20bb7d4cfcd5da8c62`,
`gear0.py`
`80e7059a6bf99f7f30b8a704e1a131ebafa734673bfad47b823d99e30d65be02`,
`router.py`
`290420c0d233620e28c6580d5a3f0fd15e5f51bc91d870708121293e9437da91`,
`release_prepare.py`
`ee1d2898a41464c4e18da6287da1ea60e7c9200bbaac5d9a44a0b8395b078f2a`;
protected pins verified 6/6 at that time. Commits land directly on
local `main` (never pushed without explicit instruction); use
`git log origin/main..HEAD` for the local-main commit list.

## 2026-12-17 follow-up — PR #27 Groups A+B CI failure

- Reproduced the failed `python3 tools/test_critical_a_b.py` step: the B1 regex flagged `shutil.rmtree` in `celina_pkg/plugins/installer.py` (15 PASS, 1 FAIL, 2 SKIP).
- Review found a real TOCTOU exposure in the installer: validation was path-based, then copying used `shutil.copy2`, allowing a source entry changed to a symlink between those stages to be followed. Replaced the copy path with no-follow directory/file-descriptor traversal, regular-file and hard-link checks, metadata/stability verification, and copied-manifest equality. Cleanup remains restricted to the installer-created private staging directory.
- Added race-swap and hard-link regression tests. Reproduced race test failed before fix; afterward `macubuntu/tests/test_plugin_manifest.py`: **18 passed**. Critical A+B script: **16 PASS, 0 FAIL, 2 documented SKIP**. `py_compile` and `git diff --check` pass. Minimal pytest target warns that optional asyncio/timeout plugins are absent.
- This follow-up is currently uncommitted/unpushed. PR #27 still points to `25591d975bdd94cae9d2f84e0965418e877333b0` and remains OPEN/UNSTABLE; do not claim the CI failure is cleared until the new commit's GitHub checks complete. Not merged or deployed. Overall Phase 1 release verdict remains NOT RELEASE-VERIFIED / NO-GO.

### 2026-12-17 CI update: follow-up P0 gate

- Pushed commit `d8340aa020411136717ddf70c0951c37263a0d79`; on that SHA, Celina CI's previously failing Groups A+B step passed. The workflow then failed on `Run P0 regression tests`, specifically P0-02. Downloading the Actions log again returned EOF; job JSON identified the exact failed step and local reproduction showed P0-02's older broad regex rejected the same private-stage cleanup.
- Updated P0-02 to apply the identical narrowly scoped staging-cleanup exception as B1. Local checks now: P0 regression **14 PASS, 0 FAIL, 3 SKIP** (unprovisioned-host storage checks); Groups A+B **16 PASS, 0 FAIL, 2 SKIP**; plugin manifest **18 passed**; Ruff selected lint and format checks pass; `git diff --check` passes.
- Committed and pushed the P0 gate adjustment as `4ba8dbf99c6e6bd3b3b5dedf04dca6013bc9f277`. PR #27 remains OPEN; checks for this SHA were queued/in progress at last observation, so the latest fix is not CI-verified yet. Earlier SHA `d8340aa` passed Groups A+B but failed P0-02. No merge/deploy; release status remains NOT RELEASE-VERIFIED / NO-GO.

## 2026-12-16 completion/reconciliation status

- The local checkout has been fast-forwarded (same branch, no branch switch) to fetched PR head `b96376555c3fb2137a962596829c707eb25e243d`. The earlier dirty workspace is preserved in `stash@{0}`; it was not blindly reapplied because its files overlap with the remote PR and merged `main` changes. No commit or push was made in this continuation.
- Safe verification on Debian 12/Python 3.11.2 with temporary pytest 9.2.0 and NumPy 2.4.6: focused nine-file Celina suite **114 passed, 4 skipped**; Groups A+B **16 PASS / 2 documented SKIP**; P0 **14 PASS / 3 unprovisioned-storage SKIP**; lazy-import audit **41 modules, 0 violations**; lazy-import unit tests **7 passed**. Ops verifier exit 0 with host gates skipped; protected hashes 6/6; systemd unit hardening review pass.
- The plugin installer now uses no-follow descriptor traversal and `TemporaryDirectory` cleanup. Strict B1/P0 scans are retained. The lazy-import allowlist includes `stat`.
- Ubuntu/real-host test list and required evidence: `docs/UBUNTU_VALIDATION_REQUIRED_2026-12-16.md`. The local host is Debian, not a supported Ubuntu target; no live installer, root operation, user data, real model, or hardware test was run.
- PR #27 remains OPEN and BEHIND `main`. Previous Celina CI and baseline runs passed at SHA `c732341cfdfdc1d3a5714eb6e1fe3f0a3062476e`; checks for current head `b963765...` were queued at last observation. Release status remains **NOT RELEASE-VERIFIED / NO-GO**. No merge/deployment authorized or performed.

### Follow-up after report publication

The documentation package was committed and pushed on the same branch as `64d5ddbd0c5ed197893142a26f004f2f1c4a373e`. Current PR head is that SHA; GitHub reports it BEHIND `main`, and checks were still queued when last checked. This supersedes the immediately preceding sentence claiming no commit/push was made in the continuation. No PR merge or deployment was performed.
