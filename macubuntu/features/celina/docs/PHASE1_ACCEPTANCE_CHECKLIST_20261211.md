# Phase 1 acceptance checklist (2026-12-11) — every criterion, evidence separated

**Status: working checklist. Phase 1 remains NO-GO — 0/16 gates PASS.**
Columns are kept strictly separate: **Impl** = code/docs exist in tree;
**Fixture** = disposable-copy/fake evidence (WSL, this repo's suites);
**Real** = real-server/VM/hardware/device evidence (none claimed unless
stated); **Release** = exact-candidate CI/review/sign-off/pilot.
A green fixture column never fills Real or Release. Sources:
`PRODUCTION_READINESS.md` (G01–G16), runtime-coordination backlog
items 1–8, `PHASE1_*` design/evidence docs, trace/evidence docs of
2026-12-11. HEAD at writing: `bd62e58…` + uncommitted follow-ups
in flight (see session report for final HEAD).

## A. Readiness gates G01–G16

| Gate | Impl | Fixture | Real | Release | Dependency / next action |
|---|---|---|---|---|---|
| G01 Lifecycle | Owned-per-request gear05, dispatch, smolLM, micro, mirage unified semantics; latch+CLI; kernel binding + measured memory-release evidence implemented observe-only (`c287c60`, proc_binding; sole-listener exclusivity check added 2026-12-12, evidence §9.3, still observe-only) | Full suite green incl. binding suite (live local-socket child) | **Real llama-server binding verified: True** (QEMU KVM guest, smollm2 + llama-server b13171 from quarantine, hash-verified before transfer): verify_owned_endpoint verified=True with starttime-pinned pid, exact argv match, socket inode ownership (25603==25603); model loaded (VmRSS 166700 kB), health check OK, chat completion working; assess_memory_release pid_absent=True after unload; gpu_pid_absent=None (no GPU in VM — unverified context per proc_binding.py docs, not failure). Host/GPU memory-release still needs GPU-enabled host. **WSL-host exclusivity experiment 2026-12-12 (evidence §9.4):** real llama-server verified=True incl. sole-listener check; plain competitor EADDRINUSE; foreign fake endpoint claiming the model rejected for the old pid; VmRSS 169412 / PSS 164349 kB measured; GPU still NOT TESTED (WSL ≠ hardware). | None | P2 pins + V5/V9 VM runs; binding/GPU criteria decisions (BD-5 review) |
| G02 Admission/writers | BD-1 enrollment implemented env-gated (`267f124`, default OFF); xproc gate + writer_gate partial | Enrollment/xproc/coordinator suites green (WSL + guest VM) | Guest-VM (TCG) enrollment tests pass; no production wiring | None | Enablement decision (Q4 held); V6 |
| G03 Installer/update/uninstall | Journaled coordinator prototype, stages dry-run guarded; legacy updater disabled; D‑06 reviewed — current uninstall unsafe live (inverted ydotool fix, missing inventory, no snapshot/lock); snapshot/rollback/verify defects fixed with guest proof (§8.4); stage‑32 degrade-on-upstream-Release-404 and stage‑40 libimobiledevice6 package-name fixes committed (`0254af9`) | Stage/installer fixture sweeps green incl. snapshot-wiring tests; full suite 7064 passed/17 skipped/0 failed on exact main tree (`8eb8304`) | **Live-guest (§§7–8):** stage-00 live rc=0; dry-run zero-write; subset live install + stage‑35/45/70 rc=0; interruption→rollback works (discovery+append fixes); **stage‑32 re-run: degrades gracefully on upstream Release 404 (records failure, continues to sched_ext, no hard-exit)**; **stage‑40 re-run: rc=0 PASS**; **verify HEALTHY Required 0 under both default-8gb and macos-only profiles** (subset scope). Representative store driver: capture+verify ok=True, restore rows+integrity ok, tamper refused, interrupted capture fails closed, gate reopened. Full stage-set live install on hardware not run | None | Remaining stages live (25/33/40/50/55/60/61 confirmed in guest), V3/V4; D‑06 redesign held |
| G04 Data/migration/backup | Snapshot/sign/sandbox-restore harness; in-place restore **disabled by design** | Backup/storage guard suites green | Backup tamper/sandbox sequence executed in guest (good/tampered/signed all correct, §7); no representative production stores | None | Coordinated capture protocol + V10 |
| G05 Recovery/safe mode | Narrow inspection only | Fixtures only | None | None | V7/V8 VM drills |
| G06 Security review | Fail-closed seams, broker default-off | Security fixture suites green | None | **No independent review** | Reviewer assignment; V12 |
| G07 Supply chain | Pins file 32 BLOCKED; 8 researched (doc only) | Metadata rechecks 2026-12-11 (§D below) | **2 artifacts hash-verified in quarantine** (smollm2 SHA-256 `2e8040ce…`, llama-server b13171 SHA-256 `9dfd0678…` — both match pre-recorded digests) but **local hash match = consistency with source only, NOT independent trust**; no signatures/mirrors/owner sign-off; no production pinning | No sign-off | Per-artifact approval (BD-7): G1–G6 in PHASE1_MODEL_PREP_RECORD_20261211.md |
| G08 Runtime resources | RAM fail-closed inputs; no reservations | Dispatch RAM fixtures green | None (no measured RSS/GPU) | None | V5/V14 measurements |
| G09 Privacy/data lifecycle | Clipboard fail-closed; redaction spots | Fixture suites green | None | No reviewed assessment | Data-flow review (owner) |
| G10 Automated CI | Local WSL full suite only (exact commands/logs in evidence doc) | 7064 passed/17 skipped/0 failed on exact trees `fa7bac7` (`426fece8…`) and baseline `753606f` (`930e3e56…`), fresh LF clones, identical method (evidence §9.1–9.2; 312-failure run attributed to invocation PATH by reproduction) | n/a | **No exact-candidate CI** | BD-9 CI procedure (§E) on frozen SHA |
| G11 Failure injection | Offline fault fixtures | Fixtures only | **Guest hard power-off drill passed** (QEMU `kill -9`, stale-boot fail-closed, hashes intact — evidence §6.4); mid-write tear + full V6–V8 matrix not run | None | V6–V8 completion; sign-off |
| G12 Hardware/UAT | Checklist exists, all unverified | Fixtures only | None | No pilot | Supported-config matrix + V2/V13/V14 |
| G13 Memory compat/undo | L1 versioned; retirement prototype default-off | Fixture suites green | None | No rollback approval | Admission-coordinated rollout (BD-1) |
| G14 Release governance | Build scripts exist, unsigned | None for exact artifacts | None | **No candidate/sign-off** | §E procedures; owner assignment |
| G15 Operations/support | SECURITY.md channel only | n/a | None | No release-specific plan | §E support-plan drafting at freeze |
| G16 Controlled pilot | — | — | — | **Not started** | Signed candidate required first |

## B. Workstream items (BD + backlogs)

| Item | Impl | Fixture | Real | Next action / blocker |
|---|---|---|---|---|
| BD-1 enrollment (Q3) | **Implemented** (`267f124`): `admission_enrollment.py` + env-gated `config.py` hook, single-entry pin regen, manifest regen; default OFF | 12 enrollment tests (fresh-interpreter on/off, fail-closed, verified rollback, exclusion blocking) + full suite 6985→6987 green | Enrollment suite passes in QEMU guest (Ubuntu 26.04.1, TCG); hard power-off drill recorded in evidence | Enablement (Q4) held; default-on needs VM evidence + separate approval |
| BD-5 lifecycle consolidation | Fixture-unified lifecycle; runner contract stated; **kernel binding + memory-release evidence implemented observe-only** (`proc_binding`, spawn capture in `llama_server`, gear05 capture+assess hooks — no dispatch change) | Binding suite 15 (fake procfs + live child) green in WSL and guest; full suite 7002 | **Real llama-server binding verified: True** (QEMU KVM guest): verify_owned_endpoint verified=True with starttime-pinned pid, exact argv, socket inode ownership. Host/GPU memory-release still needs GPU-enabled host (VM has no GPU). V5/V9 pending P2 for GPU/crash/power-loss/injected-runner criteria. | Decisions at completion review: binding required-checks enforcement, GPU/host tolerance band, injected-runner seam — then P2 → V5/V9 |
| BD-6 canonical manifest | Inventory done; **no manifest created/wired** | n/a | n/a | Blocked: BD-5 complete **and** G07 trusted pins |
| BD-7 pins (G07) | 32 BLOCKED maintained; 8 researched in doc only | Metadata rechecks (§D) | No artifact downloaded/verified | Owner sign-off per artifact; access-route decisions (20 repos); llama build naming |
| BD-8 VM/hardware (V1–V15,P1–P4) | Plan complete + gaps recorded (evidence §5.12) | Fixture precursors | **Partial (evidence §§6–8):** QEMU guest (TCG, then KVM-as-root) Ubuntu 26.04.1 — power-off drills (idle + mid-publish) passed; live stage-00/dry-run/install-subset (2 recorded failures, verify 13 required gaps); interruption + rollback-gap finding; coordinator kill-matrix 6/6; admission/WAL/backup sequences; D‑06 guest drill. **Real-model test completed:** llama-server b13171 + smollm2 in quarantine-verified guest, verify_owned_endpoint verified=True, model loaded + health + chat OK. Kernel/destructive/full-install steps not run. GPU-memory test needs GPU-enabled host. | P1 (D-06), P2 (pins), P3 (enablements), P4 (D-04); KVM timing rerun optional (owner elevation) |
| BD-9 CI/signing/pilot | Procedures drafted §E below; nothing executed | Local suite only | None | Candidate freeze + owners + key decisions (Q13/Q14) |
| Runtime backlog 1 (Gear0 tokenizer) | Deterministic fallbacks; ONNX disabled | Determinism fixtures | No artifacts/vectors | Reference vectors + trusted artifacts (G07) |
| Runtime backlog 2 (worker selection) | Residency doc + lifecycle fixes this session | Lifecycle suites | None | Consolidation decision after V5 |
| Runtime backlog 3 (canonical identity) | Inventory doc; multiple catalogs coexist (§D) | Identity guard tests | None | BD-6 (above) |
| Runtime backlog 4 (lifecycle mgr/RAM admission) | Dispatch checks; no unified manager | RAM fixtures | No measurements | V5/V14 evidence |
| Runtime backlog 5 (8/16/32GB matrix) | Hypotheses only | None | None | Authorized hardware runs |
| Runtime backlog 6 (runtime contract) | Doc proposed, not enforced | n/a | None | Enforcement decision with BD-5 completion |
| Runtime backlog 7 (legacy catalogs) | Inventoried | Guard tests | None | Reconcile at BD-6 |
| Runtime backlog 8 (truthful health) | Partial (gear05_status etc.) | Fixtures | None | Status-semantics audit at BD-5 completion |
| Trusted paths (trace) | 230-site trace complete; scx/media/ponytail fixed | Suites green | None | Residuals: os_shim exhaustive provenance, MCP dbus allowlist decision (trace §6) |
| Installer/data/admission guards | Prototypes + disabled-by-design restore | Full suite green | None | VM + BD-1 (above) |
| Feature productionization | Guarded matrix; **0 promotions** | Guard suites green | None | Real-evidence promotions only (AGENTS.md rule) |

## C. Performance (planning only) and Connect (audit/design only)

| Item | Status | Evidence | Blocker / next |
|---|---|---|---|
| P0 baseline/Lab | Plan complete, owner unassigned | Guest TCG timings recorded (config import ~0.5 s, router import 3.4–8.8 s — emulator, not representative) | Authorized target hardware |
| P1 Guardian | Monitor-first plan; no code | — | P0 data; privacy/overhead review |
| P2 preload/LAUNCH optimizer | Existing stage measured-by-inspection only | Dry-run fixtures | Real-disk measurements (V-plan adjacent) |
| P3 Celina↔desktop coordination | Design tied to lifecycle manager | Fixtures | V5/V14 measurements |
| P4 perceived-speed polish | Deferred until baseline | — | P0 data |
| Connect audit | **Done** (ownership map) | Source trace | — |
| Connect threat model | **Done as outline** (evidence §5.11) | STRIDE table | Owner scope decision |
| Connect architecture | Options+recommendation drafted (evidence §7: LAN mTLS w/ QR pairing + SAS recommended; unauthenticated TCP and cloud-relay rejected with reasons); not implemented | Doc only | Pairing/transport design approval |
| LocalSend verification | Not verified (GUI entry only) | Registry trace | Real-device programmability proof |
| Connect implementation | Not started | None | All above + independent review |

## D. Supply-chain research update (2026-12-11, metadata only — no pins changed)

Method: HF API `?blobs=true` + GitHub releases API, unauthenticated,
no artifact bytes fetched, no token requested/stored.
- **8 resolved rows re-verified MATCH** (SHA-256/size/repo-SHA/license
  identical to Dec 9 research; full table in `PHASE1_PINNING_RESEARCH.md`).
  `other`/empty license rows (LiquidAI ×2, Qwen2.5-Coder,
  brittlewis12) still need card-text license review.
- **20 unresolved repos rechecked: all HTTP 401** unauthenticated
  (full set, this session). 401 ≠ proof a token is required or would
  suffice (gated/private/renamed/auth-gated are indistinguishable
  unauthenticated).
- **3 not-present pins confirmed** against live sibling lists:
  TinyBERT has `onnx/model_qint8_{arm64,avx512,avx512_vnni}.onnx`
  variants (quant decision needed); SpeechBrain has **zero** `.onnx`
  (`.ckpt` only); YOLO11 has **zero** `.onnx` (`.pt` only).
- **llama.cpp:** latest release `v1.1.1` still ships only
  `nightly-tag.txt` (SHA-256 `309288df…`, 7 B). Latest nightly
  `b13171` publishes 38 assets with GitHub API SHA-256 digests
  (e.g. `llama-b13171-bin-linux-arm64-snapdragon.tar.gz`
  `2125be82…`). **No build is named or pinned** — naming one needs
  owner approval; GitHub-published digests are single-source until
  locally re-hashed after an approved download.
- **Model verification procedure (draft, not executed):**
  (1) owner approves source+revision+digest+license per artifact;
  (2) download only via approved channel into quarantine;
  (3) re-hash locally, compare to pin (for runtime use:
  `model_integrity.verify_model_hash_strict` against the signed
  manifest, fail-closed on mismatch);
  (4) record license text + provenance in the pin entry;
  (5) smoke-load on VM (V5), measure; (6) promote pin file +
  MANIFEST together. **Rollback:** remove artifact, restore prior
  pin entry (git revert of the pin commit), clear any latch via
  operator CLI after verified stop; never edit hashes to match a
  downloaded file without step (1) approval.
- **Catalog reconciliation:** `pins.proposed.json` 32 rows =
  7 clean-resolved + 1 brittlewis (general≠SQL) + 3 not-present +
  21 unresolved rows/20 repos (trace doc §5). Parallel catalogs:
  `download_models.MANIFEST` 32, `models.yaml` 29 specialists,
  `gear05.WORKER_MODELS` 4, `SMOLLM_MODELS` 3 — BD-6 must unify
  or explicitly supersede these, with filename-case corrections.

## E. Release-preparation procedures (drafts — none executed)

- **Exact-candidate CI (G10):** freeze candidate SHA+tree (clean
  status proof) → CI job on that SHA in a pinned container
  (Ubuntu, locked deps from `requirements*.txt` freezes) running
  the documented full command (`pytest macubuntu/tests -o
  addopts='' -p no:cacheprovider -q`) + stage dry-run sweeps →
  retain logs/environment/pip-freeze as artifacts → any failure
  = new candidate, never patch-in-place. Owner: UNASSIGNED.
- **SBOM/signing (G14):** SBOM from locked Python deps + system
  packages + model pins (with licenses) → build artifacts →
  checksum + sign with release key (backend Q13 undecided; key
  ceremony Q14 held) → verify signatures on install (V15 drill).
  Owner: UNASSIGNED. No key material exists in tree by design.
- **Security review (G06):** independent reviewer (not the author)
  receives: threat models (Connect §C, evidence §5.11), trusted-
  path trace (230 sites), BD-5 audit residuals; findings gate
  candidate freeze. Owner: UNASSIGNED.
- **Pilot (G16):** signed candidate only → small non-critical
  cohort on supported configs (matrix from V2) → agreed observation
  period with backup/rollback ready (installer rollback or
  snapshot revert), incident log, explicit go/no-go sign-off.
  Rollback trigger: any data-loss, unrecoverable install, or
  cleanup-uncertain incident → halt + revert cohort to snapshot.
  Owner: UNASSIGNED.

## F. Grouped approvals (single list; recommended order)

**Current state (this session, base HEAD `fa7bac7`, tree `426fece8…`; exclusivity-fix and docs commits follow — see git log for final HEAD):**
- Committed to `main`: `e77c3ac` (installer keepalive fd/stdout closure), `0254af9` (stage-32 degrade + stage-40 package fix), `1808a9b` (_is_tool_error dedupe), `13e7ce6` (module manifest regen), `8eb8304` (slice-a audit reconciliation: storage helper, silent-swallow, Rust panic, MD5 warning, artemis path), `30cb5a2` (checklist evidence), `dd417d0` (Phase 1A closure report), `9481702` (llama-server binding evidence corrections), `c0f5eb5` (vision helper consolidation), `753606f` (module manifest regen after Slice B).
- Full suites on exact trees `fa7bac7` (`426fece8…`) and baseline `753606f` (`930e3e56…`): **7064 passed, 17 skipped, 0 failed** each (WSL, pinned venv, fresh LF clones, identical command/env; evidence §9.1–9.2 — includes 312-run attribution by reproduction).
- Binding exclusivity fix + WSL-host ownership experiment (evidence §9.3–9.4): sole-listener check in `proc_binding` (observe-only; focused binding 31 passed, admission 59 passed, backup/installer 89 passed); model requirements audit `PHASE1_MODEL_REQUIREMENTS_AUDIT_20261212.md` (nothing descoped; earlier descope recommendation withdrawn).
- Guest VM (QEMU KVM/TCG, disposable overlay): stage-32 degrades on upstream Release 404 (records, continues), stage-40 rc=0 PASS, verify HEALTHY Required 0 both profiles, store driver capture+restore+tamper-refused+interrupted-fails-closed all pass, lock-free proof holders_after_15s=0, real llama-server binding verified=True at one instant (PID 3311, socket inode 25603, starttime 1762, VmRSS 166700 kB).
- Pre-existing user work left uncommitted: `OPENCODE_NEXT_AGENT_HANDOFF.md`, `PHASE1_AGENT_HANDOFF.md`, `macubuntu/features/celina/docs/PHASE1_PINNING_RESEARCH.md`.
- **Phase 1 remains NO-GO: 0/16 gates PASS.**

### Group 1 — Governance (enables everything)
- **Push decision:** 103 commits ahead of `origin/main`, not pushed. Push requires separate approval.
- **Candidate freeze + gate owners:** freeze SHA `8eb8304` + tree `45d4e68b`; assign owners to G01–G16.
- **Pre-existing-doc commits:** corrections of record live in evidence docs §§5.4/8 only; do not edit dirty handoffs/`Work_Notes` unilaterally.
- **Connect scope decision:** audit/design/threat-model only; no feature promotion on mock/fixture evidence.

### Group 2 — Protected/pins (unblocks real evidence)
- **BD-1 enrollment implementation + pin regen:** already implemented (`267f124`), default OFF, env-gated. Default-on needs separate approval + VM evidence.
- **Per-artifact pin approvals (BD-7/G07):** 32 pins BLOCKED (null SHA-256, licenses not verified). 8 resolved rows metadata-reverified; 20 repos HTTP 401 (401 ≠ token required); 3 not-present pins confirmed. Owner sign-off per artifact needed before any download.
- **llama.cpp build naming:** no build named/pinned; nightly b13171 publishes 38 assets with GitHub API SHA-256 digests. Naming needs owner approval.
- **BD-6 canonical manifest wiring:** blocked until BD-5 complete + G07 trusted pins.

### Group 3 — Enablements
- **Admission wiring (Q4), retirement/cutover (Q6/Q7), token impl (Q5):** held, need approval.
- **D-06 redesign:** current `uninstall.sh` unsafe to run live (inverted ydotool fix, wrong eBPF scope, unconditional deletes, missing inventory). Receipt redesign direction endorsed but incomplete. Re-scoped P1, not closed.
- **Key ceremony/backend (Q13/Q14), W2 apply decision:** owner unassigned, no key material in tree by design.

### Group 4 — Real environments (produces evidence)
- **BD-8 VM V1–V15:** binding-mechanism selection, GPU-memory criteria, pin re-verification step. Guest VM evidence partial (stages 00/25/32/33/35/40/45/50/55/60/61/70 + verify + store driver + hard power-off drills). Full stage-set on hardware not run.
- **KVM timing rerun:** optional (owner elevation via `wsl -u root`, authorized).

### Group 5 — Release machinery (cannot precede 1+2+4)
- **Exact-candidate CI (G10):** freeze SHA+tree → CI job in pinned container → documented full command + stage dry-run sweeps → retain logs/pip-freeze. Owner: UNASSIGNED.
- **SBOM/signing (G14):** SBOM from locked deps + system packages + model pins → checksum + sign with release key → verify on install. Owner: UNASSIGNED. No key material in tree.
- **Independent security review (G06):** reviewer receives threat models, trusted-path trace (230 sites), BD-5 audit residuals. Owner: UNASSIGNED.
- **Pilot (G16):** signed candidate only → small cohort on supported configs → observation period with backup/rollback ready. Owner: UNASSIGNED. Not started.

**Risk order rationale:** (2) unblocks all real evidence; (4) produces it; (5) cannot precede (1)+(2)+(4). **Minimum to finish Phase 1:** Group 2 approvals (pins + BD-1 default-on decision) → Group 4 VM/hardware evidence (V5/V9 binding, GPU memory, real llama-server) → Group 5 release machinery + independent review → Group 1 push. **Phase 1 remains NO-GO until required evidence and release decision exist.**
