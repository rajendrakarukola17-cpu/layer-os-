# RayanOS Production Readiness & Stabilization

**Overall decision: NOT PRODUCTION-READY / NO-GO.** This tracker is a working
assessment, not a release sign-off. It records what must be demonstrated, not
just what exists in source code. Production means a supported Ubuntu machine
can be installed, operated, updated and recovered with acceptable security and
data-loss risks under a documented support policy.

## Scope and evidence identity

- **Current working project:** `RayanOS` with `macubuntu/` as the OS/Celina
  component. The remote baseline reviewed for this update is `main` at
  `d043036640e65a103cd88c5f8843ebe9035ec3e5`. This is not a release
  candidate; any later commit requires fresh verification.
  **2026-12-18 note:** `main` has advanced since that baseline (latest recorded
  local HEAD `112e014`, plus later commits). Statements below describe the
  baseline they were measured on; current-HEAD state is not re-asserted.
  Model pinning (`RY-03`) remains complete in `MANIFEST` (32/32), while
  hardware, owner and signing gates remain `NOT VERIFIED`. Verdict unchanged:
  **NOT PRODUCTION-READY / NO-GO**.
- **Release candidate SHA:** UNASSIGNED. Until a candidate is committed and
  its exact SHA, tree and build inputs are recorded, no gate here may be PASS
  for release. Do not treat the base SHA as the tested final code.
- **Owner:** UNASSIGNED for every gate below. Role names identify the type of
  accountable owner needed; they do not assign a real person.
- **Current working-tree recheck (2026-12-16):** this session is on
  `arena/eece5bea-rayanos-phase1` at base `c08a08b27a525bfbc83afb410022fa986d442ec9`,
  with uncommitted changes; it is not a release candidate. A selected local
  Python 3.11.2 suite covering Gear 0 status, router escalation, cognition
  reachability, audit handling and the meta-orchestrator passed **105 tests**;
  **1 real-model test was skipped**. `check_pins_file.py` also accepted all
  **32/32** proposed rows structurally against the local manifest; it does not
  authenticate upstream provenance or validate installed model bytes. These
  are not CI, full-suite, live inference, clean-install or hardware evidence.
  The repository contains claims dated
  2026-12-17, later than this recheck; exclude those future-dated claims from
  gate decisions until source dates/provenance are reconciled. The NO-GO
  decision is unchanged.
- **Latest local evidence (2026-12-09):** whole-repo Linux suite on a
  disposable WSL Ubuntu 26.04 copy (non-root tester): **6911 passed,
  17 skipped, 0 failed** at HEAD `107ef19` (an initial run's single
  hygiene-gate failure in the new key generator was fixed to the repo's
  try/finally pattern and the full suite re-run green). The Phase 1
  storage/admission/stage cluster run passed **390**. Logs:
  `../Work_Notes/phase1-linux-fullsuite.log`,
  `../Work_Notes/phase1-linux-hygiene-rerun.log`,
  `../Work_Notes/phase1-linux-storage.log`. Still local fixture
  evidence only — **not** CI on an exact candidate SHA, real model
  execution, or target hardware; no gate below is a PASS.
- **Earlier local evidence (historical, superseded by the run above):**
  selected offline fixture regression: 743 passed,
  3 pytest configuration warnings with plugins disabled; see the
  [workspace log](../Work_Notes/phase1-preimport-gate-regression.log) and
  [progress record](../Work_Notes/PHASE_1_PROGRESS.md). These files are local
  workspace artifacts, not committed release evidence. The result is for a
  selected suite on a disposable copy, **not full CI, an exact committed SHA,
  real model execution or target hardware**.
- **Later lifecycle fixes:** malformed or ambiguous `/props` sleep values now
  return unknown, and dispatch no longer adds estimated reclaimed RAM when no
  post-sleep measurement callback is supplied. A focused disposable-copy run
  passed 36 tests. A broader run passed 362 with 14 deselected and 3 disabled-
  plugin warnings; 13 selected-out cases require IPv4 sockets, and one is an
  independently reproduced source-copy race failure, not a passing test. See
  [the regression log](../Work_Notes/phase1-dispatch-ram-regression-exclusions.log)
  and [progress record](../Work_Notes/PHASE_1_PROGRESS.md). The earlier 743-
  and 353-test results predate the RAM change. No result is full CI or runtime
  validation. Memory observations are snapshots, not reservations or GPU proof.
