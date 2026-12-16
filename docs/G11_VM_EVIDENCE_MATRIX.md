# G11 — VM evidence matrix (V1–V15 status inventory, 2026-12-15)

**Status: inventory + partial VM execution (2026-12-16).** V2 (stage-00
gates, one descriptor), V5 (owned lifecycle, CPU), V9 (latch,
process-restart), V12 (D-Bus cross-UID) and **V14 (celina-eventd 60-min
soak)** are PARTIAL PASS on the Ubuntu 26.04 VM; V5/V9 use the pinned
`llama.cpp` b13024 binary + pinned smollm2-135m GGUF. Fixture evidence is
labeled as such; nothing below upgrades a fixture pass to full VM/hardware
proof. See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/`.
Plan source: `macubuntu/features/celina/docs/PHASE1_VM_EVIDENCE_PLAN.md`.

## Prerequisites

| ID | Requirement | Status 2026-12-15 |
|---|---|---|
| P1 | Clean Ubuntu 26.04 VM + snapshot tooling | VM exists (VirtualBox, 8 GB); snapshots are the owner's hypervisor action |
| P2 | Trusted `llama-server` binary + ≥1 worker GGUF with recorded SHA-256/license/revision | **Met for one worker (owner-approved test artifact):** pinned `llama.cpp` `b13024` = commit `2ed8d0971bdc7b488dd58d21fd6ce1a0dc2b5737` built + installed from source on the VM (version check PASS) and `smollm2-135m-q4_k_m.gguf` (105,454,432 bytes, SHA-256 `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d`, matches landed MANIFEST pin) downloaded via the pinned path. Full 32-pin set still owner-gated (RY-03). See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/` |
| P3 | Explicit user approval per enablement (admission wiring, retirement, key ceremonies) | **Pending owner decisions** (BD-1, D-06 direction) |
| P4 | D-04 island D-Bus policy gap fixed or waived | **Fixed in code (live GNOME run still pending):** extension authenticates senders via `GetConnectionCredentials` (`senderAuth.js`, fail-closed) and now owns `org.macubuntu.CelinaIsland` via `Gio.Bus.own_name`; session policy scopes own/send/receive for the island interface. Structural tests in `test_d04_sender_auth.py`; live Shell behavior remains G4-only |

## Matrix

