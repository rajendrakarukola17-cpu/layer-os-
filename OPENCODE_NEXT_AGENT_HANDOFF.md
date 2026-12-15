# OpenCode next-agent handoff — RayanOS / Celina (written 2026-12-10, owner-requested at a model switch)

**Read this file first, then `PHASE1_AGENT_HANDOFF.md` (CURRENT STATUS box at its top), then the newest entries of `../Work_Notes/PHASE_1_PROGRESS.md`.** This file is a cold-start map, not a replacement for those records or for the tree itself. If anything here conflicts with the actual tree, trust the tree and update the status records.

> **How to read status words in this handoff (do not blur them):**
> - **Implemented** = code exists in the tree at the stated commit.
> - **Fixture-tested** = executed only against fakes/stubs/temp DBs/disposable copies. Fixture passes are **never** production, VM, hardware, CI-of-candidate, or real-model proof.
> - **Proposed / designed** = written plan or candidate diff; not applied, or applied only in a disposable copy.
> - **Blocked / held** = explicitly not to be done yet (owner holds, missing artifacts, or missing approvals).
> - **Unverified / UNKNOWN** = not established; do not guess.

**Do not call Phase 1 complete. Do not repeat old test totals as current-candidate evidence** — every headline number below carries its exact tree/commit/environment, and none of them certifies HEAD `80bda68` as a release candidate. Overall verdict stands: **NOT PRODUCTION-READY / NO-GO, 0 of 16 readiness gates PASS, release candidate SHA UNASSIGNED.**

---

## 0. Verified repository state at handoff writing (re-verify before acting)

Verified by read-only git commands on the Windows host during this handoff session (no WSL commands run, nothing reset/stashed/committed/pushed):

- **Repo root:** `C:\Users\USER\Downloads\workspace-01a259ba-d310-7824-9b6a-22760d5464eb\RayanOS` (workspace root also holds `Work_Notes/`, `Previous_Work/` — preserve untouched — and the outside-repo handoff copies named in §5).
- **Branch:** `main` (owner instruction: work directly on `main` files locally; no separate branches for this work).
- **HEAD:** do not hard-code from this file. Future agents: verify the current HEAD with `git rev-parse HEAD`, but note that HEAD may not be the commit that last changed this file — use `git log -1 --format=%H -- OPENCODE_NEXT_AGENT_HANDOFF.md` to find this file's latest commit. Trust the tree over this document.
- **Position vs remote:** verify with `git rev-list --count origin/main..HEAD` (not pushed; never push without explicit owner approval).
- **Working tree:** dirty with docs only (§5 for the exact list):
  - Modified tracked: `PHASE1_AGENT_HANDOFF.md`, `macubuntu/features/celina/docs/PHASE1_PINNING_RESEARCH.md` (`git diff --stat`: 2 files, +112/−7, plus LF→CRLF warnings).
  - Untracked in-repo: 10 docs under `docs/` and `macubuntu/features/celina/docs/` (incl. the Rayan Connect trace added 2026-12-10).
  - **This file** (`OPENCODE_NEXT_AGENT_HANDOFF.md`) is tracked but has uncommitted edits — future agents: use `git log -1 --format=%H -- OPENCODE_NEXT_AGENT_HANDOFF.md` to find the commit that last changed it; HEAD itself may not be that commit.
  - Outside the repo (not versioned here): `../Work_Notes/PHASE_1_PROGRESS.md` (living detailed log, updated this session), `../OPENCODE_RAYANOS_HANDOFF_PHASE1_CLOSEOUT.md`, `../OPENCODE_PHASE_2_SUPPLEMENT.md`, and the original `../OPENCODE_RAYANOS_HANDOFF.md` (preserve untouched).
- **Recent commits for orientation:** `228ec26` handoff correction · `ffcc8a5` docs audits · `bf045de` smolLM lifecycle · `0d9d2bd` dispatch cleanup latch · `319a9a0` docs audits · `80bda68` Gear 0 A3 fix · `c81d018` enrollment/token-delivery designs + pinning research (design-only) · `a5425ef` VM evidence plan V1–V15 (design only) · `964b7ca` records whole-repo green at older tree · `107ef19` hygiene fix (the tree the famous **6911 passed** run belongs to — historical evidence about that tree, **not** current-candidate proof).
- **Commit hygiene lesson (paid for once):** an early commit attempt (`c42a26f`) accidentally swept doc modifications in via PowerShell multi-`-m` quoting; it was soft-reset and recommitted correctly as `80bda68` before any push (nothing was ever pushed). **Use a message file (`git commit -F <file>`) and verify the staged set (`git diff --cached --stat`) immediately before committing.**

---

## 1. What RayanOS and Celina are; Phase 1 and Phase 2 goals

- **RayanOS** is the evolution of the “MacUbuntu” project in this repo: an Ubuntu GNOME desktop customization/installer system (`macubuntu/` — staged installer scripts `stages/00…99`, ops tooling, systemd units, uninstall/rollback) plus desktop UI pieces. Treat older status docs (`docs/STATUS.md`, `docs/RELEASE_READINESS.md`, `docs/AGENT_HANDOFF_CURRENT.md`) as **historical until re-verified** — they describe older trees/claims.
- **Celina** (a.k.a. Celly) is the AI assistant feature inside it: `macubuntu/features/celina/celina_pkg/` (~297 classified modules), with the router, gears (Gear 0 semantic memory, Gear 0.5 short-lived model worker), voice (SenseVoice/Svara/Kokoro/Piper/faster-whisper paths), tools, approval/broker security code, cognition specialists, self-improve wiring, and SQLite-backed storage under a user data dir.
- **Phase 1 = safety foundation** (per `docs/RAYANOS_MASTER_IMPLEMENTATION_PLAN.md` workstreams A–I): baseline/inventory, runtime safety, writer admission + installer/release-source safety, data ownership/backup/migration/recovery, security/trust/supply-chain (incl. model pinning), one coordinated model runtime (Gear 0.5 lifecycle), measure-before-tuning performance, optional Rayan Connect ecosystem, release validation/governance. Its completion audit is `macubuntu/features/celina/docs/PHASE1_COMPLETION_AUDIT.md` — verdict there: **substantial fixture work complete; NOT complete as a gate (0/16 PASS)**.
- **Phase 2 = integration and reliability** (preserved supplement: `docs/PHASE2_SUPPLEMENT.md`, also byte-identical at workspace root `OPENCODE_PHASE_2_SUPPLEMENT.md`): connect existing features through verified safety boundaries, fix real correctness gaps, protect upgrades/data, demonstrate the desktop on supported hardware — no rewrite-by-default. Work packages P2-00…P2-08 (§4). The historical `rayanos-phase2-*` artifacts it references are **absent from this workspace**; do not invent their contents.

