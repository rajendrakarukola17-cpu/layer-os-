# RayanOS: detailed implementation plan and approach

**Planning status:** Phase 1 safety foundation is incomplete; overall release
verdict is **NO-GO**. This document organizes the user's requested work in the
existing project; it does not mark any unimplemented feature complete or grant
permission to operate on a live installation. The current checkout is dirty on
`local/phase1-foundation` at base HEAD `cbcac8341e8e0b751087ee135ec37735e6c4942b`;
that base is not the identity of the working tree or a release candidate.

**Scope distinction:** The original Phase 1 is the safety foundation. Runtime
coordination, performance, feature productionization and Rayan Connect are
continuation workstreams requested by the user; some depend on that foundation
and extend beyond it. Rayan Connect and optional performance features are not
automatically mandatory for the first production release. Product owner must
confirm release scope rather than allowing the backlog to grow the release
silently. Safety, security, recovery and failure injection start immediately and
run alongside other work—not only at the end.

## Operating rules for every change

1. Work in the actual active project; protect existing uncommitted work, old
   project and backups. Use disposable copies, homes and fixture data for
   tests. Do not commit, push, merge, deploy, change live services or run
   invasive hardware/network tests without user authorization.
2. Inspect current source and caller paths; record the specific defect and
   expected behavior. Reproduce with an isolated failing test where practical.
   Make small, reviewable changes; rerun focused tests and relevant broader
   regressions. Record failures, exclusions and environment, not just passes.
3. Preserve fail-closed approval and intentionally disabled unsafe operations.
   Do not modify protected files or pinned hashes without the required explicit
   user approval and an exact reviewed change. Never invent hashes, provenance,
   hardware results, real model behavior or successful recovery.
4. Identify storage, permissions, concurrency and backward-compatibility effects
   before changes. No migration, deletion, overwriting or combining user stores
   without an approved plan, backups and recovery evidence. Known prototypes
   and simulated tests do not authorize production operations.
5. Update the relevant backlog, progress record and
   [16-gate tracker](../PRODUCTION_READINESS.md) after each increment. A gate
   can pass only on independently reviewable evidence tied to the same final
   candidate and artifacts. Owner roles below are needed roles, **not assigned
   people**; dates and effort remain unestimated until scope/resources are set.

## Dependencies at a glance

```text
Scope/owners + preserved baseline
  ├─> immediate runtime defects + safe degraded behavior ─> integrated model lifecycle
  ├─> writer inventory → admission/drain + crash protocol → safe install/data recovery
  ├─> security/approval + supply chain → trusted feature and adapter promotion
  ├─> feature inventory + contracts ─> staged optional Rayan Connect
  └─> performance baseline ─> monitor-only analysis ─> reviewed reversible tuning
All applicable streams → candidate freeze → exact-artifact CI/VM/hardware/security
→ signed/reviewed release decision → controlled pilot (if approved)
```

These are dependencies, not an instruction to defer security, recovery or
failure testing. Different tracks can advance together when their boundaries
are understood. A live system cannot be considered safely coordinated merely
because a fixture, lock or document exists.

## Workstream A — Baseline, inventory and decisions

**Why:** The project has many source files, historical claims and dirty local
changes; feature and release status must be tied to evidence, not filenames.

1. Preserve and inventory the current working tree and user-retained backups;
   document base SHA, uncommitted patch/untracked files and test environment
   without overwriting or cleaning them. Use the
   [repository review](RAYANOS_REPOSITORY_REVIEW.md) and its inventory as leads,
   not a complete audit. Confirm supported Ubuntu/GNOME, hardware tiers,
   core/optional product scope, risk policy, release owner and reviewers.
2. Trace actual installer, runtime and service entry points and defaults;
   identify stale docs, model catalogs, direct/legacy launchers, installed
   artifacts, storage owners and optional dependencies. Produce the planned
   `docs/PRODUCTION_FEATURE_MATRIX.md` with separate importance, maturity,
   runtime availability and NOT VERIFIED dimensions. Reconcile the nine
   cognition entries' conflicting registry/docs descriptions by tracing actual
   reachability; do not label them independently functional models by default.
3. Classify only what has evidence. Keep research and risky integrations opt-in,
   optional GA optional, and voice/model degraded status honest. Update the
   feature matrix, handoff and user-facing docs as evidence evolves.

**Done when:** Scope, owners, entry paths, feature/default inventory and evidence
are reviewed; unresolved cases remain NOT VERIFIED. Applicable gates: G01,
G06–G07, G09–G10, G12 and G14–G15. See the
[feature-productionization backlog](PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md).

## Workstream B — Immediate runtime safety and correctness

**Start here for the next code increments, while C/D begin in parallel.**

