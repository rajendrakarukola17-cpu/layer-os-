# Implementation Report

Date: 2026-12-18
Repository: `rajendrakarukola17-cpu/rayanos-phase1` (served as `layer-os-` after
a GitHub rename)
Branch: `main`

## Summary

- Pending items inventoried: 17 (`docs/PENDING_WORK.md`)
- Completed in this session: PW-011, PW-017
- In progress / partially delivered: PW-001, PW-007, PW-008, PW-009
- Blocked on hardware, owners or credentials: PW-003, PW-004, PW-005, PW-010,
  PW-012, PW-013
- Intentionally not done: PW-014, PW-015 (reasons recorded); PW-016 deferred
- Overall verdict is unchanged: **`NOT RELEASE-VERIFIED` / `NO-GO`**

No hardware, UAT, signing or owner gate was marked complete without evidence.

## Changed files

| File | Change | Reason |
|---|---|---|
| `macubuntu/features/celina/celina_pkg/router.py` | Mode/tier policy, per-turn Gear 0.5 reset, default-off gates, config-based escalation, conversation-scoped L1, privacy-preview re-strip | Routing consistency and safe defaults |
| `macubuntu/features/celina/celina_pkg/gear0.py` | Arch-Router gated by `allow_model` + config; L1 rows scoped by conversation/backend; `configured-unverified` status | Never claim unverified inference |
| `macubuntu/features/celina/celina_pkg/main_brain.py` | Served-model identity check and reload before chat | Never answer from a stale model |
| `macubuntu/features/celina/celina_pkg/dispatch.py` | `user_input` matching; early multi-turn refusal; declared reason | Protect conversation context |
| `macubuntu/features/celina/celina_pkg/config.py` | Default-off gates + `get_escalation_mode()` | One config source |
| `macubuntu/features/celina/celina_pkg/control.py` | Allowlisted new bool settings | No-code validated control |
| `macubuntu/features/celina/celina_pkg/model_health.py`, `__main__.py` | `CELINA_MODELS_DIR`, MANIFEST index fix, `--model`, `model-health` dispatch, honest backend labels | Model consistency |
| `macubuntu/features/celina/celina_pkg/feature_registry.py` | New: stable/experimental policy registry, consumed by `doctor.py` | Claims become code |
| `macubuntu/features/celina/celina_pkg/doctor.py` | Reports feature gates | Registry is wired |
| `macubuntu/stages/70-feature-celina.sh` | Configured-model resolution after install, pin conflicts, digest merge, persist only after pull+digest | One model end to end |
| `macubuntu/stages/99-verify.sh` | Effective model, Ollama inventory, digest entry states, unit state, inference kept separate | Verify what is actually served |
| `macubuntu/features/celina/celina_pkg/documents.py` | defusedxml (lazy) for untrusted ODT XML | Hardened parsing |
| `macubuntu/features/celina/celina_pkg/frontier_escalation.py` | Redact free text before durable history; 0600 | No clear-text secret storage |
| `macubuntu/tools/migrate-memory-v45.py` | Quoted SQL identifiers + annotated dynamic SQL | SQL safety |
| `macubuntu/apps/macubuntu-center/installer.py` | Private `mkdtemp` download dir | No predictable /tmp target |
| `macubuntu/features/celina/celina_pkg/memory_wal.py` | Deleted | No caller, no test, undeclared `aiosqlite` |
| Dependency pin files | filelock 4.5.3, ruff 0.17.7, pytest-timeout 2.4.0, idna 3.22, model2vec 0.13.0, protobuf 7.37.0, cryptography 51.0.1, sha2 0.11, md5 0.8, base64 0.23, actions/checkout v7 | Close the 17 Dependabot PRs |
| `AUDIT.md`, `BENCH.md`, `docs/PENDING_WORK.md`, `docs/IMPLEMENTATION_REPORT.md`, `macubuntu/features/celina/docs/{EXPERIMENTAL,CONFIG}.md` | New audit/evidence docs | Pending-work inventory |

## Completed work

### Dependency backlog (17 PRs -> 0)

All open Dependabot PRs were resolved in two verified commits
(`7d0963b`, `3f51e33`): the patch/minor set was applied together with every
pin source so `check_tool_pins_sync` and ops-layer stay green, and the major
set was validated locally. The Rust FFI needed one compatibility fix
(`sha2` 0.11 no longer implements `LowerHex` for its digest).