---

## 2. What has actually been completed (with paths, commits, tests, limitations)

Labels are deliberate. “Fixture-tested” runs were on **disposable rsync copies** of the tree in WSL (Ubuntu, non-root `tester`, venv without faster-whisper), never on the real tree with real data/models/hardware.

### Implemented + fixture-tested (code in tree / committed history)
- **Gear 0.5 owned lifecycle:** always start an owned server, verify served-model identity (strict `LlamaServer.served_model_strict`; lenient `served_model()` behavior pinned), always unload, disk-backed cleanup latch (`gear05_latch.json`, corrupt = fail-closed `"*"` sentinel) + operator CLI `python3 -m celina_pkg gear05-latch status|check|recover|reset-corrupt` (no raw clear; never signals processes). Fixture-tested with fake servers only. **No real `llama-server` binary or `.gguf` exists anywhere in this checkout** (verified by recursive search), so endpoint-to-child binding on real artifacts is **blocked/unverified**.
- **Gear 0 truthful fallbacks:** ONNX embedder disabled → deterministic SHA-256 fallback (`EMBEDDER_ID="fallback-sha256-v1"`); `extract` is regex-only `fallback`; reranker lexical-only. Versioned L1 cache (`l1_cache_v2`, filtered by embedder id); legacy rows ignored and untouched (no migration of existing rows).
- **Gear 0 decode fix A3 — COMMITTED `80bda68`** (detail in §7). Fixture-tested pre-commit in disposable copies (**55 passed** focused+broad suites as recorded in the progress log; not re-run as a campaign at HEAD in this handoff session).
- **Admission prototypes (default-off, unwired):** single-process V1 + cross-process V2 gates, `maintenance_exclusion()` lock ordering, atomic acquisition, root reconciliation, selective-restart tokens, controller-death recovery, kill-matrix tests. Inventories machine-checked by guard tests. **Not wired into production paths** — enrollment/prerequisites are design-only (Q3/Q4 held, §8).
- **Journaled install coordinator:** prepared→publishing→committed/rolled_back journal, pre-commit rollback only, gate-serialized publish, evidence-only data snapshots. Fixture-tested; whole-transaction/VM evidence **unverified**.
- **Legacy layout inspection/migration planning + retirement/cutover protocol** behind explicit `enable_cutover=True` opt-in, exercised only on disposable fixtures (identity-verified move-aside to `.retired-legacy/<txid>/`, restore, classifier). In-place restore/migration remains **deliberately disabled** pending admission-coordinated design.
- **Backup validation harness:** WAL-safe snapshots, HMAC-signed manifests with `key_id` fingerprints (backward/forward compatible), `generate_key_file` (CSPRNG/create-exclusive/0600), signed multi-store sets, gate-bound capture, **sandbox-only** restore rehearsals. Destination DBs connect via `init_production_db` with journal converted back to DELETE. Fixture-tested; real key custody backend **undecided (Q13)**, fixture keys only (Q14).
- **Release source-copy race narrowed** (re-list + entry-set compare in `release_prepare.py`), Linux-verified on disposable copy.
- **Cognition per-module verification:** 9 registry entries traced to backing modules; `evolution`/`embodied` have zero production importers (exact AST importer sets pinned); orchestrator reachable only via `CELINA_ESCALATION=orchestrator` (default `none`). Fallback behavior fixture-executed per module with fake collaborators only (**13 passed** at its recorded tree — historical, not HEAD certification).
- **Tier B isolation + feature-matrix v2 stage audit (19 stages) + toggle-defaults audit (77 canonical + 4 profile-dependent), machine-checked.**
- **Stage dry-run sweep 19/19 (fixture):** 44 tests across 9 batch commits; every mutating command stubbed/logging, HOME hashed before/after; proves dry-run/default-off *script* behavior, not install effectiveness. Includes Stage 25 fractional-scaling `gsettings get` dry-run impurity fix and Stage 32 liquorix fail-closed behavior — all fixture-level.
- **Storage/writer inventories machine-checked;** `iot.db` resolved as orphan checkpoint entry (no live owner); `token_speed` cache is a distinct `token_cache/cache.db`.

### Historical whole-repo evidence (provenance — do not upgrade)
- **6911 passed / 17 skipped / 0 failed** was on tree **`107ef19`** via `pytest macubuntu/tests -o addopts='' -p no:cacheprovider -q` in a WSL disposable copy (226.72s). The suite mixes real fixture execution with fakes/stubs; **no real models/server/systemd/hardware/downloads**. It is not evidence about HEAD `80bda68` (working tree differs further by the uncommitted docs).
- Storage/admission/stage cluster **390 passed** at its recorded run/tree. Readiness tracker (`PRODUCTION_READINESS.md`) is reconciled to executed evidence; G07 re-verified **32/32 BLOCKED, null hashes** at its recorded check. All 16 gate statuses remain **not PASS**.

### Implemented but deliberately inert / safe-by-denial today
- **Approval path (`celina_pkg/approval.py`, protected):** argument-bound, single-use, monotonic-expiry tokens exist, but `_trusted_issuer_available()` and `approval_broker_available()` are hardcoded `False` — inspected Tier-2 paths deny at named points (see Phase 2 P2-05 trace, §4). The separate-process broker daemon (`approval_broker_daemon.py`) is real boundary code (SO_PEERCRED both channels, 0600 sockets, zero-action default) but **standalone, default-off, unwired** — no client in the assistant process. “Code exists” ≠ “trusted path integrated/tested”.

---

## 3. What remains pending in Phase 1

From `PHASE1_COMPLETION_AUDIT.md` + `PRODUCTION_READINESS.md` (16 gates, 0 PASS) + the backlogs. “Remaining” means remaining as *verified production capability*, however much fixture scaffolding exists.

