# Phase 1A Closure Report (2026-12-12)

## Candidate state

- **Current tested commit**: `dd417d0650d436bd74aa17c9eac339bfbe20aed0` (HEAD on `main`)
- **Current tested tree**: `08deeec84a2a5a9028435f8f64804302564e1adc`
- **Ahead of origin/main**: 106 commits (not pushed — push requires separate approval)
- **Approved frozen release candidate**: NONE — no candidate has been approved or frozen. The current tested commit is NOT a release candidate; it is a development state on `main`.
- **Pre-existing user work**: Preserved, uncommitted (`OPENCODE_NEXT_AGENT_HANDOFF.md`, `PHASE1_AGENT_HANDOFF.md`, `PHASE1_PINNING_RESEARCH.md`, 12 untracked files)
- **Full suite on exact tree**: **7064 passed, 17 skipped, 0 failed** (WSL, pinned venv, `pytest macubuntu/tests -o addopts='' -p no:cacheprovider -q`)

## Committed this session (all explicit-path, explicit-message)

| SHA | Summary |
|-----|---------|
| `e77c3ac` | fix(installer): second sudo-keepalive must not hold tee pipe/lock fd |
| `0254af9` | fix(installer): stage-32 kernel repo failure degrades, stage-40 package name |
| `1808a9b` | refactor(providers): delegate _is_tool_error to router_receipts |
| `13e7ce6` | fix(ci): regenerate module manifest after slice-a storage-helper change |
| `8eb8304` | fix: slice-a audit reconciliation (storage helper, silent-swallow, Rust panic, MD5 warning, artemis path) |
| `30cb5a2` | docs: update acceptance checklist with session evidence |
| `dd417d0` | docs: add Phase 1A closure report with D-06 redesign, CI exact-candidate, security review, Rust proposal, Python simplification, security impact analysis |

## Quarantine artifacts (download authorized — no pin changes)

Both artifacts downloaded to `/home/tester/phase1-env-20261211/quarantine/`, verified by local re-hash against pre-recorded digests:

| Artifact | SHA-256 | Size | Source | License | Status |
|----------|---------|------|--------|---------|--------|
| `smollm2-135m-q4_k_m.gguf` | `2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d` | 105,454,432 B | `bartowski/SmolLM2-135M-Instruct-GGUF` (HF) | apache-2.0 (card tag, no LICENSE file) | ✅ Local hash match |
| `llama-b13171-bin-ubuntu-x64.tar.gz` | `9dfd06783e12d2d03db426fa77497f380acea847b8b3ce1c24b9d6b11b401e9b` | 23,947,989 B | `ggerganov/llama.cpp` nightly b13171 (GitHub) | MIT (llama.cpp) | ✅ Local hash match |

**Both digests match pre-recorded expected values.** Matching checksum = consistency with source only, NOT independent proof of trust. No pins changed; no production use.

## Real-server VM test — COMPLETED with usable results

**Command**: `wsl -d Ubuntu -u root -- bash /mnt/c/Users/USER/AppData/Local/Temp/opencode/run_guest_test.sh`
**Guest**: QEMU KVM, Ubuntu 26.04.1, disposable overlay, boot=`3865a958-23fd-49fa-b920-432eaad29f75`
**Exit code**: 0

| Check | Result |
|-------|--------|
| Model loaded | ✅ VmRSS 166700 kB (was 3932 kB before — confirmed actual model load) |
| Health check | ✅ HEALTH OK |
| Chat completion | ✅ Working ("Paris. Paris is the political, cultural, and...") |
| verify_owned_endpoint | ✅ **verified: True** |
| — process_exists | True |
| — starttime_match | True (starttime-pinned: 1762) |
| — argv_model_match | True |
| — argv_port_match | True |
| — argv_exact_match | True |
| — listening_socket_owned | True (port inode 25603 == pid fd inode 25603) |
| assess_memory_release | pid_absent=True (process terminated), gpu_pid_absent=None (no GPU in VM — unverified context per proc_binding.py docs, not a failure) |

**This is real evidence for BD-5/G01**: endpoint-to-child binding verified on a real llama-server instance with starttime-pinned pid, exact argv match, and socket inode ownership. Memory release per-model evidence (pid absent) confirmed; GPU memory could not be measured (no GPU in VM) — documented as unverified context, not false evidence.

