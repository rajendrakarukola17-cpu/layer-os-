# Release Status — `0.x` Ops+Installer track

**Candidate SHA:** `856d640` (main; verify current with `git rev-parse HEAD`)
**Track:** `0.1.0-rc1` — ops + installer + Celina read-only; Tier-2 actuation fail-closed.
**Overall verdict:** `NOT RELEASE-VERIFIED — NO-GO` until the gates below that can close do close on one SHA and the owner signs off (see `docs/RC1_RELEASE_CHECKLIST.md`).

Each gate records its current status, the evidence, and exactly what would still need to move it to `PASS`/`BLOCKED`. Local VM evidence is labeled as such; nothing below upgrades a fixture/VM run into hardware or reviewer proof.

| Gate | Status | Evidence (current candidate) | Still needed to pass |
|---|---|---|---|
| **G01** Critical defects & lifecycle | IN PROGRESS | Crash/restart rehearsal, evidence-ledger tamper detection (fixture + live), deterministic-chat + broker-grant fixes in this series | GPU memory-release evidence (real GPU host); independent review; candidate SHA assignment |
| **G02** Admission, writers & services | BLOCKED | Admission xproc + shared-gate prototype (fixture tests) | Wire admission enrollment behind opt-in (Phase-1 design exists) + BD-1 owner decision; cross-UID live test already verified on this VM |
| **G03** Installer, update & uninstall | IN PROGRESS | 19/19 stage dry-run zero-write; rollback/uninstall dry-run; D-06 redesign spec exists (`docs/PHASE1_D06_UNINSTALL_REDESIGN_SPEC.md`) | D-06 receipt-based live path; full live install + interrupted-run VM evidence |
| **G04** Data ownership, backup & restore | IN PROGRESS | Signed snapshot-set rehearsal (create → verify → tamper-detect → sandbox restore) PASS; ledger perms hardened | In-place restore protocol (deliberately held); representative-store + no-loss demo on a candidate |
| **G05** Failure recovery & safe mode | IN PROGRESS | Safe-mode runbook, crash-injection fixtures | Remaining failure scenarios on a live install; user-data proof |
| **G06** Privilege, approvals & security | BLOCKED | Broker command client + Tier-2 grant flow wired (fail-closed, zero-action default); unit/red-team suites | Independent reviewer; owner-reviewed broker action registration; G4-7 live socket-activation |
| **G07** Model/dependency supply chain | BLOCKED | 18/32 pins landed (clear MIT/Apache-2.0 licences); 26/32 resolved in proposal; hashes verified | Owner review of 8 flagged-licence pins + 6 nonexistent-repo substitutions; then a download-enabled test on a networked host |
| **G08** Runtime resource management | IN PROGRESS | CPU/slice/ZRAM measurements (VM); `celina-ai.slice` wired live; lean-services stage | GPU + PSI/swap-under-load + multi-tier measurements (real host); VM measurements don't close it |
| **G09** Privacy & data lifecycle | IN PROGRESS | Traced data-flow assessment doc | Independent reviewed data-flow sign-off |
| **G10** Automated CI & integration | PASS (VM/remote) | Full suite green on `856d640` remote + locally; `verify_layer.sh` all gates | Keep green on the final candidate SHA |
| **G11** Failure injection & validation | IN PROGRESS | V1–V15 evidence matrix doc (fixture/live vs VM) | Remaining VM executions (V3–V11, V13–V15) on a candidate |
| **G12** Supported hardware & UAT | IN PROGRESS | Ubuntu 26.04 VM + CPU evidence; `macos-only` + `default-8gb` dry-runs | Multi-tier hardware matrix + real-GPU/user-acceptance |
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