| ID | Claim | Fixture evidence (Linux, this VM) | VM execution |
|---|---|---|---|
| V1 | 19-stage dry-run zero side effects; interrupted-install classification | Dry-run suites pass for all 19 stages (stubbed mutating commands, HOME byte-identical) | **NOT VERIFIED** — live SIGKILL-at-boundary runs not done |
| V2 | Stage 00 hard gates per environment | Fixture-verified gates + overrides (`test_phase1_stages_00_99_gates_verify.py`) | **PARTIAL PASS (archived 2026-12-16):** on this VM (`ubuntu=26.04 arch=x86_64 ram=8GB disk=98GB fs=ext4`, Secure Boot off, Wayland) `install.sh --dry-run --only 00` exited 0 with all hard gates passed, the 106-tool 7-way parity gate green, and a byte-empty fake HOME. Reaching this required making `defusedxml` a call-time import in `tools/web.py` (the module-scope import aborted stage 00 on hosts whose Celina requirements are not installed yet). See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v2_stage00_gates.json`. **NOT VERIFIED** remainder: btrfs + 16/32 GB + Secure Boot-on descriptors, override log lines, live install |
| V3 | Stage 32 kernel guardrails | Fixture-verified (liquorix fail-closed, xanmod pinned flow) | **NOT VERIFIED** — live kernel install + reboot not done |
| V4 | Stage 34/49 destructive opt-ins revertible | Dry-run + opt-out fixtures pass; both now **off by default** | **NOT VERIFIED** — needs snapshot + live revert proof |
| V5 | Gear 0.5 owned lifecycle + memory release | Fake-server fixtures pass (strict identity, latch) | **PARTIAL PASS (CPU, 2026-12-16, `434aeb2`):** real pinned `llama-server` b13024 + real pinned smollm2-135m GGUF — owned load → strict identity → real chat → confirmed unload; child pid/argv/starttime captured, RSS 194.5 MB during, memory back to 98.2% of baseline, port freed. See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v5_gear05_owned_lifecycle.json` | **NOT VERIFIED** remainder: GPU host (VRAM release) + live-child unconfirmed-cleanup fault injection |
| V6 | Admission gate xproc recovery | Prototype fixtures pass; **not wired into production** | **NOT VERIFIED** — needs P3 approval |
| V7 | Install coordinator journal rollback | Fixture fault-injection passes | **NOT VERIFIED** — kill-at-transition VM runs not done |
| V8 | Power-loss durability (best-effort, fail-closed) | Not claimed by prototypes (by design) | **NOT VERIFIED** — guest hard power-off not done |
| V9 | Latch survives restart/reboot | Fixture + CLI tests pass | **PARTIAL PASS (process-restart, 2026-12-16, `434aeb2`):** real `gear05` persistent latch + real `gear05-latch` operator CLI, each step a fresh python process — latch induce → survives restart → `status` (exit 1) → `check` (port free) → `recover --verified-stopped` → `status` (exit 0, empty). See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v9_gear05_latch_persistence.json` | **NOT VERIFIED** remainder: guest **reboot** sub-claim (hypervisor snapshot action) |
| V10 | Backup/sign/restore + L1 retirement | Fixture tests pass (tamper detection, sandbox restore) | **NOT VERIFIED** — representative-store drill not done |
| V11 | Cognition orchestrator (default off) | Reachability fixtures pass; default `none` unchanged | **PARTIAL PASS (2026-12-16, brain-absent half):** with `CELINA_ESCALATION=orchestrator` and no loadable MainBrain GGUF (RY-03), the real router fell through to `tier1_local_fast` without fabricating an orchestrator answer; default `none` routed identically. See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v11_orchestrator_no_brain.json`. **NOT VERIFIED** remainder: real-brain-present path (needs a main-brain GGUF), verifier-block-before-dispatch log ordering |
| V12 | D-Bus cross-UID rejection | **Live on this VM:** same-UID `GetStatus` OK; UID-1001 probe denied (service unreachable on foreign session bus); policy default-deny traced; P4 island policy gap fixed in code (see above) | **PARTIAL PASS (archived 2026-12-16):** same-UID `GetStatus` returned valid JSON (`ok=true`); a throwaway UID could not reach the session bus (`EACCES` on the socket; `/run/user/1000` is 0700) and the service journal recorded zero activity; with the approval broker stopped, Tier-2 `AskPrompt` returned `Denied: trusted broker-owned system executor is unavailable.` Installed `dbus_service.py` was byte-identical to `main` (sha256 `29cf4370…`); the rest of the installed tree was not re-hashed. See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v12_dbus_cross_uid.json`. **NOT VERIFIED** remainder: service-level UID check (the probe never reached D-Bus auth) and D-04 island live GNOME Shell run |
| V13 | Voice E2E | Mock/security fixtures only (mocks never presented as real speech) | **NOT VERIFIED** — needs real binaries/models/mic |
| V14 | Memory switching soak (60 min) | Harness exists (`hardware-release-gate.sh`); criteria recorded | **PARTIAL PASS (2026-12-16, idle soak):** `hardware-release-gate.sh --test soak --minutes 60 --interval 60` on the VM — PID 3915 stable, 0 restarts, RSS slope 0.21 MB/h (limit 2.0), peak RSS drift 0.29% (limit 10%), FD count +3 (limit +16), 0 D-Bus drops, 0 journal warnings, cgroup MemoryPeak 96 MB (within 384 MB max). See `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v14_eventd_soak.json`. **NOT VERIFIED** remainder: concurrent model-load pressure (Gate 1), 16/32 GB profiles, real GPU VRAM release, fresh-user clean-HOME check |
| V15 | Key-custody operator drill | Fixture key custody tests pass | **NOT VERIFIED** — needs P3-approved drill on VM account |

## Sequencing

Phase A (no P2/P3): V1, V2, V4, V12 — runnable on a snapshot VM now.
Phase B (P2): V3, V5, V9, V14. Phase C (P3): V6–V8. Phase D (P3, some P2): V10, V11, V13, V15.
