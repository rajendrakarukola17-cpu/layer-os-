# Pending Work Inventory

Generated: 2026-12-18
Repository: `rajendrakarukola17-cpu/rayanos-phase1` (GitHub also serves it as
`layer-os-` after a rename)
Method: `scripts/audit-pending-work.sh` (source/config/test inventory) +
`scripts/find-pending-doc-work.py` (307 documentation findings) + the existing
project backlogs. Raw outputs are regenerable:
`./scripts/audit-pending-work.sh > pending-work-audit.txt` and
`python3 scripts/find-pending-doc-work.py`.

## Status definitions

- `DISCOVERED` - mentioned in documentation or source comments.
- `CONFIRMED` - verified against the current implementation.
- `IN_PROGRESS` - implementation started.
- `BLOCKED` - requires an external decision, secret, service, hardware or owner.
- `DONE` - implementation and validation completed.
- `WONT_DO` - intentionally rejected, with an explanation.

## Work items

| ID | Source | Description | Status | Priority | Dependencies | Acceptance criteria |
|---|---|---|---|---|---|---|
| PW-001 | `docs/PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md` §1 | Production feature matrix (`docs/PRODUCTION_FEATURE_MATRIX.md`) classifying every feature as CORE/GA/OPTIONAL_GA/BETA/EXPERIMENTAL/DEFERRED/UNAVAILABLE/DEPRECATED/NOT VERIFIED | IN_PROGRESS | High | Owner review | Matrix exists, is traced to code, and never equates enabled with GA |
| PW-002 | backlog §1 cognition lead | Reconcile cognition-module docs ("nine reserved stubs") with `specialist_registry.py` (nine `execution` entries, empty model paths) | CONFIRMED | Medium | Registry owner | Docs and registry agree; no capability claimed without evidence |
| PW-003 | backlog §1 voice lead | Distinguish mock ASR/TTS from real voice; show degraded status; verify real models and permissions separately | BLOCKED | Medium | Real voice models + audio hardware | Real-model E2E evidence; mock never presented as real |
| PW-004 | backlog §1 live-model lead | Validate real pinned model load/inference/latency/peak RAM/cleanup before calling a model healthy | BLOCKED | Medium | Model weights + hardware | Inference evidence, not only integrity checks |
| PW-005 | backlog §1 hardware lead | Clean install, desktop stability, networking, suspend/resume, model execution on authorized VMs and real hardware at 8/16/32 GB | BLOCKED | High | Physical Ubuntu hardware | Recorded per-tier evidence with exact build/model identity |
| PW-006 | backlog §1 integrations lead | Trace defaults and behaviour of optional integrations (AirPlay, mirroring, Celina services) instead of trusting registry flags | DISCOVERED | Medium | Hardware | Hardware/disable/status tests per integration |
| PW-007 | backlog §2 | Feature lifecycle and promotion process (experimental → GA) with enforceable flags and rollback | IN_PROGRESS | High | Owner review | Reviewed progression documented and applied per feature |
| PW-008 | backlog §3 | Production-safe normal installer baseline: Tier A inventory, hardware detection, optional-dep reports, tested rollback | IN_PROGRESS | High | Owner review | Normal install is verified, data-preserving and reversible |
| PW-009 | backlog §4 | Celina runtime productionization: canonical model identity, single lifecycle owner, measured admission, tokenizer/inference, degraded status, crash recovery, provenance | IN_PROGRESS | High | Models + hardware | Runtime evidence beyond source presence |
| PW-010 | backlog §5 | Close release gates: clean-install evidence, CI/security on the exact candidate, VM + representative hardware, upgrade/rollback, reviewed defaults, notes | BLOCKED | High | Release owner, signing authority, hardware | Every gate has exact-SHA evidence and an assigned owner |
| PW-011 | Code scanning (GitHub) | 1,640 open alerts at triage start: fix real production findings, dismiss heuristic/test findings with reasons | DONE | Medium | None | Every alert is fixed, dismissed with a written reason, or tracked |
| PW-012 | `docs/G08_RUNTIME_MEASUREMENTS.md` | 8 GB cgroup pressure soak during model load/switch (RSS/swap/PSI/OOM recovery) | BLOCKED | Medium | Hardware + models | Pressure trace under load; cap enforcement verified |
| PW-013 | `docs/TEST_RESULTS.md` V12 | Service-level cross-UID D-Bus rejection and live island run | BLOCKED | Medium | Multi-user live session | Foreign UID denied and journaled |
| PW-014 | Hardening guide §3.3 | Hot config reload (SIGHUP) | WONT_DO | Low | - | Rejected: `config.py` is protected and import-time; a partial reload would silently leave settings stale. Restart the user service instead. |
| PW-015 | Hardening guide §3.4 | Bounded request queue with HTTP 429 backpressure | WONT_DO | Low | - | Rejected: this is a desktop CLI/D-Bus assistant, not an HTTP server; `events.py` already uses bounded queues |
| PW-016 | Hardening guide §3.2 | Speculative Gear 0 drafting | DEFERRED | Low | - | Not implemented; if added it is experimental and default-off |
| PW-017 | `docs/STATUS.md`, `docs/RELEASE_READINESS.md`, `PRODUCTION_READINESS.md` | Stale CI/model claims pinned to older SHAs | DONE | Medium | None | Dated notes keep every claim tied to the SHA it was measured on |

## Detailed items

### PW-011 - Code-scanning alerts

**Source:** GitHub code scanning (Bandit + CodeQL), 1,640 open alerts.

**Interpretation:** The project's CI gates Bandit at Medium+ only, so the
code-scanning backlog is dominated by Low-severity heuristic classes
(`B603` 595, `B404` 263, `B607` 262, `B110` 197). Real production findings in
this set were fixed in `0d9b237` (durable history redaction, private download
dir, defusedxml parsing, quoted SQL identifiers, privacy-preview re-strip).

**Affected areas:** `macubuntu/features/celina/celina_pkg/`,
`macubuntu/apps/macubuntu-center/`, tests and tools.

**Plan:** fix production findings; dismiss test-fixture and reviewed heuristic
alerts with a written per-class reason via the code-scanning API; keep any
genuine unresolved alert open.

**Acceptance criteria:**

- [x] Every high-severity CodeQL `py/*` alert is inspected.
- [x] Actionable production findings are fixed with tests where practical.
- [x] Remaining alerts are dismissed with a reason or tracked.
- [x] A fresh scan shows no unexplained open alert (0 open).

### PW-001 - Feature matrix

**Source:** `docs/PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md` §1.

**Interpretation:** The project has several overlapping catalogs
(`ops/features.registry.json`, the module manifest, `control.SCHEMA`,
`feature_registry.py`, `EXPERIMENTAL.md`). A single traced matrix must state
each feature's identity, owner, entry point, config, default, failure mode,
rollback path and evidence class.

**Affected areas:** `docs/`, `macubuntu/ops/features.registry.json`,
`macubuntu/features/celina/celina_pkg/feature_registry.py`.

**Plan:**

1. Start from the ops registry and the module manifest.
2. For each feature record the real default and enablement path.
3. Mark evidence as `NOT VERIFIED` unless it exists in the tree.
4. Never promote a feature without the §2 lifecycle review.

**Acceptance criteria:**

- [ ] Matrix exists and covers all registry features.
- [ ] Every entry names its owner module and config source.
- [ ] `CORE`/enabled is never equated with `GA`/verified.
- [ ] Defaults in the matrix match the code and tests.