- **Repository-wide inventory and risk-directed review:**
  [review and proposed plan](docs/RAYANOS_REPOSITORY_REVIEW.md). New isolated
  probes reproduced non-finite dispatch input bypass, unstable Gear 0 synthetic
  token IDs, and Gear 0.5 model-identity/cleanup shortcomings with fake servers;
  an opt-in n8n unit also uses an unversioned `npx` command (subsequently pinned
  to `n8n@2.50.14` with its tarball SHA-256 recorded in `download-locks.sha256`;
  still default-off, and `npx` integrity/live execution remain **NOT VERIFIED**). Dispatch RAM input
  validation was subsequently fixed and fixture-tested; the rerank half of the
  Gear 0 finding now uses a lexical fallback. Other findings remain open, and
  none is validated on real hardware. Inventory and syntax
  checks are not an exhaustive security audit or a release pass. The subsequent
  [Gear 0.5 lifecycle investigation](macubuntu/features/celina/docs/PHASE1_GEAR05_LIFECYCLE_FINDINGS.md)
  remains open in part (endpoint-to-child binding unverified on a real
  pinned server); the owned-per-request lifecycle itself is implemented
  and fixture-tested (see the Gear 0.5 bullet below), not merely mocked.
- **Latest RAM and cleanup-routing regression:** the previously tested RAM
  guard and test later disappeared from the workspace for an unknown reason;
  the guard and a new test were reconstructed. Earlier 85/823 results do not
  validate this replacement. The latest selected offline disposable-copy run
  passed 336, with 1 opt-in real-model test skipped, 5 socket-dependent cases
  deselected and 3 disabled-plugin warnings. The five cases passed separately
  with the port allocator stubbed. See the
  [log](../Work_Notes/phase1-cleanup-ram-combined-final.log) and
  [progress](../Work_Notes/PHASE_1_PROGRESS.md). Not full CI or live testing.
- **Gear 0 reranker mitigation:** the unverified synthetic-ID ONNX reranker is
  disabled in favor of the existing lexical scorer, and status reports fallback.
  This changes rankings and is not measured neural quality. Embedding synthetic
  IDs and stored-vector compatibility remain open. The latest selected offline
  suite passed 242, with 1 opt-in real-model test skipped and 3 cases deselected;
  earlier unexcluded runs had timing and script-mode failures. See
  [progress](../Work_Notes/PHASE_1_PROGRESS.md) for details. Not full CI.
- **L0 arithmetic and script modes:** simple integer arithmetic now has a
  bounded no-SymPy fast path. With explicit user authorization, 36 tracked
  working-tree executable modes were restored to Git's 100755; their contents
  were hash-verified unchanged and no scripts ran. The previously failing
  `populate_models.sh` mode check and both L0 timing tests were included in a
  selected offline rerun: 278 passed, 1 opt-in real-model test skipped, 3
  warnings. Neither the fast-path bounds nor sandbox timing tests establish safe
  limits for the existing symbolic fallback or a hardware performance guarantee;
  confirm permissions persist across workspace restoration. See
  [progress](../Work_Notes/PHASE_1_PROGRESS.md).
- **Messaging/clipboard truthfulness mitigation:** after an initial sensitive-
  path oversight and reversal, the user explicitly approved a scoped two-file
  fix. Nonzero clipboard exit and denied/unconfirmed copy no longer produce a
  compose-success claim, and launch reports are qualified. Selected offline
  fixture tests passed 112 focused and 302 broader; 5/7 warnings respectively.
  This changes nonempty-message behavior and does not prove actual clipboard,
  launcher, draft or delivery behavior. Trusted executor remains fail-closed;
  real integration and full CI are not verified. See
  [progress](../Work_Notes/PHASE_1_PROGRESS.md) for the boundary incident,
  red evidence, fixture failure and details. No gate is a release PASS.