1. **Dispatch numeric validation (review R01):** implemented in current source
   with isolated tests for NaN/infinity, negative and invalid/bool inputs,
   invalid candidate RAM minima, loaded/unloaded brain, measurement callback,
   multi-turn guard and no specialist execution or unintended sleep. Finite
   numeric zero remains valid. After the prior implementation and tests were
   unexpectedly absent from the workspace, they were reconstructed; the old
   85/823 results do not validate the replacement. The latest selected offline
   run passed 336, with 1 skipped, 5 deselected and 3 plugin warnings. This is
   fixture evidence, not hardware validation or a release pass; see
   [progress](../../Work_Notes/PHASE_1_PROGRESS.md) for compatibility and logs.
2. **Gear 0.5 identity and cleanup (R02):** reproduce healthy wrong-model,
   occupied/external port, missing identity, process ownership, failed wake,
   failed/false cleanup and concurrent calls with mocks. Design truthful failure
   and resource handling before changing `gear05.py`; do not kill a process the
   instance does not own. Verify pinned server behavior separately on authorized
   hardware. Protect downstream retry from unconfirmed cleanup. An isolated
   investigation and proposed red tests are documented in the
   [Gear 0.5 lifecycle findings](../macubuntu/features/celina/docs/PHASE1_GEAR05_LIFECYCLE_FINDINGS.md);
   endpoint-to-child ownership, shared uncertainty and many fallback paths remain
   open. Explicit no-retry now propagates across selected same-turn specialist
   routing paths. Update: `_llama_generate` now implements owned-per-request
   startup, served-model identity checks and confirmed cleanup with
   `cleanup_uncertain` propagation (fixture-tested on a Windows host; see
   progress record), but endpoint-to-child binding beyond a model-name
   assertion, persistent cross-request uncertainty and real pinned-runtime
   evidence remain open.
3. **Gear 0 correctness (R03):** the unverified synthetic-ID neural reranker
   now uses a labeled lexical fallback, and the synthetic-ID embedder has
   likewise been disabled in favor of the deterministic fallback (fixture-
   tested; status reports `fallback` without opening the Bekko session),
   while stored-vector compatibility/rebuild remains open and untouched.
   Preserve the original cross-process
   reproduction; identify trusted model-specific tokenizers, input tensors/special tokens,
   masks, output pooling and pair scoring; validate against reference vectors
   and real inference. If artifacts are unavailable, report or safely fall back
   rather than ship invented neural semantics. Protect old semantic vectors and
   define reindex/rollback separately.
4. Validate truthful state for missing models, startup, sleep/wake/unload,
   crash and fallback. Keep previous sleep JSON validation and conservative
   no-measurement RAM change covered; track unknown wake state and distinguish
   status, actual resource measurements and reservations.

**Done when:** Each fix has pre-fix reproduction, focused and relevant broader
regression evidence, reviewed failure behavior, no protected-pin drift, and
real pinned-runtime evidence where required. No fixture proves GPU/OS headroom.
Applicable gates: G01, G08, G10–G11 and G13.

## Workstream C — Writer admission, installer and release-source safety

**Why:** Locks cover participants, not all writers; partial app/venv publication
and the reproduced release-source race prevent a safe upgrade claim.

1. Extend the actual writer/child/service inventory, including import-time
   effects, direct and old binaries, timers/socket activation, override roots,
   exec/fork lifetimes and lock ordering. Model failure, races and reboot without
   equating simulator assumptions to implementation. Solve shared root identity,
   durable admission close, enrollment/drain, privileged/legacy bypasses,
   restart authorization and multi-controller ownership before integration.
2. Reproduce release-source race R04 in a deterministic fixture. Design an
   immutable/coordinated source snapshot and provenance checks; metadata alone
   or a second directory listing is not an adversarial atomic snapshot. Verify
   mutation/rename/symlink, interrupted copy, stale READY and rollback scenarios.
   The separate release-preparation prototype remains unintegrated. Update:
   the prototype now re-lists each directory after copying and refuses READY
   on entry-set changes; the deterministic fixture passes on Linux
   (WSL Ubuntu 26.04, 28 passed). Entries added after the final listing
   remain undetected, so an atomic snapshot is still required.
3. Design and implement recoverable installer publication across app, venv,
   units, services and data with clear pre/post-publication crash states. Test
   interruption, disk full, permissions, package failures, old/new launchers,
   startup, restore and uninstall in disposable VMs. Do not re-enable the unsafe
   legacy updater or automatically recover ambiguous publication states.