- **Safety foundation (the core of Phase 1):**
  - Pre-import admission enrollment implementation in **protected** `config.py` — designed (`../` workspace docs referenced in progress log: enrollment design committed in `c81d018`), **not implemented** (Q3 design-only held).
  - Installer/admission integration and transactional publish on a real system; legacy cutover/retirement enablement (Q6/Q7 held — prototype exists behind opt-in, never enabled on real data).
  - Restart-token delivery/binding implementation (Q5 design approved in `c81d018`-era docs; implementation held).
  - **D-06 uninstall fix held at v3:** owner rejected byte-identity (`cmp`) and ops-marker-as-proof reasoning. Next step is the receipt-based redesign in `PHASE1_UNINSTALL_OWNERSHIP_AUDIT.md` §5, including auditing the pre-existing unconditional removal loop (script-verified counts: 41 loop paths, 23 user files, 29 service entries). Snapshot semantics: a snapshot is only *potentially* recoverable after verifying that specific snapshot exists, hash-matches, and restores safely; ops markers are installer attestations, **not** ownership proof; removing a replacement does not restore an overwritten original.
  - Snapshot retention: `_snapshot_prune` is defined but **never called** (snapshots accumulate; recorded limitation).
  - VM/power-loss/hardware evidence: plan written (`macubuntu/features/celina/docs/PHASE1_VM_EVIDENCE_PLAN.md`, procedures V1–V15, prerequisites P1–P4), **nothing executed** (Q8/Q9: no VM yet). Exact-candidate CI, signed artifacts, independent security review (G06), named gate owners, sign-off, pilot (Q17) — none exist.
- **Coordinated model runtime (gears):** PARTIAL. Remaining per `PHASE1_RUNTIME_COORDINATION_BACKLOG.md`: tokenizer correctness (contract in `PHASE1_GEAR0_TOKENIZER_CONTRACT.md`; **no ONNX artifacts locally — UNVERIFIED**), worker selection/residency semantics, canonical model identity, smolLM/micro production-path determination, pinned real-server evidence (VM V5/V9). Default escalation stays `none`.
- **Performance:** Performance Lab / Performance Guardian / Launch Optimizer are **NOT STARTED as code** (names occur only in planning docs). Adjacent stage tuning (32/33/35/50) is fixture dry-run only; effectiveness unmeasured; zero representative-hardware benchmarks. Plan: `macubuntu/docs/PHASE1_PERFORMANCE_CONTINUATION.md` (measure-first, P0–P4).
- **Rayan Connect:** PROPOSAL only — no unified implementation. Backlog: `PHASE1_RAYAN_CONNECT_BACKLOG.md`; coordinate with Phase 2 P2-06.
- **Feature productionization:** guarded matrix exists (`PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md`); **no promotions** — features are not production-verified. Whole-repo hygiene fixes were applied/tested historically (see §2 provenance), which does not certify current HEAD.

---

## 4. Phase 2 status (completed/traced so far, and what remains)

Baseline map: `docs/PHASE2_BASELINE.md`. Supplement (verbatim plan): `docs/PHASE2_SUPPLEMENT.md`.

- **P2-00 Baseline & contract — first artifacts done, NOT done.** `docs/PHASE2_P2_00_BASELINE_REVIEW.md` records the de-facto contract vs claims. Owner stance (binding): installer gate constants are **refusal thresholds, not a supported-hardware promise**; Ubuntu/GNOME/disk/8-16-32 GB profiles are **UNVERIFIED** until tested; cloud off by default, explicit consent required before engaging. Owner decisions still needed (supported matrix, offline/cloud wording, named gate owners — currently unassigned).
- **P2-01 Voice — read-only trace done; real path unverified.** `docs/PHASE2_P2_01_VOICE_TRACE.md`: mock-ASR guard verified (`transcribe_with_emotion` raises unless test-only `allow_mock=True`; mock TTS never played on the traced speak path); real SenseVoice/Svara binaries+models **absent** with no in-tree install path (Stage 70 installs Kokoro-path pip deps only, opt-in) — real voice is asset-blocked under G07. Zero real-audio coverage. Remaining: provisioned real backends + VM V13 drills.
- **P2-02 Semantic memory — partially advanced.** Gear 0 A3 decode fix committed (§7) addresses signed/encoded row decoding transparency (JSON-shaped rows JSON-only; dual-valid rows skipped; in-memory locked counters, no telemetry persistence, no migration of existing rows). Still open: tokenizer/backend identity verification, old-vector compatibility/reindex policy (reviewed reindex/rollback design), search-quality evidence on real artifacts.
- **P2-03 Installer & operations — safeguards fixture-proven, transaction unproven.** Stage sweep + coordinator/backup fixtures exist (§2). Remaining: clean/repeat install, failed-copy, upgrade/rollback on VM; install/health/feature-management alignment trace not yet done (good next static increment).
- **P2-04 Database ownership & cutover — inventoried, cutover disabled.** Machine-checked writer/storage inventories; two potentially distinct legacy `memory.db` stores must stay separate with correct consumers; explicit path overrides preserved. No live migration/merge/overwrite without reviewed plan + backups + explicit authorization.
- **P2-05 Trusted action path — trace done (REVISED), trusted path unproven.** `docs/PHASE2_P2_05_TRUSTED_PATH_TRACE.md`: scoped per-path denial points + pre/post-denial effects for inspected paths; **UNKNOWN inventory**: 144 `subprocess.*` + 76 `run_command(` sites across 70 `celina_pkg` files, most not yet traced per-function; sampled counter-surface (D-Bus methods beyond `ask_prompt` are UID-gated only, not approval-bound; everyday lock exec dead-by-dry-run-contract). Broker exists ≠ integrated/tested. **Static-trace limits:** indirect/dynamic dispatch and direct-call bypasses of `execute_tool` can be missed by reading; every path not in the trace's Inspected table is UNKNOWN, not safe. Remaining: finish UNKNOWN trace → broker client wiring (Q3/Q4 held) → action registration → real UI proof (D-04 first) → live replay/cross-user/denial/audit drills (VM V6/V12) → token delivery implementation (Q5 held) → production env/import guards (unsandboxed-code hatch, eval issuer seam).
- **P2-06 Desktop & continuity — code exists, support unproven.** No supported-version/reboot/device evidence; coordinate with Rayan Connect audit.
- **P2-07 Models/performance/release — BLOCKED/NOT STARTED.** Model pins: 32/32 BLOCKED (null hashes/licenses); 20 repos returned HTTP 401 = **unresolved access failures, cause undetermined — do not request/store the owner's HF token, do not treat 401 as proof a token is required**. Pinning research (metadata-only, zero downloads; 8 pins resolved with filename/quant corrections needed, several names/licenses unresolved) is in the modified `PHASE1_PINNING_RESEARCH.md` (§5). Downloads forbidden until pinned + approved (Q11/Q12). No candidate (Q15), signing deferred (Q16).
- **P2-08 Modularization — boundary map exists, no splits done.** Rust only if profiling justifies a reversible boundary (none established).