### P0 core consistency

`13e1ccb`, `310166c`: default-off gates for Arch-Router, Gear 0.5 auto, L1
response cache and background swarm; `mode`/`tier` policy; per-turn Gear 0.5
state; escalation read through config; conversation+backend-scoped L1 rows;
served-model identity before Main Brain chat; early multi-turn dispatch
refusal; `CELINA_MODELS_DIR`-aware model health.

### Installer/model consistency

`e2b428e`, `485d7c7`: Stage 70 provisions the installed runtime's configured
tag (resolved after `install.sh`), merges digest records and persists an
explicit model only after a successful pull + digest. Stage 99 names the
effective model and separates missing/empty/missing-entry/mismatched digest
records, unit state and inference.

### Documentation reconciliation

`1ae9e11`, `a4af63a`, `e831bba`, `68f9074`, `2f13320`: dated baseline notes,
correct clone URL and sudo-free invocation, G08 slice measurements, CONFIG.md,
BENCH.md.

### Security scan triage

`0d9b237`, `6c29e4e`, `2f13320`, `c4bf924`: real production findings fixed
(see table); the remaining heuristic/test alerts are being dismissed with
written per-class reasons.

## Validation

```text
Local full suite (2026-12-18):            exit 0
CI 68f9074 / 4c1ba9f:                     all required checks success (release skipped)
cargo test (celina_rust):                 16 passed
cargo build --release:                    success
ops/bin/verify_layer.sh:                  all gates passed
check_tool_pins_sync.py:                  OK
classify_modules.py --check:              current (327 modules)
update_protected_hashes.py --check:       6/6 match
ruff format --check celina_pkg/ tools/:   338 files formatted
ruff check --select F,E9,B:               All checks passed
```

Focused suites run during the changes: routing/escalation, Gear 0, L1 cache,
Main Brain, dispatch RAM, model health, Stage 70/99 dry-runs, feature registry,
doctor, module boundaries, ops layer.

## Remaining work

| ID | Status | Reason |
|---|---|---|
| PW-001 | IN_PROGRESS | Matrix deliverable not yet written; registry + EXPERIMENTAL.md is the partial foundation |
| PW-003/004/005 | BLOCKED | Real voice models, model weights and supported hardware are absent |
| PW-010 | BLOCKED | Candidate SHA, owners, signing authority and UAT are unassigned |
| PW-012 | BLOCKED | 8 GB pressure soak needs a workload; only a short observation window was recorded |
| PW-013 | BLOCKED | Service-level cross-UID check needs a live multi-user session |
| PW-014/015 | WONT_DO | Documented rationale in `docs/PENDING_WORK.md` |
| PW-016 | DEFERRED | Experimental, not implemented |
| PW-011 | DONE | 0 open code-scanning alerts: production findings fixed, 1,640 reviewed heuristic/test alerts dismissed with reasons |

## Known limitations

- The 8 GB cgroup values were observed (3500M/4200M, zero OOM events), but the
  cap under memory pressure was not soaked.
- No real model inference, GPU/VRAM release, voice E2E or cross-UID service
  check was performed; those remain `NOT VERIFIED`.
- CI green on a commit is not hardware evidence and does not close G4.
- The full local suite log lacks pytest's final count line (the process exited
  0); authoritative counts are CI's.

## Suggested commits

Already pushed, in order:

1. `fix(core): gate experimental paths and verify served model identity`
2. `fix(installer): honour the configured model and verify the effective one`
3. `docs: reconcile model paths, clone URL and dated verification baselines`
4. `fix(installer): resolve the configured model after install.sh; record VM observations`
5. `fix(router): keep --local mode off the cloud tier`
6. `docs(g08): record the observed 8 GB slice ceilings and unit-vs-slice limits`
7. `chore(deps): batch safe dependency bumps and keep pins in sync`
8. `chore(deps): batch major dependency bumps with compatibility fixes`
9. `Clarify Ubuntu-only validation checklist`
10. `fix(security): close the actionable code-scanning findings`
11. `chore(audit): produce AUDIT.md, document experimental features, drop dead memory_wal`
12. `docs(bench): record startup, Gear 0 latency and memory measurements`
13. `feat(core): declarative feature registry for stable vs experimental gates`
14. `docs(config): one page for precedence, change surface, defaults and secrets`
15. `feat(doctor): report feature gates from the registry`