**Done when:** Reviewed end-to-end admission and recovery design is enforced by
all relevant participants and passes concurrency, crash and VM tests, with
operator-visible unresolved cases. Existing old scripts/bundles are accounted
for. Gates: G02–G05, G10–G11, G14–G15. See
[writer coordination](../macubuntu/features/celina/docs/PHASE1_WRITER_COORDINATION.md),
[admission design](../macubuntu/features/celina/docs/PHASE1_ADMISSION_PROTOCOL_DESIGN.md)
and [release prototype](../macubuntu/features/celina/docs/PHASE1_RELEASE_PROTOTYPE.md).

## Workstream D — Data ownership, backup, migration and safe recovery

1. Complete the [storage map](../macubuntu/features/celina/docs/PHASE1_STORAGE_OWNERSHIP.md)
   with actual consumers, roots, overrides, old versions and backup coverage;
   preserve separate `memory.db` stores and avoid assuming paths are equivalent.
2. Specify data ownership, authentication, SQLite WAL/SHM handling, consistent
   cross-file snapshots, secure archive handling, quotas, integrity, retention,
   restore, downgrade and operator confirmation. Include new Connect storage
   only after the same ownership and writer rules exist.
3. On disposable datasets, inject conflicting roots, concurrent writes, corrupt
   archives, partial backups, interrupted restore and disk/permission failures;
   verify recovery and preservation. Review undo/blob cleanup and old-vector
   compatibility separately. Do not enable DB cutover, state import or checkpoint
   restore apply until coordination and reviewed recovery are complete.

**Done when:** Representative backups and restores are validated without data
loss, including crash/restart and downgrade, with clear manual-recovery limits.
Gates: G02–G05, G09, G11 and G13.

## Workstream E — Security, trust and supply chain

1. Threat-model entry points, privilege and principal binding, prompt injection,
   command arguments, direct tool bypass, clipboard read/write and egress,
   secrets, network services, replay, denial, audit and trusted action ownership.
   Existing trusted-issuer/broker seams deny when unavailable; do not flip them
   merely to pass a demo. Commission independent review and adversarial tests.
2. Inventory actually shipped/enabled model and software artifacts. Verify
   immutable source, trusted digests/signatures where available, licenses and
   provenance; fail closed on absent or tampered artifacts. The 32 blocked
   proposed entries do not mean all are enabled. Review opt-in n8n's unversioned
   `npx` path and real package resolution without running it on the user's host.
3. Keep speculative-execution mitigations on by default; review optional Stage
   49 wording and risk without enabling it. Assess filesystem, D-Bus, systemd
   and network boundaries on actual target systems before promotion.

**Done when:** Required inputs are trusted/pinned, known critical/high findings
are resolved under the agreed policy, approval paths remain fail-closed and
independent review plus residual-risk sign-off exist. Gates: G06–G07, G09–G11,
G14–G15. Security response follows the existing `SECURITY.md` policy.

## Workstream F — One coordinated model runtime

1. Complete B first where its failures block safe use. Trace all actual model
   selectors, workers, server processes and model-health paths. Establish a
   versioned canonical model identity/manifest and a single reviewed lifecycle
   owner; do not create an unconsumed second catalog or replace the router.
2. Define observed versus desired states, readiness, residency, per-task leases,
   process ownership, queue/concurrency and controlled cleanup. Reject stale or
   unknown observations; failed cleanup must not authorize competing loads.
3. Define resource admission using measured peak host/device memory, OS/desktop,
   weights, KV cache and fragmentation, with validated safety margins and
   coordinated reservations. Available-RAM snapshots are not reservations.
   Verify actual backend keep-alive semantics, worker selection and Gear 0's
   deterministic emergency fallback; preserve lazy startup.
4. Test load, unload, refusal, cancellation, crash/restart and fallbacks on
   fixtures, then real pinned model/runtime across approved 8/16/32 GB supported
   configurations. Record identity, peak memory, swap/PSI, GPU behavior and
   latency. Draft `CELINA_RUNTIME_CONTRACT.md` only as a coordination contract,
   distinct from the catalog, and align documentation with enforced behavior.

**Done when:** All active loading paths use the reviewed owner or are explicitly
blocked, and validated end-to-end behavior is evidenced on supported hardware.
Gates: G01, G06–G08, G10–G12. Detailed items are in the
[Gear runtime backlog](../macubuntu/features/celina/docs/PHASE1_RUNTIME_COORDINATION_BACKLOG.md).

## Workstream G — Desktop performance: measure before tuning

1. Inventory current ZRAM, power, preload, scheduler, kernel and GNOME behavior.
   With authorization, establish reproducible baseline boot, app cold/warm
   launch, switching, idle use, frame pacing/interaction latency, suspend/resume
   and AI-load responsiveness. Record p50/p95, sample counts, artifacts, hardware,
   power/thermal state and uncertainty. No fake speed or equivalence claims.
2. Explore a low-overhead, privacy-safe monitoring-only Performance Guardian;
   collect recommendations before applying automatic policy. Evaluate Stage 33's
   existing NVMe skip and any proposed usage-aware warming against real results.
   App-use data needs consent, minimization, bounded retention and deletion.