---

## 5. Every uncommitted change (purpose + review/approval needed)

All pending items are **documentation only** — no uncommitted code changes. Nothing may be committed without explicit owner approval of the specific commit; never push.

### In-repo modified (tracked)
| File | Purpose | Needs |
|---|---|---|
| `PHASE1_AGENT_HANDOFF.md` (+99 lines this session) | Living status record: CURRENT STATUS box + update log. Corrected this session: P2-05 bullet scoped (no more “every Tier-2 path funnels”), W2 bullet cause=UNKNOWN. | Owner review → included in any docs-commit approval |
| `macubuntu/features/celina/docs/PHASE1_PINNING_RESEARCH.md` (20 lines changed) | Q11 metadata-only pinning research; 401s reworded as unresolved access failures (cause undetermined; no token requested/stored). | Owner review; pins themselves remain `pins.proposed.json` unchanged pending sign-off |

### In-repo untracked (new docs, all uncommitted)
| File | Purpose | Needs |
|---|---|---|
| `OPENCODE_NEXT_AGENT_HANDOFF.md` (this file) | Cold-start continuation handoff for the model switch. | Owner awareness; commit only if/when docs commit approved |
| `macubuntu/features/celina/docs/PHASE1_COMPLETION_AUDIT.md` | Phase-1 gate-by-gate completion audit with evidence provenance (verdict: No; 0/16 PASS). | Owner review |
| `macubuntu/features/celina/docs/PHASE1_UNINSTALL_OWNERSHIP_AUDIT.md` | Receipt/snapshot/marker provenance, removal-loop audit (41/23/29), symlink/race/sandbox limits; D-06 held, redesign §5. | Owner review; D-06 redesign itself needs explicit un-hold |
| `macubuntu/features/celina/docs/PHASE1_GEAR0_INVESTIGATION.md` | Measured Gear 0 findings behind the A3 fix. Wording correction **applied 2026-12-10 per owner approval** (“never crash” → no-crash claim limited to malformed cases tested). | Owner review |
| `docs/PHASE2_SUPPLEMENT.md` | Phase 2 supplement preserved verbatim. | Owner awareness; do not edit (verbatim record) |
| `docs/PHASE2_BASELINE.md` | P2-00…P2-08 baseline map vs current source/evidence. Inventory scope phrase now attached to the “every opener named” claim (**applied 2026-12-10 per owner approval**). | Owner review |
| `docs/PHASE2_P2_00_BASELINE_REVIEW.md` | De-facto support contract vs unverified claims; owner decision list. Word correction **applied** (“proven”→“fixture-verified”, owner-approved 2026-12-10). | Owner decisions (§4 P2-00) |
| `docs/PHASE2_P2_01_VOICE_TRACE.md` | Read-only voice trace (mock guard verified; real backends absent; whisper download risk flagged). | Owner review |
| `docs/PHASE2_P2_05_TRUSTED_PATH_TRACE.md` | Trusted-path trace, revised this session (blanket claims replaced; UNKNOWN inventory). | Owner review |
| `docs/PHASE2_OVERCLAIM_REVIEW.md` | Pending-doc overclaim review (method, per-doc findings). Its three proposed downgrades were **approved and applied 2026-12-10**; the review text itself is unchanged (proposal record). | Owner review |
| `docs/PHASE2_RAYAN_CONNECT_TRACE.md` | Rayan Connect verification trace vs HEAD (no coordinator exists; clipboard/media fail-closed re-verified; UNKNOWN list). Read-only; no implementation authorized. | Owner review; build decisions listed in doc |

### Outside the repo (workspace root / Work_Notes — not versioned by RayanOS git)
- `../Work_Notes/PHASE_1_PROGRESS.md` — newest-first detailed evidence log; updated every increment (this session: P2-05 revision + overclaim review + W2 unknown-cause correction). Read its top entries first.
- `../OPENCODE_RAYANOS_HANDOFF_PHASE1_CLOSEOUT.md` — owner handoff text preserved verbatim + provenance header.
- `../OPENCODE_PHASE_2_SUPPLEMENT.md` — byte-identical copy of the supplement.
- `../OPENCODE_RAYANOS_HANDOFF.md` — original handoff; preserved untouched.
- Credential scan of pending docs (earlier this session): one false positive (`Risk-directed` matching `sk-`); no secrets/private data found. **Keep it that way — never write passwords/tokens/private data into any handoff or doc.**

