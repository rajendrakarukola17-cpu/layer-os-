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
| G01 Lifecycle | Owned-per-request gear05, dispatch, smolLM, micro, mirage unified semantics; latch+CLI; kernel binding + measured memory-release evidence implemented observe-only (`c287c60`, proc_binding) | Full suite green incl. binding suite (live local-socket child) | Binding suite passes in guest too (15); **no real llama-server/model** — V5/V9 pending P2 | None | P2 pins + V5/V9 VM runs; binding/GPU criteria decisions (BD-5 review) |
| G02 Admission/writers | BD-1 enrollment implemented env-gated (`267f124`, default OFF); xproc gate + writer_gate partial | Enrollment/xproc/coordinator suites green (WSL + guest VM) | Guest-VM (TCG) enrollment tests pass; no production wiring | None | Enablement decision (Q4 held); V6 |
| G03 Installer/update/uninstall | Journaled coordinator prototype, stages dry-run guarded; legacy updater disabled; D‑06 reviewed — current uninstall unsafe live (inverted ydotool fix, missing inventory, no snapshot/lock); snapshot/rollback/verify defects fixed with guest proof (§8.4) | Stage/installer fixture sweeps green incl. snapshot-wiring tests | **Live-guest (§§7–8):** stage-00 live rc=0; dry-run zero-write; subset live install + stage‑35/45/70 rc=0; interruption→rollback works (discovery+append fixes); **verify HEALTHY Required 0 under both default-8gb and macos-only profiles** (subset scope). Full stage-set live install on hardware not run | None | Remaining stages live (25/32/33/40/50/55/60/61), V3/V4; D‑06 redesign held |
| G04 Data/migration/backup | Snapshot/sign/sandbox-restore harness; in-place restore **disabled by design** | Backup/storage guard suites green | Backup tamper/sandbox sequence executed in guest (good/tampered/signed all correct, §7); no representative production stores | None | Coordinated capture protocol + V10 |
| G05 Recovery/safe mode | Narrow inspection only | Fixtures only | None | None | V7/V8 VM drills |
| G06 Security review | Fail-closed seams, broker default-off | Security fixture suites green | None | **No independent review** | Reviewer assignment; V12 |
| G07 Supply chain | Pins file 32 BLOCKED; 8 researched (doc only) | Metadata rechecks 2026-12-11 (§D below) | No artifacts verified locally | No sign-off | Per-artifact approval (BD-7) |
| G08 Runtime resources | RAM fail-closed inputs; no reservations | Dispatch RAM fixtures green | None (no measured RSS/GPU) | None | V5/V14 measurements |
| G09 Privacy/data lifecycle | Clipboard fail-closed; redaction spots | Fixture suites green | None | No reviewed assessment | Data-flow review (owner) |
| G10 Automated CI | Local WSL full suite only (exact commands/logs in evidence doc) | 6970 passed at multiple trees | n/a | **No exact-candidate CI** | BD-9 CI procedure (§E) on frozen SHA |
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
| BD-5 lifecycle consolidation | Fixture-unified lifecycle; runner contract stated; **kernel binding + memory-release evidence implemented observe-only** (`proc_binding`, spawn capture in `llama_server`, gear05 capture+assess hooks — no dispatch change) | Binding suite 15 (fake procfs + live child) green in WSL and guest; full suite 7002 | None for real llama-server (V5/V9 pending P2) | Decisions at completion review: binding required-checks enforcement, GPU/host tolerance band, injected-runner seam — then P2 → V5/V9 |
| BD-6 canonical manifest | Inventory done; **no manifest created/wired** | n/a | n/a | Blocked: BD-5 complete **and** G07 trusted pins |
| BD-7 pins (G07) | 32 BLOCKED maintained; 8 researched in doc only | Metadata rechecks (§D) | No artifact downloaded/verified | Owner sign-off per artifact; access-route decisions (20 repos); llama build naming |
| BD-8 VM/hardware (V1–V15,P1–P4) | Plan complete + gaps recorded (evidence §5.12) | Fixture precursors | **Partial (evidence §§6–8):** QEMU guest (TCG, then KVM-as-root) Ubuntu 26.04.1 — power-off drills (idle + mid-publish) passed; live stage-00/dry-run/install-subset (2 recorded failures, verify 13 required gaps); interruption + rollback-gap finding; coordinator kill-matrix 6/6; admission/WAL/backup sequences; D‑06 guest drill. Kernel/destructive/full-install/real-model steps not run | P1 (D-06), P2 (pins), P3 (enablements), P4 (D-04); KVM timing rerun optional (owner elevation) |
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

1. ** governance:** push decision; candidate freeze + gate owners;
   pre-existing-doc commits (with evidence-doc corrections);
   Connect scope decision.
2. **Protected/pins:** BD-1 enrollment implementation + pin regen;
   per-artifact pin approvals + access routes for 20 repos +
   llama.cpp build naming (BD-7/G07); then BD-6 wiring.
3. **Enablements:** admission wiring (Q4), retirement/cutover
   (Q6/Q7), token impl (Q5), D-06 redesign when unheld, key
   ceremony/backend (Q13/Q14), W2 apply decision.
4. **Real environments:** BD-8 VM V1–V15 (incl. binding-mechanism
   selection, GPU-memory criteria, pin re-verification step).
5. **Release machinery:** exact-candidate CI, SBOM/signing,
   independent review (G06), pilot (G16).

Risk order rationale: (2) unblocks all real evidence; (4) produces
it; (5) cannot precede (1)+(2)+(4). **Phase 1 remains NO-GO.**