3. Only after evidence and review, add conservative, reversible, opt-in tuning
   that cooperates with the model lifecycle, avoids competing power/scheduler
   controllers, honors accessibility and stops optional activity under pressure.
   Do not disable security mitigations or force a laptop performance governor.

**Done when:** Each accepted change has before/after evidence, no unacceptable
regression, safe disable/recovery and supported-hardware review. Optional
performance extras are not automatically release requirements. Gates: G05–G06,
G08–G12 and G15. Detailed scope is in the
[performance continuation](../macubuntu/docs/PHASE1_PERFORMANCE_CONTINUATION.md).

## Workstream H — Rayan Connect, optional staged ecosystem

1. Audit the existing continuity, iOS, clipboard, LocalSend, GSConnect,
   AirPlay, mirroring, discovery, D-Bus, systemd and installer paths; map actual
   capability, dependencies, trust boundary, state, tests and reuse decisions.
2. Design and review the proposed `RAYAN_CONNECT_ARCHITECTURE.md`, thin
   coordinator/adapter boundaries, device registry, authenticated pairing,
   per-device/capability permission, revocation, privacy and recovery. Reuse
   existing broker/capabilities only when truly enforced; preserve current
   clipboard denial when trusted execution is unavailable. Do not infer secure
   policy enforcement in external apps from a local registry.
3. If included in an approved later milestone, deliver a Linux–Android opt-in
   candidate with verified transfer integration and explicit permissions; do
   not promise LocalSend automation/resume until its supported interface is
   verified. Clipboard is off by default; secret detection is imperfect, so
   explicit user sharing and deny-by-default matter. Validate on real devices.
4. Expand Windows/macOS/iOS, notifications and remote input independently,
   only using supported APIs and evidence. Keep Apple protocol research isolated
   and not a core dependency. No unsupported platform or proprietary feature
   claim, automatic full app launch, hidden pairing or broad default activation.

**Done when:** Each capability individually meets its approved scope, privacy,
security, interoperability, clean install/rollback and hardware evidence. This
is not automatically a Phase 1 or first-release blocker if explicitly out of
scope and safely disabled. Gates as applicable: G02–G07, G09–G12 and G14–G15.
See the [Connect backlog](PHASE1_RAYAN_CONNECT_BACKLOG.md).

## Workstream I — Release validation, governance and support

1. Define exact candidate scope and accepted residual risk; preserve optional
   feature defaults. Obtain approval before any commit/merge. Once authorized,
   record exact candidate SHA/tree, build inputs and dependency/model identities.
2. Run required CI, lint/security scans and integration suites on that candidate;
   investigate failures, skipped cases and unavailable plugins. Build traceable
   artifacts, SBOM and checksums/signatures under the agreed trust process.
3. On authorized disposable VMs and supported 8/16/32 GB hardware, validate
   clean install, real model and voice pipelines, services, desktop/network/
   display, suspend/resume, low-memory concurrency, interrupted install,
   corruption, upgrade/rollback and uninstall. Keep recovery backups and logs.
4. Reconcile old SHA/status claims, feature matrix, support policy, privacy,
   operator recovery instructions and release notes with actual results. Obtain
   named independent security, recovery, product and release-owner sign-off.
   Run a controlled non-critical pilot only with explicit approval; re-evaluate
   affected evidence when the candidate changes.

**Done when:** Every applicable existing gate has evidence on the exact shipped
artifact and accountable sign-off. Until then release remains NO-GO. A passing
selected fixture suite is not CI, hardware validation or release authorization.

## Progress tracking template

For each increment record: workstream and issue ID; current behavior and impact;
files/entry points; pre-fix reproduction; precise fix and compatibility effect;
tests with command, environment, results, failures/skips; security/data and
recovery impact; remaining unknowns; reviewers/owner; and candidate/artifact
identity when one exists. Link durable evidence from the relevant backlog,
`Work_Notes/PHASE_1_PROGRESS.md` and `PRODUCTION_READINESS.md`. Do not add
unrelated work simply to mark an item complete.

## Immediate next three increments

1. B1 invalid-RAM input validation is implemented and fixture-tested; retain its
   regression coverage and obtain real-runtime evidence before release.
2. Reproduce and address Gear 0.5 model-identity and cleanup handling (B2),
   coordinating with lifecycle design; in parallel analyze source-snapshot race
   and admission/data recovery (C/D).
3. Begin Connect component inventory and feature classification as **read-only
   planning**, and prepare Gear 0 tokenizer investigation without downloading
   or enabling unverified artifacts. Performance measurement on actual machines
   and release operations require explicit authorization and an agreed setup.