**Not a production pin**: this test used quarantine artifacts only. No pins changed, no BD-6 wiring.

---

## D-06 Uninstall Redesign — Design Document

### Current problems (audit-verified)

`uninstall.sh` removes 41+ paths across three `run sudo rm -f` loops, `/etc/macubuntu` via `rm -rf`, 23 user files, and disables 29 service-loop entries — **without ownership or content checks**. Dry-run echoes; live runs delete. No inventory, no receipt consultation, no snapshot verification.

### Required redesign (receipt-based, preserve-by-default)

**Ownership = installation receipt + content match, never filename/marker/byte-identity alone:**

1. **Consult** newest retained snapshot manifest(s) and ops markers before any removal.
2. **Remove** a file only if a receipt attests macubuntu placed it:
   - `existed:false` entry (installer created the file), OR
   - `existed:true` entry whose shipped content matches current bytes, AND the specific snapshot has been verified to exist, hash-match, and restore safely.
   - Even then: receipt + content match is **attestation, not proof**. Manifests are unsigned records in a root-writable store. Pre-install snapshot proves pre-install state, not what the installer subsequently wrote. Removing the installed replacement does NOT restore an overwritten original — restoration happens only through installer rollback against a verified snapshot.
3. **Preserve and report** everything else:
   - No receipt (pruned, never snapshotted, plain `install`)
   - Receipt but content diverged (user edits since install)
   - Package-owned paths (left to `apt purge` / `flatpak uninstall`)
   - Generated-without-source files
4. **User/system units** handled under their own scopes; package units left to dpkg.
5. **Receipt retention fix required first**: `_snapshot_prune` (common.sh:432) is dead code — never called. Decide retention (prune vs unbounded) explicitly before receipts are load-bearing for uninstall.

**Until approved and implemented, D-06 v3 stays held.** Current uninstall posture remains: current code plus reporting.

### Approval needed