- **Gear 0.5 lifecycle + Gear 0 embed (Windows-host fixture increment):**
  Gear 0.5 now uses owned-per-request servers with served-model identity
  checks and confirmed cleanup (unconfirmed cleanup discards the answer and
  blocks same-turn retry); the Gear 0 embedder's randomized-hash ONNX path is
  disabled in favor of the deterministic fallback, mirroring the reranker.
  Fresh combined relevant run: **326 passed, 1 skipped**, 3 warnings, on a
  Windows/Python 3.12 host with fake servers only (see
  `phase1-gear05-gear0-win-green.log`). This does not prove endpoint-to-child
  binding, stored-vector compatibility, real pinned-server behavior or
  hardware memory release, and is not Linux/full CI. Stored ONNX-era vectors
  remain unversioned and unmigrated. No gate is a release PASS; G01/G08/G13
  remain IN PROGRESS. A follow-up added a persistent disk-backed
  Gear 0.5 cleanup latch with an operator CLI
  (`python3 -m celina_pkg gear05-latch status|check|recover|reset-corrupt`;
  survives restart, corrupt record fails closed; 331 passed at
  introduction in the same Windows fixture scope) and a
  release-prototype copy re-list check (Linux-verified in WSL Ubuntu 26.04:
  release suites 28 passed, combined relevant suite 341 passed/1 skipped,
  `test_control` 11 passed, full 39-file Phase 1 fileset **679 passed, 0
  failed**, whole-repo suite **6648 passed/17 skipped** with 2
  harness/transient failures that pass on isolated rerun, as non-root
  tester — see `phase1-linux-*.log`; superseded by the 6911-pass
  whole-repo run at the top of this section),
  see `PHASE1_AGENT_HANDOFF.md` for the maintained done/remaining record.
- Existing [`docs/RELEASE_READINESS.md`](docs/RELEASE_READINESS.md),
  [`docs/STATUS.md`](docs/STATUS.md), [`docs/RC1_RELEASE_CHECKLIST.md`](docs/RC1_RELEASE_CHECKLIST.md)
  and [`notes/release/READINESS.md`](notes/release/READINESS.md) contain
  historical and sometimes inconsistent commit/status claims. Preserve them as
  history, but re-check and reconcile them for the eventual release SHA. Do not
  treat an old PASS or a reported external CI run as a pass for this tree.
- This is an initial, source-and-existing-evidence review, not a complete
  audit or proof that no other blocker exists. The product owner must confirm
  scope, supported configurations, risk criteria and accountable owners.

## Status rules

- **NOT STARTED:** no sufficient work/evidence has been located.
- **IN PROGRESS:** relevant implementation or evidence exists, but acceptance
  criteria are incomplete.
- **BLOCKED:** a known dependency, missing capability or unresolved risk
  prevents acceptance; work can still proceed on other parts.
- **PASS:** all applicable criteria have independent, reviewable evidence on
  the **same final candidate SHA**, with exact environment/artifact identity,
  responsible owner and reviewer sign-off. Code, simulated tests, stale reports,
  a successful build or a healthy installer alone are not sufficient.

The evidence links below are leads and partial evidence only. All rows have
**release SHA: UNASSIGNED**; none is a production pass.

## Production gates

