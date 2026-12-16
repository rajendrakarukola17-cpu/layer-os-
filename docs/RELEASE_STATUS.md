# Release Status — `0.x` Ops+Installer track

**Candidate SHA:** the current `origin/main` (resolve it with `git rev-parse HEAD`; this tracker was last updated at `51e6122`). Evidence cells name the exact commit they were measured on where it matters.
**Track:** `0.1.0-rc1` — ops + installer + Celina read-only; Tier-2 actuation fail-closed.
**Overall verdict:** `NOT RELEASE-VERIFIED — NO-GO` until the gates below that can close do close on one SHA and the owner signs off (see `docs/RC1_RELEASE_CHECKLIST.md`). **This tracker is a local-VM working record; `PRODUCTION_READINESS.md` is the canonical Phase 1 gate tracker and still reads NO-GO. Do not treat a status here as a gate PASS unless the exact `origin/main` SHA's required hosted workflows are also green.**

Each gate records its current status, the evidence, and exactly what would still need to move it to `PASS`/`BLOCKED`. Local VM evidence is labeled as such; nothing below upgrades a fixture/VM run into hardware or reviewer proof.

| Gate | Status | Evidence (current candidate) | Still needed to pass |
|---|---|---|---|
| **G01** Critical defects & lifecycle | IN PROGRESS | **Live crash-recovery PASS** (kill -9 celina.service → systemd restart → active → `evidence_chain_ok: true`); evidence-ledger tamper detection (fixture + live); deterministic-chat + broker-grant fixes | GPU memory-release evidence (real GPU host); independent review; candidate SHA assignment |
| **G02** Admission, writers & services | IN PROGRESS | **BD-1 admission enrollment wired** (default-off behind `CELINA_ADMISSION_ENROLL=1`, config.py hook; prior owner approval); xproc shared-gate tests pass; **cross-UID D-Bus denial PASS on live VM** (foreign UID cannot reach `org.macubuntu.Celina`) | BD-1 default-on owner decision; admission root reconciliation with real installer root; live services E2E |
| **G03** Installer, update & uninstall | IN PROGRESS | 19/19 stage dry-run zero-write; rollback/uninstall dry-run on live VM PASS; stage-00 parity gate now runs on a bare host interpreter (lazy `defusedxml` import; the module-scope import aborted a clean install before stage 70 installs requirements) and its dry-run passed on this VM; D-06 redesign spec exists (`docs/PHASE1_D06_UNINSTALL_REDESIGN_SPEC.md`) but **NOT implemented** (held, owner decision) | D-06 receipt-based removal approval + implementation; full live install + interrupted-run VM evidence |
| **G04** Data ownership, backup & restore | IN PROGRESS | Signed snapshot-set rehearsal (create → verify → tamper-detect → sandbox restore) PASS; ledger perms hardened | In-place restore protocol (deliberately held); representative-store + no-loss demo on a candidate |
| **G05** Failure recovery & safe mode | IN PROGRESS | **Live crash-recovery PASS**; safe-mode runbook; crash-injection fixtures | Remaining failure scenarios on a full live install; user-data proof |
| **G06** Privilege, approvals & security | BLOCKED | Broker command client + Tier-2 grant flow wired (fail-closed, zero-action default); unit/red-team suites; **broker socket-activation live run PASS on the Ubuntu 26.04 VM** (systemd-socket-activate handed fd 3/4; daemon adopted them, health→request→UI approve→execute dispatched, audit written, systemd-owned paths not unlinked) after fixing the dead LISTEN_FDS branch — this is the RC1 §3 socket-activation drill, *not* the `G4-7` partial-install-rollback row in `docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md`; **V12/G4-6 archived run:** same-UID `GetStatus` valid JSON, Tier-2 `AskPrompt` denied with the broker stopped, foreign UID got `EACCES` with zero service-journal activity (`docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/v12_dbus_cross_uid.json`) | Independent reviewer; owner-reviewed broker action registration; production systemd --user socket unit enablement (unit remains default-off by design) |
| **G07** Model/dependency supply chain | BLOCKED | 18/32 pins landed (clear MIT/Apache-2.0 licences); 26/32 resolved in proposal; hashes verified; **live pinned `llama.cpp` b13024 install end-to-end PASS on the VM** (unpinned apt 8681 rejected → pinned clone commit-verified `2ed8d097` → build+install+version check PASS; 4 installer bugs fixed in `12b9583`+`434aeb2`, see `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/`); pinned smollm2-135m download SHA-256 verified | Owner review of 8 flagged-licence pins + 6 nonexistent-repo substitutions; remaining pins still proposal-only |
| **G08** Runtime resource management | IN PROGRESS | CPU/slice/ZRAM measurements (VM); `celina-ai.slice` wired live (cgroup placement verified); lean-services stage; **Crash/restart stable, no leak** (live); **celina-eventd 60-min soak PASS** (RSS slope 0.21 MB/h ≤ 2.0, 0 restarts, 0 D-Bus drops, 0 journal warnings, MemoryPeak ~96 MB; see `docs/G08_RUNTIME_MEASUREMENTS.md`) | GPU + PSI/swap-under-load + multi-tier measurements (real host); VM measurements don't close it |
| **G09** Privacy & data lifecycle | IN PROGRESS | Traced data-flow assessment doc | Independent reviewed data-flow sign-off |
| **G10** Automated CI & integration | PASS (for the fixed SHA) | Hosted CI fully green on `434aeb2`: Celina CI (lint/security/test), CodeQL (5 analyzers), Codacy, ops-layer (install/rollback/health + test suite), macubuntu Security lint-and-security-tests (12 success + 1 skipped); local full suite 7,212/0/18. Earlier `13bd4c1` was red in 3 jobs (mypy annotation on evidence FFI hash + stale module manifest) — fixed in `3b5e230` | Keep green on the final candidate SHA; G10 is one of 16 gates — overall verdict stays NO-GO on G07/G4/owner items |
| **G11** Failure injection & validation | IN PROGRESS | V1–V15 evidence matrix doc (fixture/live vs VM); broker socket-activation live run PASS (RC1 §3, not the G4-7 rollback row); V2 **archived** stage-00 gate run (this VM's ext4/8 GB/Secure-Boot-off descriptor; 106-tool parity gate green; HOME clean); V12 **archived** cross-UID run (same-UID JSON OK; foreign UID `EACCES`; Tier-2 denial; zero journal activity); V1 stage dry-run 19/19; **V5 Gear 0.5 owned-lifecycle PASS on the VM with the real pinned binary + pinned model** (strict identity, real chat, RSS 194.5 MB, memory back to 98.2% of baseline, port freed); **V9 persistent cleanup latch PASS across process restarts** (real `gear05` latch + `gear05-latch` CLI); **V14 celina-eventd 60-min idle soak PASS** (RSS slope 0.21 MB/h, 0 restarts, 0 D-Bus drops, 0 journal warnings, MemoryPeak 96 MB) — see `docs/real-pc-campaign-2026-12/vm-evidence-2026-12-16/` | V9 guest **reboot** sub-claim (hypervisor); remaining VM executions (V3, V6–V8, V10, V11, V13–V15); V2 btrfs/16-32 GB/Secure-Boot-on + live install; V5 live-child unconfirmed-cleanup fault injection; V14 concurrent model-load pressure + 16/32 GB + GPU + fresh-user clean-HOME check |
| **G12** Supported hardware & UAT | IN PROGRESS | Ubuntu 26.04 VM + CPU evidence; one V2 environment descriptor (ext4, 8 GB, Secure Boot off) passes stage-00 gates; `macos-only` + `default-8gb` dry-runs | Multi-tier hardware matrix + real-GPU/user-acceptance |
| **G13** Memory compatibility & undo | IN PROGRESS | memory/undo/journal fixture suites pass | Representative legacy DBs; transactional undo live demo |
| **G14** Release governance & artifacts | BLOCKED | Zipapp build + SBOM verified; SHA-256 manifest path exists | Candidate-SHA assignment + signing authority + tag/release (owner governance act) |
| **G15** Operations & support | IN PROGRESS | Operations runbook added | Release-specific support/recovery plan + owner sign-off |
| **G16** Controlled pilot | NOT STARTED | — | Signed candidate + real pilot machines (owner) |

## What is done in this series (owner-approved decisions)

- Track: `0.x` ops+installer (Celina read-only; actuation stays fail-closed).
- GPU: CPU/Celina evidence used; GPU-offload marked `NOT VERIFIED` (emulated VMSVGA VM).
- Model pins: only clear-licence pins landed; flagged/restricted licences stay proposal-only.
- Branch: work continues directly on `main`.
- Real-PC campaign report committed as historical evidence: `docs/real-pc-campaign-2026-12/`.

## Owner sign-off still required (checked)

- BD-1 admission default-on + D-06 direction.
- RY-03 step-3 pin review (flagged licences + 6 substitutions).
- Independent security reviewer (G01/G06/G09).
- Signing authority + tag/release for `0.1.0-rc1` (G14).
- Pilot machines (G16).
