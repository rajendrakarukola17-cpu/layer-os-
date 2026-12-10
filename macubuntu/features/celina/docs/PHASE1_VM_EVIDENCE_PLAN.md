# Phase 1 — VM / power-loss / hardware evidence plan (design only)

Status: **plan only — nothing here has been executed.** Every claim below is
currently fixture-proven (WSL, disposable copies, fake servers) at best.
This plan maps each such claim to the real-environment procedure that
could promote it, its pass criteria, and the artifacts that must be
captured. It complements (does not replace)
`docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md` steps G4-1…G4-8 and its
harnesses (`tools/vm-verification-checklist.sh`,
`tools/hardware-release-gate.sh`); where a G4 step already covers a
claim, this plan references it instead of restating it.

## Evidence identity (required for every run)

No run counts unless all of these are recorded with its logs:

- Candidate: `git rev-parse HEAD` + `HEAD^{tree}`, clean-tree proof
  (`git status --porcelain` empty), pushed/remote state noted honestly
- Environment: `uname -a`, `/etc/os-release`, RAM/CPU/GPU/disk model,
  hypervisor + version (or "bare metal"), VM snapshot id taken *before*
  the run, Secure Boot state, root filesystem type
- Operator + reviewer names (sign-off fields; a run without a reviewer
  is a rehearsal, not evidence)
- Full terminal logs, `journalctl` excerpts, and generated CSVs retained
  under a per-run directory named `<candidate-short>-<step>-<date>`

Power-loss method (only): hypervisor hard power-off / snapshot-revert of
the *guest* at marked points. Never host power cuts.

## Prerequisites (blockers before the relevant steps)

| # | Prerequisite | Blocks |
|---|---|---|
| P1 | Fix uninstall defects D-06 (`rm -f` on a directory, unit-name typos, missing cleanups) — fixture/dry-run proven safe patterns exist; live uninstall must not run before this | G4-8 |
| P2 | G07 supply-chain pinning: trusted `llama-server` binary + at least one worker GGUF with recorded SHA-256/license/revision (today: no binary, no model anywhere in the checkout; downloads forbidden) | Steps V5, V9, V11 |
| P3 | Explicit user approval recorded per enablement step (admission wiring, legacy retirement enablement, key ceremonies on real keys) | V6, V7, V10 |
| P4 | Windows-island D-Bus policy gap D-04 fixed or explicitly waived for the run | V12 |

## Claim → procedure map