| ID / gate | Status | Owner needed | Current evidence / known gap | Required evidence to pass |
| --- | --- | --- | --- | --- |
| G01 Critical defects & lifecycle | IN PROGRESS | Runtime maintainer | Historical records (the agent handoff logs formerly under `docs/history/`) document fixes for earlier sleep/readiness defects and remaining real-binary unknowns. Owned-per-request Gear 0.5 lifecycle (strict served-model identity, confirmed cleanup, persistent latch + operator CLI) is implemented and fixture-tested; endpoint-to-child binding on a real pinned server remains unverified. Current exact-candidate verification is absent. | Triage all critical/high issues on candidate; reproducible regression and independent review of load, ready, sleep, wake, unload, failed starts and shutdown; no unresolved critical/high defects under the agreed severity policy. |
| G02 Admission, writers & services | BLOCKED | Runtime / service owner | Machine-checked writer inventory and default-off admission prototypes (single-process + cross-process flock gate, lock ordering, restart tokens, controller-crash recovery) exist and are fixture-tested. A **BD-1 pre-import enrollment hook is present in protected `config.py`** (activated only by `CELINA_ADMISSION_ENROLL=1` and not under `DRY_RUN`) — opt-in config wiring, **not** proof that every production writer, service/timer/socket lifecycle and root cooperates. Live cross-UID D-Bus denial verified on the Ubuntu 26.04 VM. [Writer coordination](macubuntu/features/celina/docs/PHASE1_WRITER_COORDINATION.md) remains partial for live services; [pre-import experiment](macubuntu/features/celina/docs/PHASE1_PREIMPORT_GATE_EXPERIMENT.md) demonstrates wrong-root and exec gaps. | BD-1 default-on owner decision; admission root reconciliation with the real installer root; live writer/service/timer/socket coverage; full live services E2E. |
| G03 Installer, update & uninstall | BLOCKED | Installer maintainer | App-directory exchange and installer safeguards exist, but app/venv/units/data are not a transaction. The unintegrated [release prototype](macubuntu/features/celina/docs/PHASE1_RELEASE_PROTOTYPE.md) now re-lists directories after copying and refuses READY on entry-set changes (deterministic fixture passes on Linux, WSL Ubuntu 26.04); entries added after the final listing remain undetected, so it is still not an atomic snapshot. A journaled install-coordinator prototype (crash classification, pre-commit rollback only, gate-serialized publish) and opt-in legacy retirement exist at fixture level, unintegrated. All 19 installer stages are fixture-verified for dry-run zero-side-effects. [Legacy updater](macubuntu/updates/PATCH-NOTES.md) is disabled in current source. | Clean supported installations and upgrades, interrupted publication and reboot, failed-dependency behavior, rollback and uninstall on disposable machines; preserve operator config and data; validate actual packaged artifacts. |
| G04 Data ownership, migration & backup/restore | BLOCKED | Data / recovery owner | [Storage map](macubuntu/features/celina/docs/PHASE1_STORAGE_OWNERSHIP.md) is now machine-checked (guard tests enumerate every DB opener and `.db` literal; `iot.db` resolved as orphan checkpoint entry, `token_speed` cache as distinct `token_cache/cache.db`). WAL-safe snapshot harness with HMAC-signed manifests, signed multi-store sets and sandbox-only restore rehearsals exists (evidence only); state import apply, checkpoint restore, cutover apply and in-place restore remain **disabled by design** pending an admission-coordinated protocol. | Complete ownership and override inventory; authenticated backup validation, SQLite WAL/SHM and cross-file consistency; tested restores and migrations on representative copies; keep distinct legacy memory stores distinct; demonstrate no-loss recovery and reviewed downgrade compatibility. |
| G05 Failure recovery & safe mode | BLOCKED | Recovery / desktop owner | Narrow legacy installer interruption inspection exists; no verified end-to-end recovery or desktop safe mode is established. | Demonstrate, in a disposable VM, a documented recovery path for runtime startup failure, corrupt config, interrupted model downloads, optimization/desktop failures and interrupted upgrades; preserve Ubuntu usability and user data; specify limitations and operator intervention. |
| G06 Privilege, approvals & security review | BLOCKED | Security owner + independent reviewer | [Security policy](SECURITY.md), fail-closed approval and existing tests exist. A complete independently trusted issuer/broker-owned action path and all bypass coverage are not demonstrated; old scripts/binaries can bypass newer protections. | Threat model; review prompt injection, privilege boundaries, command and argument validation, file access, secrets, principal binding, replay, audit and denial paths; adversarial tests and independent review; fix all known critical/high findings; approvals remain fail-closed until trusted integration is verified. |
| G07 Model/dependency supply chain | IN PROGRESS | Supply-chain owner | On this 2026-12-16 recheck, `check_pins_file.py` accepts 32/32 proposed rows structurally against the local `MANIFEST`; this does not authenticate upstream provenance or validate artifact bytes. The repository's 2026-12-17 live-API and end-to-end download claims are future-dated relative to this review and are excluded from gate evidence. | Reconcile live-resolution/download provenance, review restrictive model licences, and validate runtime compatibility on target hardware (G4/G12). |
| G08 Runtime resource management | IN PROGRESS | Runtime / performance owner | Strict sleep-state parsing, conservative no-measurement dispatch and invalid-RAM rejection have fixture coverage. Free-memory values are not reserved; concurrent changes, real pinned-server behavior, process lifetimes and host/GPU memory reclamation remain unverified. | Reproducible load limits, concurrency/queue and low-memory behavior; actual RAM/GPU/process and swap/PSI measurements on supported systems; verified switching, crash/restart and fallback. Distinguish sleeping from stopped/unloaded: a sleeping server can remain alive, and memory reclamation must be measured rather than inferred from a status flag. |
| G09 Privacy & data lifecycle | IN PROGRESS | Privacy / security owner | [Limitations](macubuntu/LIMITATIONS.md) describes some risks, including clipboard exposure; a complete reviewed data-flow and privacy-default assessment is not evidenced here. | Document prompts, conversations, telemetry, logs, model/data locations, cloud transmission, retention/deletion, consent and offline behavior; verify redaction, least privilege and privacy-preserving defaults. |
| G10 Automated CI & integration | IN PROGRESS | CI / integration owner | Hosted required workflows on `3b5e230` all green (Celina CI lint/security/test, CodeQL 5 analyzers, Codacy, ops-layer install/rollback/health + test suite, macubuntu Security lint-and-security-tests); local full suite **7,212 passed, 18 skipped, 0 failed** on Python 3.12 venv with locked deps (`docs/TEST_RESULTS.md`). NOTE: this is a working SHA, **not** an assigned candidate SHA; end-to-end router→runtime / voice→inference→speech / installer→services→desktop workflows are not fully covered. (Superseded the earlier `107ef19` WSL run noted here.) | Assign the candidate SHA and confirm all required workflows green on *that exact* SHA; complete end-to-end integration workflows; retain full logs + environment. |
| G11 Failure injection & system validation | BLOCKED | QA / recovery owner | Existing offline fault fixtures are useful but do not cover real systemd, real power loss or complete recovery. A claim-by-claim VM/power-loss procedure plan exists (`PHASE1_VM_EVIDENCE_PLAN.md`: prerequisites P1–P4, procedures V1–V15 mapped to gates, evidence-identity requirements); plan only, nothing executed. | Disposable-VM tests for process kills, interrupted installs/downloads, corrupt files, denied permissions, resource exhaustion, reboot/offline behavior, service restart and recovery; archive results and exact image/artifact identity. |
| G12 Supported hardware & user acceptance | BLOCKED | Hardware / QA owner | [Existing hardware checklist](docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md) marks live checks unverified. The repository contains WSL2 install/rollback/uninstall evidence dated 2026-12-17, future-dated relative to the current review and excluded from gate evidence. No GNOME desktop, voice, memory-pressure, 8 GB hardware or pilot evidence is verified here. | Reconcile the future-dated logs, define supported Ubuntu/GNOME and CPU/GPU/RAM configurations, and validate desktop, real models, voice, switching, load and suspend/reboot on an exact candidate; publish logs and user-acceptance results. |
| G13 Memory compatibility & undo | IN PROGRESS | Data / runtime owner | [Phase 1 progress](../Work_Notes/PHASE_1_PROGRESS.md) records tagged-vector changes and partial undo hardening. L1 vectors are now versioned (`l1_cache_v2` by `EMBEDDER_ID`; legacy rows ignored/untouched, no reindex — see the vector rebuild plan); an opt-in default-off legacy-table retirement prototype (snapshot-first quarantine, transactional DROP with in-transaction verification, diverged-restore refusal, fixture-only — see `PHASE1_L1_RETIREMENT.md`) exists but is not wired in and still needs its admission-coordinated window; undo and blob cleanup are not fully transactional. | Review representative legacy databases without touching live data, reindex/downgrade strategy, accurate indexing status, conflict and crash handling, retention/privacy-safe cleanup. |
| G14 Release governance & artifacts | BLOCKED | Release owner | Existing release/readiness reports refer to historical SHAs. No release candidate has been declared and no signed artifacts have been established for current remote `main`. Build/SBOM scripts exist but have not established a signed release candidate. | Freeze agreed scope; create candidate commit and record exact SHA/tree; run required CI/scans on it; establish licenses and SBOM, build traceable or reproducible artifacts, checksum/sign metadata, install and test those exact artifacts; reconcile documentation and obtain sign-off. |
| G15 Operations & support | IN PROGRESS | Operations / support owner | [SECURITY.md](SECURITY.md) gives a private vulnerability reporting channel; a complete release-specific support and recovery plan is not established. | Publish supported versions/hardware, upgrade/rollback and deprecation policy, sanitized diagnostics and crash/log retention, security response process, known issues, release notes and recovery/support ownership. |
| G16 Controlled pilot | NOT STARTED | Product / QA owner | No current release-candidate pilot evidence supplied. | Pilot the exact signed candidate on a small number of non-critical supported machines over an agreed observation period, with backups, incident reporting, recovery and explicit owner sign-off. |

