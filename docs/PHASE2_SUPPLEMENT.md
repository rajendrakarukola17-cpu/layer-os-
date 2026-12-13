# RayanOS Phase 2 — supplement for OpenCode (preserved verbatim 2026-12-10)

> In addition to the Phase 1 work already documented, preserve and continue the Phase 2 integration-and-reliability plan below. First compare it with the current source and Work_Notes/PHASE_1_PROGRESS.md; the original Phase 2 review describes an older baseline, so do not repeat completed work, treat historical findings as automatically current, or overwrite uncommitted changes. Keep Phase 1 data/recovery/security blockers visible and coordinate overlapping work rather than building a competing plan. Use isolated fixtures, keep security fail-closed, ask before sensitive changes or live operations, and do not call Phase 2 complete without the stated real integration and hardware evidence.

## Phase 2 objective

Continue RayanOS as the evolution of MacUbuntu and Celina. Make it an integration and reliability phase: connect existing features through verified safety boundaries, fix real correctness gaps, protect upgrades and data, and demonstrate the desktop experience on supported hardware. Do not start a rewrite merely because it is possible.

## Original detailed plan

`rayanos-phase2-deep-review-and-plan.md`. It is a proposed plan based on the historical `cbcac8341e8e0b751087ee135ec37735e6c4942b` snapshot; subsequent work has changed the dirty active tree. Its historical red tests and findings must be checked against current progress, not assumed still unfixed. Phase 1 remains incomplete; a Phase 2 task may proceed in parallel only when its prerequisites and safety constraints allow. Phase 2 is not complete or release-verified.

Note (2026-12-10): the referenced `rayanos-phase2-*` files (deep-review plan, file catalog, review leads, red tests) are **not present in this workspace** (checked workspace root and `RayanOS/`). This supplement text is the preserved record; historical contents will not be invented or assumed.

## Phase 2 work packages

| ID | Work to carry forward | Current interpretation |
|---|---|---|
| P2-00 — Baseline and contract | Agree supported Ubuntu/GNOME versions, hardware, default offline/cloud behavior and user journeys; record exact source/evidence; label each capability implemented, tested, blocked, experimental or unverified. Preserve old work and backup. | Current tree is dirty, release scope/owners are not finalized, and no final candidate exists. |
| P2-01 — Real and truthful voice | Ensure fixture/mock ASR cannot be treated as real user speech; real backend or explicit unavailable fallback; verify install order, asset paths, CLI, consent and multilingual real audio. | The mock-ASR guard has fixture tests; real audio and installed integration still need verification. |
| P2-02 — Semantic memory | Correct signed vector encoding/decoding and surface indexing failure; define model/backend identity and prevent incompatible vector-space comparisons; preserve notes and old data; test search in disposable databases. | Tagged-vector and truthfulness changes exist, but Gear 0 tokenizer/inference, old-vector compatibility and reviewed reindex/rollback are still open. Never automatically migrate or reindex real data. |
| P2-03 — Installer and operations | Align install, health and feature management; stage/validate/publish safely; preserve configs, model registry and secrets; cover clean/repeat installs, failed copy, upgrades and rollback. | Incremental fixture-tested safeguards exist; whole app/venv/units/services/data transaction and real VM recovery remain unverified. |
| P2-04 — Database ownership and cutover | Inventory databases, writers, schemas, overrides, WAL/SHM, backup and recovery; design coordinated cutover, interruption and reverse rollback. | Keep the two potentially distinct legacy memory.db stores separate with the correct consumers, and preserve explicit path overrides. No live migration, merging or overwrite without reviewed plan, backups and explicit authorization. |
| P2-05 — Trusted action path | Trace UI/direct/fast entry points through authenticated, argument-bound, single-use approval and broker-owned execution; test replay, cross-user, denial, audit and failure. | Existing broker paths must remain fail-closed until real trusted integration is reviewed and verified. Mock approval is not a production grant. |
| P2-06 — Desktop and continuity | Verify visual appearance, dock, launching, Celina UI, accessibility, GNOME session/reboot, device integrations, permissions and rollback on supported versions. | Existing desktop and continuity code is not proof of actual support or Apple protocol parity. Coordinate with the proposed Rayan Connect audit. |
| P2-07 — Models, performance and release | Verify a small enabled model set, sources, hashes/licenses and real loading; measure target memory, startup, voice and model switching; attach exact-SHA CI, VM and hardware evidence. | Proposed model pins remain BLOCKED/unverified; no release candidate, full CI or target-hardware sign-off exists. Coordinate with the runtime and performance backlogs. |
| P2-08 — Controlled modularization | Split components only after behavior/security contracts and compatibility tests are established; preserve imports and authorization parity. Consider Rust only if profiling identifies a worthwhile boundary and a reversible interface exists. | Prior Rust step is not complete; a rewrite is not a prerequisite for proving the existing system reliable. |

## Definition of completion

Phase 2 requires truthful text, memory, voice and desktop journeys; safe repeatable install/upgrade/rollback; reviewed DB ownership and recovery without unauthorized migration; verified trusted actions or clear denial; pinned/licensed enabled artifacts and honest degraded behavior; clean VM and supported real-hardware testing including reboot, audio, memory pressure and recovery; and evidence for the exact release candidate. Missing evidence remains NOT VERIFIED; overall release remains NO-GO until applicable readiness gates and sign-offs are satisfied.

## Where to look

- `PRODUCTION_READINESS.md` — current gates and release verdict.
- `RAYANOS_MASTER_IMPLEMENTATION_PLAN.md` — current workstreams and dependencies.
- `PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md` — feature inventory and promotion requirements.
- `RayanOS/macubuntu/features/celina/docs/PHASE1_RUNTIME_COORDINATION_BACKLOG.md` — unified model runtime.
- `RayanOS/macubuntu/docs/PHASE1_PERFORMANCE_CONTINUATION.md` — measurement-first performance.
- `PHASE1_RAYAN_CONNECT_BACKLOG.md` — proposed cross-device work.
- `Work_Notes/PHASE_1_PROGRESS.md` — latest chronological progress, tests, failures and limitations.
- `rayanos-phase2-file-catalog.csv` — historical 1,178-file baseline inventory, not a current complete audit.
- `rayanos-phase2-review-leads.csv` — historical automated review leads, not confirmed defects.
- `rayanos-phase2-red-tests.py` — historical baseline probes; compare to the current tree before running or interpreting.

All paths are relative to the downloaded workspace root. Do not delete `Previous_Work/`, apply old patches blindly, touch real user data, enable unsafe paths, install, deploy, commit or push without the owner's authorization.