| # | Claim (fixture-proven) | VM/hardware procedure | Pass criteria | Feeds |
|---|---|---|---|---|
| V1 | All 19 stages: dry-run zero-side-effects; defaults/opt-outs refuse cleanly | Existing G4-1 clean install; then live install interrupted (SIGKILL) at each stage boundary 10→70, classify with installer journal + `install.sh --rollback` dry-run | Live install completes or is classifiable at every interruption point; rollback dry-run lists exact artifacts; host boots clean after | G03, G11 |
| V2 | Stage 00 hard gates (ROOT/OS/ARCH/RAM/DISK/FSTYPE), Secure Boot reported never gated | Run stage 00 on: ext4 VM, btrfs VM, 8 GB VM; Secure Boot on/off variants (observe-only) | Gates pass/fail exactly per recorded environment descriptor; Secure Boot announcement matches `mokutil --sb-state`; no gate silently skipped (override log lines present when used) | G03, G12 |
| V3 | Stage 32: kernel choice guardrails, liquorix unpinned-key fail-closed, xanmod pinned-key flow, reboot requirement | Disposable VM: dry-run (already covered) → live xanmod install → reboot → `uname -r`, DKMS module rebuild status; liquorix attempted live must refuse pre-download | Boots into xanmod kernel; Secure Boot MOK re-enrollment message accurate; liquorix refusal identical on VM (no network fetch attempted — verify via logs/firewall); snapper/rollback path documented | G03, G12 |
| V4 | Stage 34/49 destructive-class opt-ins | VM snapshot: enable snap removal → firefox (deb/flatpak) launches, snapd absent; enable mitigations-off → reboot → `/proc/cmdline` shows `mitigations=off`; then revert both via documented paths | Replacement browser functional; revert restores mitigations (cmdline clean) and snap presence or documented manual path; no data loss in `$HOME` | G03, G05 |
| V5 | Gear 0.5 owned lifecycle: strict identity, confirmed cleanup, memory release | With P2 artifacts only: real owned load/chat/unload cycles; measure RSS of `llama-server` child + system before/during/after; force unconfirmed cleanup (kill child mid-chat in fixture-built harness, operator-switched) | Served-model strict identity matches child argv (capture `ps`/`ss`/cmdline artifacts — the endpoint-binding evidence); after unload, child gone, port free, RSS returns to baseline band; unconfirmed cleanup latches and blocks retry | G01, G08 |
| V6 | Admission gate (xproc): flock record, restart tokens, controller-crash recovery | Wire behind P3 approval in VM: real `dbus_service`/`os_events` participants; SIGKILL controller mid-maintenance and mid-acquisition; service restart consuming tokens | No participant writes during exclusion (DB hashes unchanged outside gate); killed-controller state recovers via `recover_controller` with token/reopen rules intact; restarts complete exactly once per token | G02, G11 |
| V7 | Install coordinator journal: prepared→publishing→committed/rolled_back classification, pre-commit rollback only | VM: kill -9 at each journal transition (fault-injection hooks + hypervisor power-off guest at pointer flip); classify with read-only `recover`; attempt rollback pre/post commit | Every interruption classifies to the documented state matching on-disk tree (spot-check generation pointer + unit files); post-commit rollback refused; pre-commit rollback restores prior generation | G03, G05, G11 |
| V8 | Power-loss durability claims are *not* made by prototypes (best-effort fsync stated) | Guest hard power-off during V7 publish and during V6 maintenance; reboot; re-classify | No state worse than documented `needs-verify`; journals/snapshots hash-verify or fail closed (never silently "ok") | G05, G11 |
| V9 | Persistent latch + operator CLI across real daemon restarts/reboots | With P2: induce real unconfirmed cleanup (V5), restart daemon, reboot guest; `gear05-latch status` from a fresh shell; stop worker manually; `check` → `recover --verified-stopped` | Latch survives restart *and* reboot (file record); daemon refuses dispatch while latched (status endpoint shows it); recovery succeeds only with flag + silent port; wrong-port recovery refused | G01, G08 |
| V10 | Backup/sign/restore chain + L1 retirement on representative DBs | VM copy of representative stores: gate-coordinated `capture_snapshot_set`; tamper a copy → verify fails; sandbox-restore rehearsal; L1 retire under stopped writers (P3) then restore-diverged refusal after a real post-retire write | Signed sets verify; tamper/wrong-key/corruption detected; sandbox copies re-validate; retire leaves v2 intact (lookup hits after), restore refused when diverged (V10c), clean restore round-trips | G04, G13 |
| V11 | Cognition orchestrator mode (default off) | With P2: `CELINA_ESCALATION=orchestrator` on VM; verifier-block and no-brain paths with real brain present/absent | Default (`none`) behavior byte-identical to baseline routing; orchestrator mode never invents answers (empty/model_unavailable paths), verifier block precedes dispatch in logs | G01, G09 |
| V12 | D-Bus cross-UID + island policy | Existing G4-6; prerequisite P4 | Cross-UID rejected fail-closed (socket 0600 or AccessDenied, zero mutations); same-UID JSON valid | G06 |
| V13 | Voice end-to-end | Existing G4-5 with real binaries (P2-adjacent: pinned voice deps) | Non-empty transcript + emotion, TTS WAV non-empty, request_log rows written | G12 |
| V14 | Memory switching/soak | Existing G4-4 (60-min, RSS slope ≤2 MB/h, 0 desktop kills, WAL bounds) | As G4-4 criteria; plus V5 child RSS series attached per load cycle | G08, G12 |
| V15 | Key-custody operator drill | On VM operator account: generate (0600 audit) → sign sets → rotate (old manifests still verify via key_id, new signs carry new key_id) → revoke drill (compromised key_id treated unsigned) | Modes/ownership as designed; rotation overlap verifies both ids; revocation drill produces the documented downgrade-to-unsigned behavior; no key material in logs/artifacts (grep audit) | G04, G14 |

## Sequencing

1. **Phase A (no P2/P3 needed):** V1–V2, V4, V12 (after P4), existing
   G4-1/G4-2/G4-7 — proves installer/gates/destructive stages on real
   guests.
2. **Phase B (needs P1, P2):** V3, V5, V9, V14 — real kernel + real
   server lifecycle/memory.
3. **Phase C (needs P3):** V6–V8 transaction/power-loss matrix.
4. **Phase D (needs P3, some P2):** V10, V11, V13, V15 — data drills,
   cognition, voice, key ceremony.

Each phase's runs are independently sign-off-able; a later phase's
failure does not invalidate earlier phases' evidence (candidate SHA
must still match — re-run affected steps after any code change).

## Explicit non-goals of this plan

- No production wiring is approved by this document.
- WSL results are never citable as VM evidence (different kernel,
  no systemd-as-PID1 parity, no power-loss semantics).
- Passing any step feeds its gate's *evidence*; no gate moves to PASS
  without exact-candidate CI (G10), independent review (G06 where
  applicable), and recorded sign-off.