## Critical interpretation of the proposed checklist

- **Lifecycle issues:** Earlier reports describe fixes for several historical
  sleep/readiness defects. They are not automatically open today, nor are they
  verified fixed on a future release candidate. Reproduce or verify the exact
  current issue and test actual pinned runtime behavior; avoid duplicate or
  misleading bug status.
- **Unloaded versus sleeping:** A server may remain alive while sleeping. A
  boolean alone does not prove memory was reclaimed, and some GPU allocators
  retain memory after model removal. Define state semantics and collect
  process/device measurements appropriate to each backend.
- **Checksums:** A SHA-256 verifies bytes against an expected value; it does not
  by itself authenticate who supplied that value. Trusted provenance, revision,
  signatures where available, licensing and fail-closed verification matter.
- **Safe mode:** A recovery command must not blindly disable services or
  overwrite state. Design and test its scope, access controls, reversibility,
  user-data handling and interaction with Ubuntu recovery first.
- **Security:** No review proves the absence of every possible exploit. Require
  no unresolved known critical/high issues under an agreed policy, independent
  review and a documented residual-risk decision; never bypass approvals for a
  passing demo.
- **Acceptance and time:** There is no reliable completion percentage or
  deadline until scope, owners, environment and severity criteria are agreed.
  A failed or unavailable required gate remains blocked, not assumed green.

