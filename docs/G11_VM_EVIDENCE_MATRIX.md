# G11 — VM evidence matrix (V1–V15 status inventory, 2026-12-15)

**Status: inventory — no V-item is VM-executed yet.** Fixture evidence is
labeled as such; nothing below upgrades a fixture pass to VM proof.
Plan source: `macubuntu/features/celina/docs/PHASE1_VM_EVIDENCE_PLAN.md`.

## Prerequisites

| ID | Requirement | Status 2026-12-15 |
|---|---|---|
| P1 | Clean Ubuntu 26.04 VM + snapshot tooling | VM exists (VirtualBox, 8 GB); snapshots are the owner's hypervisor action |
| P2 | Trusted `llama-server` binary + ≥1 worker GGUF with recorded SHA-256/license/revision | **Partial:** 26/32 pins resolved in `models/pins.proposed.json` (proposal only; MANIFEST `pinned_sha` still None, downloads still opt-in). No binary/model downloaded — downloads remain forbidden until owner step-3 review |
| P3 | Explicit user approval per enablement (admission wiring, retirement, key ceremonies) | **Pending owner decisions** (BD-1, D-06 direction) |
| P4 | D-04 island D-Bus policy gap fixed or waived | **Fixed in code (live GNOME run still pending):** extension authenticates senders via `GetConnectionCredentials` (`senderAuth.js`, fail-closed) and now owns `org.macubuntu.CelinaIsland` via `Gio.Bus.own_name`; session policy scopes own/send/receive for the island interface. Structural tests in `test_d04_sender_auth.py`; live Shell behavior remains G4-only |

## Matrix

| ID | Claim | Fixture evidence (Linux, this VM) | VM execution |
|---|---|---|---|
| V1 | 19-stage dry-run zero side effects; interrupted-install classification | Dry-run suites pass for all 19 stages (stubbed mutating commands, HOME byte-identical) | **NOT VERIFIED** — live SIGKILL-at-boundary runs not done |
| V2 | Stage 00 hard gates per environment | Fixture-verified gates + overrides (`test_phase1_stages_00_99_gates_verify.py`) | **NOT VERIFIED** — ext4/btrfs/8 GB + Secure Boot variants not run |
| V3 | Stage 32 kernel guardrails | Fixture-verified (liquorix fail-closed, xanmod pinned flow) | **NOT VERIFIED** — live kernel install + reboot not done |
| V4 | Stage 34/49 destructive opt-ins revertible | Dry-run + opt-out fixtures pass; both now **off by default** | **NOT VERIFIED** — needs snapshot + live revert proof |
| V5 | Gear 0.5 owned lifecycle + memory release | Fake-server fixtures pass (strict identity, latch) | **NOT VERIFIED** — needs P2 real binary/model + GPU host |
| V6 | Admission gate xproc recovery | Prototype fixtures pass; **not wired into production** | **NOT VERIFIED** — needs P3 approval |
| V7 | Install coordinator journal rollback | Fixture fault-injection passes | **NOT VERIFIED** — kill-at-transition VM runs not done |
| V8 | Power-loss durability (best-effort, fail-closed) | Not claimed by prototypes (by design) | **NOT VERIFIED** — guest hard power-off not done |
| V9 | Latch survives restart/reboot | Fixture + CLI tests pass | **NOT VERIFIED** — needs P2 + reboot |
| V10 | Backup/sign/restore + L1 retirement | Fixture tests pass (tamper detection, sandbox restore) | **NOT VERIFIED** — representative-store drill not done |
| V11 | Cognition orchestrator (default off) | Reachability fixtures pass; default `none` unchanged | **NOT VERIFIED** — needs P2 |
| V12 | D-Bus cross-UID rejection | **Live on this VM:** same-UID `GetStatus` OK; UID-1001 probe denied (service unreachable on foreign session bus); policy default-deny traced; P4 island policy gap fixed in code (see above) | **Partially verified locally** — formal G4-6 run with archived logs still pending |
| V13 | Voice E2E | Mock/security fixtures only (mocks never presented as real speech) | **NOT VERIFIED** — needs real binaries/models/mic |
| V14 | Memory switching soak (60 min) | Harness exists (`hardware-release-gate.sh`); criteria recorded | **NOT VERIFIED** — soak not run |
| V15 | Key-custody operator drill | Fixture key custody tests pass | **NOT VERIFIED** — needs P3-approved drill on VM account |

## Sequencing

Phase A (no P2/P3): V1, V2, V4, V12 — runnable on a snapshot VM now.
Phase B (P2): V3, V5, V9, V14. Phase C (P3): V6–V8. Phase D (P3, some P2): V10, V11, V13, V15.