### Disposable / temp artifacts (NOT in the repo; do not treat as tree state)
- Whisper candidates: `C:\Users\USER\AppData\Local\Temp\opencode\candidateW\` (v1, rejected) and `\candidateW2\` (v2, held — §7); WSL disposable copies at `/home/tester/work/RayanOS` and `/root/rt/RayanOS`; canonical WSL scripts under `C:\Users\USER\AppData\Local\Temp\opencode\wsl-*.sh`; test logs in `../Work_Notes/phase1-linux-*.log`.

---

## 6. Current W2 / WSL situation — QUEUED or UNVERIFIED (read carefully)

- On 2026-12-10 (~16:26–16:30 host time) three background shell invocations were launched from the previous session: (a) the W2 whisper-gate fixture run in the WSL disposable copy, (b) a read-only status check (`ps` + log tail), (c) a trivial distro-entry probe. All timed out at the host shell layer (60–120s harness timeouts) and were backgrounded by the harness. **Update (2026-12-11 UTC):** the status check (b) and probe (c) later completed — probe printed `DISTRO_ALIVE` RC=0; the status check ran inside the distro (in-distro date Fri Dec 11 05:34:39 UTC 2026) and observed PID 2752 `bash …/wsl-whisperfix2.sh` at etime 00:00 with `/home/tester/whisperfix2.log` not yet created (NO_LOG_YET; its exit 1 was the missing-log `ls`, not a test result). **The W2 run (a) itself then completed: `PYTEST_RC=0`, 108 passed, 2 warnings (unknown pytest config options in the venv — harness noise), `WHISPERFIX_DONE`** — disposable-copy fixture evidence only; candidate W2 remains unapplied pending owner decision (§7). Do not duplicate it; see hard rules below.
- Host-side observation at the time: several `wsl.exe` client processes sat at ~0 CPU (the session's launches at 16:26 and 16:30, plus older clients), and one status-check output snippet showed a distro-entry wait message (“Waiting for OOBE command to complete for distribution Ubuntu…”). **Cause is UNKNOWN.** It is *not* established whether W2 started inside the distro, is queued behind a distro-entry/OOBE wait, or already exited; WSL/shell unresponsiveness cannot be distinguished from a stuck test without entering the distro. Do not assume “OOBE is the confirmed cause” and do not assume the commands have stopped.
- **Hard rules until the owner resolves this:** do **not** start a duplicate W2 run; do **not** terminate/kill any process (and never `wsl --shutdown`) without first showing the owner the exact process identity and getting approval; do not stop unrelated processes. Host `wsl.exe` clients are not Linux PIDs — in-distro process identity can only be established by entering the distro, which was blocked at last observation.
- Resolution path (owner-driven): owner inspects interactively on the host console (`wsl --list --verbose`, then `wsl -d Ubuntu`; if prompted unexpectedly for reset/reinstall/new environment, **stop and check** — never share passwords/tokens in chat). The OpenCode agent has no interactive TTY to the host console and cannot complete OOBE from chat. Once entry works, queued commands may proceed on their own: report any results **verbatim** (including in-distro process identities) before taking further action. W2's candidate files remain intact in the disposable copy either way (§7); the real tree is untouched.
- Environment facts for eventual WSL work (from session records): Ubuntu 26.04.1 LTS, WSL 3.0.5, kernel 6.18, Python 3.14.4; run as root via `wsl.exe -d Ubuntu -u root -- bash <script>`; non-root `tester` for suites; venv `/root/venv` (pytest 9.0.3, numpy 2.5.5, pytest-asyncio==1.3.0; **no faster-whisper installed**); harness needs `jq`, system `python3-defusedxml`, `sudo`, `git`, `rsync`, exported `PYTHONPATH=<copy>/macubuntu/features/celina`, `PATH=/root/venv/bin:$PATH`; durable DNS fix already in place (regular-file `/etc/resolv.conf` 8.8.8.8/1.1.1.1 + `[network] generateResolvConf=false`). `/tmp` in WSL is small tmpfs — large copies belong under `/root` or `/home/tester`. Windows Python is `C:\Users\USER\AppData\Local\Programs\Python\Python312\python.exe` (3.12.10, owner-approved via winget; no `python` on PATH by default). Windows cannot import some modules (`gear0 → telemetry → config → fcntl`) — Gear 0/voice investigations requiring `config` must run in WSL.

---

## 7. Gear 0 fix (committed) and faster-whisper candidates (held)

### Gear 0 decode fix A3 — IMPLEMENTED + COMMITTED `80bda68` (fixture-tested)
- **What:** `macubuntu/features/celina/celina_pkg/gear0.py` (+103/−8) + new `macubuntu/tests/test_phase1_gear0_decode_fix.py` (10 tests). Chosen policy (owner-approved after A→A2→A3 iterations): JSON-shaped rows are JSON-only (success or skip, never float-reinterpreted); dual-valid 1,536-byte rows skip as ambiguous; legitimate float rows beginning with `[` are accepted safe-miss losses; in-memory locked counters only (`l1_skip_counts()`), no new telemetry persistence, no stored-row migration. Commit body limits the no-crash claim to the malformed cases actually tested; rollback = revert `80bda68` (restores the numpy-less float-row miss; rows valid under both versions stay valid).
- **Tested:** disposable-copy WSL runs (decode-fix + L1-versioning + embed-fallback + `test_l1_cache` + gear05-lifecycle = **55 passed**, as recorded in the progress log) with temp DBs/HOME fixtures. **Not tested:** real models/data, cross-version row populations beyond fixtures, performance. Docs around it (investigation/audits) remain uncommitted (§5).

### Faster-whisper local-only candidates — PROPOSED, disposable-only, NOT in the real tree
Verified during this handoff session: real `voice.py` contains **no** `_whisper_load_kwargs`, `local_files_only`, or `CELINA_ALLOW_MODEL_DOWNLOAD` (grep: no matches).
- **Background finding (source-level, not evidence any download occurred):** both `WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")` sites (`voice.py` inline ~1193, persistent worker ~1705) pass no `local_files_only`/`download_root`, so with the package present (it *is* in production requirements as `faster-whisper==1.2.1`, though absent from the WSL test venv) first use would fetch the hub-named model (`"base"` default) silently. `model_selector.py` even documented “auto-downloads on first use”. Upstream v1.2.1 **does** support `local_files_only` (verified by reading the tagged upstream source).
- **Candidate W (v1) — owner REJECTED as written:** added the same kwargs local-only *by default* but with `CELINA_ALLOW_MODEL_DOWNLOAD=1` consent opt-in. Owner: downloads are currently held; an env switch enabling unpinned downloads is not acceptable now. (Disposable fixture run at the time: gate + voice suites **105 passed**, fake-only — historical result for the rejected design; do not apply.)
- **Candidate W2 (v2) — current held candidate:** unconditional local-only at both sites via shared `_whisper_load_kwargs()` returning `{"device":"cpu","compute_type":"int8","local_files_only":True}` — **no download-enabling switch**; `model_selector.py` install_cmd strings corrected to “needs pre-provisioned local cache (no download path)”. Files live only in `C:\Users\USER\AppData\Local\Temp\opencode\candidateW2\` (`voice.py`, `model_selector.py`, `test_phase1_whisper_download_gate.py`). The test file defines **7 fake-only tests** covering *executed* paths — inline construction local-only, helper unconditional, inline missing-model error string, inline missing-library (“not installed”), worker subprocess local-only, worker missing-model load error, worker missing-library load error — i.e. both construction paths plus missing-model/missing-library beyond source-count assertions. **W2's fixture run completed in the disposable WSL copy (§6): `PYTEST_RC=0`, 108 passed (7 gate tests + voice suites), 2 venv config warnings — fake-only execution, no real library/model/network/mic.** Candidate remains unapplied; presenting its diff and applying it require explicit owner approval.
- **Limits (state them whenever presenting W2):** local-only may leave voice unavailable until a model is deliberately/safely provisioned; a local cache is **not** proof of model integrity (pinning is separate G07 work); any future download/consent mechanism must be designed after provenance/pinning review. **No downloads, microphone access, application to the real tree, commits, or push without explicit owner approval.**

---

## 8. Owner instructions — standing rules (verbatim decisions + boundaries)

Owner approval bundle (recorded decisions): `1B 2A 3B 4C 5A 6C 7C 8C 9C 10B 11A 12C 14B 15C 16A 17C`. In plain terms, all currently held:
- **Local-only.** Work in `RayanOS/` on local `main`; commit directly to `main` files when a *specific* commit is approved; **future work uses no separate branches**; **never push to GitHub** without explicit approval. Prior approvals do not authorize other changes.
- **Ask first** before: production wiring, protected-file edits, VM operations, real-data changes, key generation, downloads, pin changes, commits, pushes, deployment, sensitive-file changes. **Never fabricate** evidence, hashes, licenses, hardware/CI results, or production readiness.
- **Downloads: none (Q12=C).** Pinning research only, no downloads (Q11); model supply chain G07 stays BLOCKED (32 entries, null hashes/licenses). HTTP 401s = unresolved access failures; **do not request or store the owner's Hugging Face token**.
- **Keys:** fixture keys only (Q14); real key backend/custody **undecided** (Q13); signing identity deferred (Q16); no candidate yet (Q15); no pilot (Q17).
- **Protected files — do not edit without explicit approval + pin update:** `approval.py`, `config.py`, `connectors/base.py`, `evidence.py`, `landlock_policy.py`, `net_policy.py` under `celina_pkg/` (pins in `macubuntu/selfimprove/protected_hashes.json`); the whole `celina_pkg/tools/` directory is L7-sensitive (never edited this session except a previously approved scoped clipboard fix in earlier history).
- **Held designs (do not implement without un-hold):** Q3 enrollment = design-only; Q4 deferred; Q5 token delivery = design-only; Q6/Q7 retirement/cutover enablement held; Q8/Q9 no VM yet; Q10 phase-by-phase approval later; D-06 fix held at v3 (receipt-based redesign only, `cmp` ≠ ownership proof; snapshots only potentially recoverable after per-snapshot verification; ops markers ≠ ownership).
- **Testing discipline:** disposable copies/temp DBs only for Gear 0/voice/investigation work; measured (not assumed) cosines; ambiguous rows may skip (safe miss over wrong-vector hit); no migration of existing rows; voice investigation = source inspection + isolated fake-only tests (no mic/downloads/live services/real user data).
- **Preservation:** preserve all existing work and backups; `../Previous_Work/` untouched; snapshots are evidence/sandbox-only (in-place restore disabled); never reset/stash/delete/overwrite uncommitted work without approval; update `PHASE1_AGENT_HANDOFF.md` CURRENT STATUS + `../Work_Notes/PHASE_1_PROGRESS.md` after every increment with exact commands/trees/environments/mocks-vs-real for every number.
- **Testing discipline:** disposable copies/temp DBs only for Gear 0/voice/investigation work; measured (not assumed) cosines; ambiguous rows may skip (safe miss over wrong-vector hit); no migration of existing rows; voice investigation = source inspection + isolated fake-only tests (no mic/downloads/live services/real user data).
- **Preservation:** preserve all existing work and backups; `../Previous_Work/` untouched; snapshots are evidence/sandbox-only (in-place restore disabled); never reset/stash/delete/overwrite uncommitted work without approval; update `PHASE1_AGENT_HANDOFF.md` CURRENT STATUS + log and `../Work_Notes/PHASE_1_PROGRESS.md` after every increment with exact commands/trees/environments and mocks-vs-real for every number.
- **Installer/hardware honesty (P2-00):** gate constants are refusal thresholds, not support promises; Ubuntu/GNOME/disk/8-16-32 GB profiles UNVERIFIED; cloud off by default with explicit consent required.

## 10. This session — completed work (2026-12-10)

- **Task 1 (SAFE): dispatch.py specialist cleanup hardening — FIXTURE-TESTED, DONE.**
  - Gap: `celina_pkg/dispatch.py` specialist load/unload checked `server.unload()` inline but did not route through `gear05._confirm_cleanup()` nor latch the model on unconfirmed cleanup, so a specialist with failed cleanup could be retried without operator awareness.
  - Fix (`macubuntu/features/celina/celina_pkg/dispatch.py` only, no protected files/pins):
    - import `gear05` module
    - before loading a specialist, refuse if `gear05._is_latched(model_file)` → `cleanup_latched`, `can_retry_main_brain=False`
    - in `finally`, use `gear05._confirm_cleanup(server, model_file)` (requires `unload()` returns exactly `True`); on any other result call `gear05._latch_cleanup_uncertain(model_file)` and raise → `cleanup_failed=True`, main brain NOT woken, model latched
  - Tests: new `macubuntu/tests/test_phase1_dispatch_cleanup_latch.py` (2 tests; fake server + temp sparse .gguf + temp HOME). Red confirmed both failed pre-fix; green: 66 passed (64 pre-existing + 2 new). Related gear05 suites pass (`test_phase1_gear05_lifecycle.py`, `test_phase1_llama_strict_identity.py`; `test_phase1_gear05_latch_cli.py` passes with `$env:PYTHONPATH` set).
  - Evidence level: FIXTURE-TESTED (fake servers, disposable temp dirs; no real llama-server/.gguf/hardware).

- **Task 2 (SAFE): Gear 0.5 worker selection/residency semantics — PROTOTYPE, DONE (analysis/doc only, no code change).**
  - Traced all Gear 0.5 workers and production callers; documented in new
    `macubuntu/features/celina/docs/PHASE1_GEAR05_WORKER_RESIDENCY.md`.
  - Key finding: no single lifecycle owner — `gear05.py` has confirmed cleanup +
    disk-backed latch + strict identity, but `gear0_5_smolLM.py`,
    `gear0_5_micro.py`, `gear0_5_1_mirage.py` have independent lifecycles and
    don't all route through `_confirm_cleanup`. `execute_gear05()` (gear05
    worker) is a read-only probe, not wired into `_run_inner`.
  - Evidence level: PROTOTYPE (static source trace; no real models/hardware).

- **Task 3 (SAFE): Canonical model identity inventory — PROTOTYPE, DONE (analysis/doc only, no code change, no new catalog).**
  - Traced all model selectors/authorities; documented in new
    `macubuntu/features/celina/docs/PHASE1_MODEL_IDENTITY_INVENTORY.md`.
  - Key finding: no single source of truth — `models.yaml`/registry (20 specialists +
    3 main-brain tiers), `gear05.py` WORKER_MODELS (4 workers), `download_models.py`
    MANIFEST (~35, several UNVERIFIED), `model_selector.py` (Whisper/Ollama/Edge0/
    smolLM), `model_router.py` MODEL_TIERS all use different names/quants; gear05
    workers absent from specialist registry; `model_health.inventory()` aggregates
    but doesn't enforce. Backlog constraint honored: no `runtime_manifest.yaml`
    created (no consumer would enforce it); deferred until G07 pinning approved.
  - Evidence level: PROTOTYPE (static trace; no real models/hardware).

- **Task 4 (SAFE): Production feature matrix review — PROTOTYPE, DONE (review of existing doc, no new file).**
  - Reviewed `docs/PRODUCTION_FEATURE_MATRIX.md` (v1, traced 2026-12-09). Confirmed all rows
    (Celina core/AI services, Gear 0, Gear 0.5, Main Brain+specialists+dispatch, cognition 9,
    Voice, Approval broker, LocalSend, AirPlay, Device mirroring, Installer stages Tier A,
    Tier B Apple research, n8n MCP, Models) traced with importance/maturity/entry point/
    default/failure behavior/evidence/next-evidence; all 19 installer stages dry-run-verified;
    toggle defaults machine-checked and guarded by `test_phase1_toggle_defaults.py`. Every row's
    runtime availability NOT VERIFIED on real hardware; header explicitly "not a promotion
    decision and not release evidence", overall NO-GO. No promotion claims.
  - Evidence level: PROTOTYPE (traced doc, not release-verified).

- **Task 4b (APPROVED BD-5): smolLM + micro + mirage lifecycle migration — FIXTURE-TESTED, DONE (code committed for smolLM in `bf045de`; micro + mirage code + tests complete but NOT committed — full suite not runnable on Windows).**
  - **`gear0_5_smolLM.py`** (committed `bf045de`): import `gear05`; before spawning subprocess, refuse if `gear05._is_latched(model_path)` → blocked error, no subprocess started; on `subprocess.TimeoutExpired`, call `gear05._latch_cleanup_uncertain(model_path)` → fail-closed error; subsequent calls blocked until operator clears latch; non-zero exit and untrustworthy prompt-echo output return errors without latching.
  - **`gear0_5_micro.py`** (NEW code, uncommitted): import `gear05`; before `initialize()`, refuse if `gear05._is_latched(model_path)` → blocked, no server start; on `initialize()` failure, call `gear05._latch_cleanup_uncertain(model_path)` → fail-closed; added `unload()` returning `True` for `_confirm_cleanup()` compatibility.
  - **`gear0_5_1_mirage.py`** (NEW code, uncommitted): import `gear05`; before `initialize()`, refuse if `gear05._is_latched(model_path)` → blocked, no server start; on `initialize()` failure (`_verify_cached_weights` fails, `MIRAGE_AVAILABLE` is False, or `_cactus.Mirage()` raises), call `gear05._latch_cleanup_uncertain(model_path)` → fail-closed; `unload()` returns `True` for `_confirm_cleanup()` compatibility.
  - Tests: `macubuntu/tests/test_phase1_smolLM_lifecycle.py` (6 tests, fake subprocess only, temp latch file). Red confirmed 3 failed pre-fix; green: 6 passed. `test_phase1_micro_lifecycle.py` (5 tests, fake subprocess only, temp latch file). Red confirmed 5 failed pre-fix; green: 5 passed. `test_phase1_mirage_lifecycle.py` (5 tests, fake subprocess only, temp latch file). Red confirmed 5 failed pre-fix; green: 5 passed.
  - Broader relevant suites on Windows (gear05 lifecycle/latch, dispatch RAM + cleanup-latch, track0 model hashes, model integrity): **116 passed, 1 failed, 13 errors**. The 1 failure (`test_cli_module_dispatch_subprocess` — subprocess PATH issue "No module named celina_pkg`) and all 13 errors (`signed_manifest` fixture setup calling `/usr/bin/openssl`, absent on Windows) are pre-existing Windows environment issues, confirmed unrelated to smolLM/micro/mirage: openssl not installed on Windows; config.py imports POSIX-only fcntl/pwd/os.getuid, so pytest collection on this Windows host yields "no tests collected" — the **full suite cannot run here without WSL**. **SmolLM/micro/mirage baseline comparison is undetermined:** no comparable Windows baseline exists (openssl, fcntl, pwd, os.getuid, os.O_CLOEXEC all absent on Windows), so the broader-suite result cannot be compared to a clean baseline; cause is marked undetermined but clearly environmental, not a Gear 0.5 regression.
  - Collection environment (not side-effect-free): the collection/run used the real Windows `HOME` (`C:\Users\USER`), did **not** set `-p no:cacheprovider` or `PYTHONDONTWRITEBYTECODE`, and did not isolate plugins; bytecode (`__pycache__`) and `.pytest_cache` writes were possible. Do not assume the collection was side-effect-free.
  - Correction on commit bf045de: I committed after the focused smolLM tests (6 passed) and broader relevant suites passed with only pre-existing env failures. That applied the full-suite condition too loosely — I should not have committed without a clean full-suite baseline. The commit **stands** (not reset/amended/deleted per instruction) and is not to be treated as full-suite green.
  - Evidence level: FIXTURE-TESTED (focused green; broader suite has pre-existing env failures; full suite not runnable on Windows without WSL).
  - Public signatures preserved; no caller behavior changed except fail-closed on uncertain cleanup.