## Work sequencing

The proposed stabilization → hardening → validation → recovery → release →
pilot ordering is useful as a planning outline, but dependencies overlap:
**recovery, security and failure injection must be designed and tested during
stabilization**, not deferred until after hardware validation. Continue the
existing Phase 1 safety foundation under this tracker rather than silently
renumbering it. The user's requested Gear 0 / Gear 0.5 / Main Brain /
specialist coordination priorities are recorded in the
[Phase 1 runtime coordination backlog](macubuntu/features/celina/docs/PHASE1_RUNTIME_COORDINATION_BACKLOG.md),
with proposed tier policies explicitly unverified. The user's requested
baseline-first desktop performance work is recorded separately in the
[Phase 1 performance continuation](macubuntu/docs/PHASE1_PERFORMANCE_CONTINUATION.md):
benchmarking, monitoring-first Guardian, preload review, Celina coordination
and measured desktop polish. The
[Phase 1 feature-productionization backlog](docs/PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md)
adds a planned feature matrix, evidence-based promotion, clean installer,
runtime integration and closure of these same release gates. The proposed
[Rayan Connect backlog](docs/PHASE1_RAYAN_CONNECT_BACKLOG.md) inventories and
consolidates cross-device integrations subject to explicit security, privacy
and release-scope review. The [detailed master implementation plan](docs/RAYANOS_MASTER_IMPLEMENTATION_PLAN.md)
orders all workstreams and dependencies without making optional Connect or
performance features automatic first-release requirements. Continue these
alongside admission, recovery, security and the known source-copy race; the
plans are not implementations or release approvals. Freeze optional feature
additions for the release candidate; necessary safety and recovery
implementation remains in scope.

1. Confirm scope, owners, supported platforms and severity policy; preserve the
   current local `main` commits and complete the open-issue inventory.
2. Stabilize admission/identity and installer/data recovery designs; reproduce
   and prioritize actual current lifecycle and security defects.
3. Implement and test fail-closed fixes with isolated fixtures; do not enable
   unsafe disabled operations until replacements are independently reviewed.
4. Pin/verify actual release inputs, run full CI and security scans, and carry
   out integration, failure injection, disposable-VM and hardware checks.
5. Create a candidate SHA, rebuild and test exact release artifacts, reconcile
   old reports, obtain security/recovery/release-owner sign-offs, then run a
   controlled non-critical pilot. If code changes afterward, re-evaluate all
   affected evidence against the new candidate.

No live services, real user data, host installation or external model downloads
were used to create this tracker. It authorizes none of those actions.