- D-06 redesign approval (grouped approval item #3)
- `_snapshot_prune` retention decision (prune vs unbounded)
- Receipt-based removal logic implementation + tests

---

## G07 Supply Chain — Local Hash Match vs Independent Trust

### Distinction (corrected)

| Evidence type | What it proves | What it does NOT prove | Current state |
|---------------|---------------|----------------------|---------------|
| Local re-hash == published SHA-256 | Integrity against the stated value (file wasn't corrupted in transit) | Independent trust in the publisher/quantizer | ✅ Done for 2 artifacts |
| License tag in HF card/README | Stated license intent | Legally valid license text, distributor rights | ⚠️ Researched, not captured |
| Repo SHA (immutable revision) | Exact source revision | Publisher authenticity | ✅ Recorded for resolved rows |
| Independent signature/mirror | Publisher authenticity | — | ❌ None relied upon |
| Owner sign-off per artifact | Authorization to use | — | ❌ Not obtained |

### G07 status (corrected)

- **32 pins BLOCKED**: null SHA-256, licenses not verified at pin level
- **8 resolved rows**: metadata-reverified (SHA-256/size/repo SHA/license tag match Dec 9 research)
- **Local hash match**: Done for smollm2 + llama-server b13171 (quarantine only, not pinned)
- **Independent trust**: NOT established — no signatures, no mirrors, no owner sign-off
- **Production pinning**: NOT applied — all 32 pins remain BLOCKED

### Approval needed (G1–G6 in PHASE1_MODEL_PREP_RECORD_20261211.md)

- G1: Class A1 pins + downloads (4 apache-2.0 rows)
- G2: Class A2 license decisions (LFM ×2 custom terms, Qwen research-only)
- G3: Class B brittlewis SQL variant decision
- G4: Class C TinyBERT/SpeechBrain/YOLO11 decisions
- G5: llama.cpp build naming (owner decision)
- G6: Class D access routes for 20 HTTP-401 repos

---

## Exact-Candidate CI Procedure (G10)

### Current CI (`.github/workflows/ci.yml`)

Runs on push/PR to main from `macubuntu/` directory:
1. Lint + security tests (ruff, mypy, bandit, pip-audit, detect-secrets, CODEOWNERS, config validation, manifest integrity, version consistency, privilege dropping, bash syntax, ShellCheck, py_compile, JSON validation, 7-way tool parity, zero unpinned references, pin age enforcement)
2. Full test suite (`pytest macubuntu/tests/`) with coverage floors
3. Zero-side-effect dry-run across all profiles + uninstall + Tier B sandbox
4. GNOME schema, eBPF probes, .deb packaging

### Exact-candidate freeze procedure (not yet implemented)

1. **Freeze candidate SHA + tree** (clean status proof) — NOT yet done; current commit `dd417d0` is NOT frozen
2. **CI job on that SHA in a pinned container** (Ubuntu, locked deps from `requirements*.txt` freezes)
3. **Run documented full command** (`pytest macubuntu/tests -o addopts='' -p no:cacheprovider -q`) + stage dry-run sweeps
4. **Retain logs/environment/pip-freeze as artifacts**
5. **Any failure = new candidate, never patch-in-place**
6. **Owner: UNASSIGNED** — needs assignment before candidate freeze

### Approval needed

- CI owner assignment
- Candidate freeze procedure approval
- Pinned container image selection

---

## Security Review Materials (G06)

### Existing documents (independent reviewer receives these)

| Document | Location | Content |
|----------|----------|---------|
| Threat model | `macubuntu/docs/security/THREAT_MODEL.md` | STRIDE analysis, trust boundaries |
| MCP supply chain | `macubuntu/docs/security/MCP_SUPPLY_CHAIN.md` | MCP server risk assessment |
| Approval issuer key custody | `macubuntu/docs/security/APPROVAL_ISSUER_KEY_CUSTODY.md` | Key custody model |
| Trusted-path trace | `macubuntu/features/celina/docs/PHASE1_TRUSTED_PATH_TRACE_20261211.md` | 230 AST sites, 144 functions/70 files, 0 shell=True |
| BD-5 audit residuals | `macubuntu/features/celina/docs/PHASE1_LINUX_BASELINE_EVIDENCE_20261211.md` | Binding/GPU criteria decisions |
| OSS integration blueprint | `macubuntu/docs/audit-reports/OSS_INTEGRATION_BLUEPRINT.md` | 29-project integration review |

### Required for review completion

- Independent reviewer assignment (not the author)
- Review of threat models, trusted-path trace, BD-5 audit residuals
- Findings gate candidate freeze
- **Owner: UNASSIGNED**

---

## Rust Migration Proposal (PART B — Research/Benchmarking Only)

### Current state

`macubuntu/features/celina/celina_rust/` — small FFI library (`celina_gear0_ffi`):
- Edition 2021, cdylib, deps: sha2 0.10, md5 0.7, base64 0.22
- 5 exported functions: gear0_sha256, gear0_md5, gear0_base64_encode, gear0_base64_decode, gear0_ffi_free
- `panic = "abort"` **removed** → unwind default so catch_unwind works in release
- catch_unwind on all FFI bodies, MAX_FFI_INPUT_BYTES guard (64 KiB), CString allocation/free contract documented
- Unit tests for all functions including known vectors

### Recommended split (Python/Rust boundary)

| Component | Technology | Rationale |
|-----------|-----------|-----------|
| AI orchestration | Python | Celina, Main Brain, Gear 0.5, specialist agents |
| Model integrations | Python / native runtimes | llama.cpp, ONNX Runtime |
| Memory + retrieval | Python + optimized native | SQLite with WAL, bounded caches |
| High-frequency system monitoring | Rust | cgroups v2, PSI, proc parsing |
| Resource scheduler | Rust | CPU governor coordination, PSI-aware |
| Privileged action executor | Rust | Landlock, seccomp, capability boundaries |
| Event processing | Rust | zbus/D-Bus, bounded queues |
| Desktop integration | Native Linux services | NetworkManager, PipeWire, etc. |

### Constraints (non-negotiable)

- **No full rewrite** — Python remains primary for AI orchestration
- **No `unwrap`/`expect`/`panic`** in production paths without documented invariant
- **No `unsafe`** without demonstrated need + documented invariants + dedicated tests
- **Benchmark before/after** on named hardware — never claim Rust is faster/smaller unless measured
- **License verification per crate** before adoption (Tokio MIT ✅, PyO3/Wasmtime/Aya Apache-2.0 ✅, ripgrep Unlicense ✅, bottom MIT ✅, zbus/rust-landlock NOASSERTION — verify LICENSE files)
- **cargo-audit + cargo-deny** in dependency-security workflow
- **Feature-minimal deps** — no unnecessary dependencies

### Approval needed

- Rust toolchain installation (authorized but not yet done — only if needed for existing Phase 1 requirement)
- First measured slice candidate selection (proc_binding parsers as stdlib-only Rust core behind Python adapter with fallback)

---

## Python Simplification Report (PART C)

### Already completed

| Change | Impact |
|--------|--------|
| Tools monolith split (6,977 LOC → 17 domain modules) | Backward-compatible `__init__.py` re-export hub; SPLIT_PLAN.md followed |
| `_is_tool_error` deduplicated (router_providers.py → delegates to router_receipts) | Single authority for tool error detection |
| `_is_tool_error` test ratchet updated (gear0_storage.py: 3→1 raw connects) | Prevents regression |
| Storage lock retained via context manager (`with _acquire_storage_lock():`) | Fixes lock-release-before-init bug |
| `_shared_conn()` routes through `sqlite_utils.init_production_db()` | Single WAL/busy-timeout/foreign_keys policy |
| `record_backend_switch()` logs + re-raises instead of silent swallow | Storage failures observable |
| Rust `panic=abort` → unwind default | catch_unwind FFI guards work in release |
| `gear0_md5()` docstring warns MD5 is non-security | Security documentation |

### Remaining simplification opportunities (marginal)

- `from __future__ import annotations` flagged by simple AST scan as "unused" — **false positive**, it's a legitimate future-annotations import
- No other obvious duplication found in key modules (gear0.py, gear05.py, model_selector.py, model_router.py, provider_router.py, router.py, main_brain.py, memory.py, approval_broker.py, model_health.py, llama_server.py, sqlite_utils.py, proc_binding.py, admission_enrollment.py, writer_gate.py)

### Constraints

- Preserve public APIs through compatibility adapters
- Ruff for linting/formatting (not yet in venv — adoption is a recorded future step)
- stdlib before new dependencies
- Lazy imports only when they measurably improve startup/memory
- Bounded caches with clear eviction policies
- No `eval`/`exec` for agent content, no unsafe `pickle` on untrusted data, no `shell=True`

---

## Security Impact Analysis

### Security controls preserved (none simplified away)

- Authorization, authentication, input validation, path validation, approval requirements
- Audit logging, model integrity checks, secret protection, MCP permissions
- Fail-closed seams, broker default-off, landlock policy, sandboxing
- No `shell=True` in trusted path trace (230 sites, 0 shell=True)
- `_scx_set` scheduler allowlist before sudo
- Ponytail network clone removed (fail-closed install)
- MCP media width/height/steps validated/clamped
- Spotlight rofi payload validation (absolute/http(s) only, file:// home+netloc-confined)
- os_shim http(s)-only + non-str refusal

### Security gaps (need approval to address)

- G06: No independent security review (reviewer unassigned)
- G07: 32/32 pins BLOCKED (null SHA-256, licenses not verified)
- G14: No signing keys, no SBOM, no release key ceremony
- BD-1 default-on: implemented but default OFF; enablement needs approval
- D-06: Current uninstall.sh unsafe for live use (unconditional deletes, no inventory)

---

## Rollback Strategy

### Installer rollback (snapshot-based)

- `snapshot_file()` captures pre-install bytes (mode, uid, gid, SHA-256) before `write_root_file`/`copy_root_file`
- `rollback_all()` restores from snapshots, verifies SHA-256 before restore, removes `existed:false` files
- **Coverage is partial**: only `snapshot_file`-covered paths; apt/flatpak/manual installs survive rollback (empirically evidenced)
- **Retention flaw**: `_snapshot_prune` is dead code — snapshots accumulate unbounded
- **Restore weaknesses**: non-atomic `shutil.copy2`, read-modify-write manifest without fsync/atomic rename

### VM rollback

- Guest overlay is disposable and preserved between stages
- `pre32` internal snapshot available for stage-32 revert
- QEMU user-net NAT, no persistent changes to host

### Model rollback

- Delete quarantined artifact, revert pin commit (git revert), clear lifecycle latch via operator CLI after verified stop
- Never edit a digest to match an unverified download without step (1) approval

---

## Test and Acceptance Criteria

### Full suite (must pass before each commit)

`pytest macubuntu/tests -o addopts='' -p no:cacheprovider -q` — **7064 passed, 17 skipped, 0 failed** on exact tree `dd417d0`

### Gate criteria (G01–G16)

All 16 gates: **0 PASS — Phase 1 remains NO-GO** (see PHASE1_ACCEPTANCE_CHECKLIST_20261211.md for full matrix)

### VM test criteria

- Lock-free: holders_after_15s = 0 ✅
- Stage-32: degrades on upstream Release 404 (records, continues) ✅
- Stage-40: rc=0 PASS ✅
- Verify: HEALTHY Required 0 both profiles ✅
- Store driver: capture+restore+tamper-refused+interrupted-fails-closed ✅
- Real llama-server binding: **COMPLETED — verified: True** ✅

---

## Separate Implementation PR Plan

### PR 1 — D-06 redesign (blocked on approval)

- Implement receipt-based removal logic in uninstall.sh
- Fix `_snapshot_prune` retention decision
- Add snapshot verification before removal
- Add preserve-and-report for non-receipted files
- Tests: uninstall receipt tests, dry-run zero-write verification

### PR 2 — CI exact-candidate (blocked on CI owner assignment)

- Document candidate freeze procedure
- Add pinned container job
- Add artifact retention (logs, pip-freeze, environment)

### PR 3 — Security review support (blocked on reviewer assignment)

- Compile review materials package
- Gate findings on candidate freeze

### PR 4 — Rust measured slice (blocked on toolchain + baseline)

- Install rustup in WSL (authorized)
- Establish before/after benchmarks on named hardware
- Implement proc_binding parsers as Rust core behind Python adapter with fallback
- Only proceed if measured benefit proven

### PR 5 — Model pin approvals (blocked on per-artifact sign-off)

- Approve Class A1 pins (4 apache-2.0 rows, correcting hf_path)
- Approve Class A2 license decisions (LFM ×2, Qwen research-only)
- Approve llama.cpp build naming (owner decision)
- Download to quarantine, re-hash, verify (already done for smollm2 + llama-server)

---

## Missing Dependencies / Technical Blockers

| Blocker | Detail | Required |
|---------|--------|----------|
| G07/BD-7 pins | 32/32 BLOCKED: null SHA-256, licenses not verified; 20 repos HTTP 401 | Per-artifact pin approval + access routes for 20 repos + llama.cpp build naming |
| BD-5 real criteria | Endpoint-to-child binding on real llama-server ✅ DONE, host/GPU memory-release (no GPU in VM), crash/power-loss latch (V9), injected-runner enforcement | V5/V9 with GPU for host/GPU memory-release |
| G06 security review | No independent reviewer assigned | Reviewer assignment + review execution |
| G10 exact-candidate CI | No CI on frozen SHA | CI owner + pipeline on pinned container |
| G14 SBOM/signing | No key material in tree | Key ceremony backend (Q13/Q14), SBOM generation |
| G16 pilot | Not started | Signed candidate + pilot cohort |
| D-06 uninstall | Current uninstall.sh unsafe for live use | Receipt redesign approval + implementation |
| BD-1 default-on | Implemented but default OFF | VM evidence + separate approval |
| Rust toolchain | Not installed | rustup installation + baseline benchmarks |

---

## Grouped Approvals Needed (Recommended Order)

1. **Governance**: Push decision (106 commits ahead), candidate freeze + gate owners, pre-existing-doc commits, Connect scope decision
2. **Protected/pins**: Per-artifact pin approvals + access routes for 20 repos + llama.cpp build naming (BD-7/G07); then BD-6 wiring
3. **Enablements**: Admission wiring (Q4), retirement/cutover (Q6/Q7), token impl (Q5), D-06 redesign, key ceremony/backend (Q13/Q14), W2 apply decision
4. **Real environments**: BD-8 VM V1–V15 (binding-mechanism selection, GPU-memory criteria — need GPU-enabled host, pin re-verification)
5. **Release machinery**: Exact-candidate CI, SBOM/signing, independent review (G06), pilot (G16)

**Phase 1 remains NO-GO** until required evidence and release decision exist.