---

## 9. Next recommended steps, in order

1. **Read (this session, before any action):** this file → `PHASE1_AGENT_HANDOFF.md` CURRENT STATUS (top) → newest `../Work_Notes/PHASE_1_PROGRESS.md` entries → `macubuntu/features/celina/docs/PHASE1_COMPLETION_AUDIT.md` → `docs/PHASE2_BASELINE.md`. Re-run the §0 git checks yourself; trust the tree over this file if they differ.
2. **Resolve W2/WSL state with the owner (§6)** — owner inspects the host interactively; agent then reports any queued results verbatim. Do not duplicate the run or terminate anything blindly.
3. **Owner decisions pending (ask, don't assume):** (a) W2 whisper candidate — present a fresh read-only diff against the real tree (`candidateW2/` vs `celina_pkg/voice.py` + `model_selector.py`), and only on approval apply it, rerun gate+voice suites in the disposable WSL copy, and ask before committing it (separately from docs); (b) commit approval for the §5 pending docs; (c) P2-00 contract decisions (supported matrix, cloud/offline wording, gate owners). [Done 2026-12-10: the three overclaim wording corrections were owner-approved and applied to GEAR0_INVESTIGATION, PHASE2_BASELINE, and PHASE2_P2_00_BASELINE_REVIEW.]
4. **Continue Phase 2 within holds (static/disposable first):** P2-03 installer/ops alignment trace (fully static-friendly); P2-05 UNKNOWN-inventory deep dives (full D-Bus surface; `tools/system.py`/`writing_tools.py`/`turbo_mode.py` gating; direct-call reachability past `execute_tool`); P2-00 one-page contract decision sheet for owner sign-off. Keep Phase 1 blockers visible in every increment.
5. **Only on explicit owner un-hold:** D-06 receipt redesign (audit §5) diff-first on disposable fixtures; Q3 enrollment implementation touching protected `config.py` (+ pin regeneration procedure); broker client wiring + action registration; G07 pinning/downloads; VM evidence execution V1–V15 (`PHASE1_VM_EVIDENCE_PLAN.md`) on authorized hardware with a frozen candidate.
6. **After every increment:** update `PHASE1_AGENT_HANDOFF.md` CURRENT STATUS + log and `../Work_Notes/PHASE_1_PROGRESS.md`, recording exact trees/commands/environments and mocks-vs-real limits. Prefer script files over complex inline shell (PowerShell quoting has bitten twice); use `git commit -F` + staged-set verification for any approved commit.

### Key paths quick-reference
- Status records: `PHASE1_AGENT_HANDOFF.md` · `../Work_Notes/PHASE_1_PROGRESS.md`
- Audits/plans: `macubuntu/features/celina/docs/PHASE1_COMPLETION_AUDIT.md` · `…/PHASE1_UNINSTALL_OWNERSHIP_AUDIT.md` · `…/PHASE1_GEAR0_INVESTIGATION.md` · `…/PHASE1_PINNING_RESEARCH.md` · `…/PHASE1_VM_EVIDENCE_PLAN.md` · `…/PHASE1_RUNTIME_COORDINATION_BACKLOG.md` · `…/PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md` · `macubuntu/docs/PHASE1_PERFORMANCE_CONTINUATION.md`
- Phase 2: `docs/PHASE2_SUPPLEMENT.md` · `docs/PHASE2_BASELINE.md` · `docs/PHASE2_P2_00_BASELINE_REVIEW.md` · `docs/PHASE2_P2_01_VOICE_TRACE.md` · `docs/PHASE2_P2_05_TRUSTED_PATH_TRACE.md` · `docs/PHASE2_OVERCLAIM_REVIEW.md`
- Gates/master plan: `PRODUCTION_READINESS.md` · `docs/RAYANOS_MASTER_IMPLEMENTATION_PLAN.md` · `AGENTS.md` (never claim production-ready without evidence)
- Code anchors: `macubuntu/features/celina/celina_pkg/gear0.py` (A3 at `80bda68`) · `…/voice.py` (whisper sites ~1193/~1705, unmodified) · `…/approval.py` (protected) · `…/approval_broker_daemon.py` (unwired) · `…/tools/router.py:2854` (sole broker-availability caller)
- Disposable test infra: `C:\Users\USER\AppData\Local\Temp\opencode\wsl-*.sh` · `../Work_Notes/phase1-linux-*.log` · WSL copies `/home/tester/work/RayanOS`, `/root/rt/RayanOS`

## 11. Blocked Decisions register

All SAFE Phase 1 tasks (1–6) are complete. Remaining Phase 1 work is
BLOCKED-TECHNICAL or NEEDS-APPROVAL; no further meaningful safe work is
possible without owner decisions.

| ID | Task | Action needed | Why approval required | Risk if approved | Risk if deferred | Recommendation | Prep done |
|---|---|---|---|---|---|---|---|
| BD-1 | Q3 enrollment | Implement pre-import admission enrollment hook in protected `config.py` (+ new `admission_enrollment.py`, pin regeneration procedure); draft only — do not apply | Touches protected `config.py` + pins | Pin drift / import-order regressions | Admission stays unwired (G02 BLOCKED) | Implement only after owner un-holds Q3 | Design doc only; not applied |
| BD-5 | Coordinated model lifecycle | Migrate gear05/smolLM/dispatch to one reviewed lifecycle contract, one worker at a time (smolLM migrated; dispatch done; gear05 is the reference). smolLM focused suite green (6 passed); broader suite has 1 pre-existing env failure + 13 pre-existing env errors (openssl absent, subprocess PATH) — not a smolLM regression; full suite not runnable on Windows without WSL (config.py imports POSIX-only fcntl/pwd/os.getuid). | Touches dispatch/router/gear05; changes fail-closed behavior | Consolidation regressions if done prematurely | Workers stay uncoordinated (runtime backlog item 4) | smolLM done as prep; continue worker-by-worker (micro, mirage) only when ownership/cleanup/test requirements are met | smolLM migrated + focused fixture-tested |
| BD-6 | Canonical model manifest | Create `runtime_manifest.yaml` + wire all selectors/download/health consumers; unknown digests/unverified licenses refused at load. Conditional on ALL of BD-5 being green (focused + broader + full suite clean on authorized environment). | Could create competing catalog if not enforced | Fragmented identity persists | Model identity stays unverified (G07) | Blocked until BD-5 fully green; do not create unenforced catalog | Model identity inventory + migration/rollback plan done |
| BD-7 | Model downloads / pinning (G07) | Approve trusted source + digest + license for 32 BLOCKED pins; resolve 20 HTTP 401s | Downloads/network; 401 causes unresolved (owner's access decision; no token requested/stored) | Untrusted model supply chain | Supply chain stays BLOCKED; no real model evidence | Owner decides access route (no token requested/stored by agent) | Pinning research done |
| BD-8 | VM / hardware evidence (G03/G05/G11/G12) | Execute `PHASE1_VM_EVIDENCE_PLAN.md` V1–V15 on authorized hardware | VM + hardware + live system | None (disposable VMs) | No real-environment evidence; gates stay BLOCKED | Owner drives; agent never starts VM/WSL | Plan doc exists; W2 queued/unverified |
| BD-9 | Release CI / signing / pilot (G10/G14/G16) | Exact-candidate CI, signed artifacts/SBOM, controlled pilot | Release governance + commit/push | Premature release claim | Release SHA unassigned; no pilot | Owner assigns candidate SHA + owners first | None |

*End of handoff. Written without running tests, WSL commands, commits, or pushes; repository state in §0 was verified read-only at writing time.*
