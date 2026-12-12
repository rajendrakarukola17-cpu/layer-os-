# Phase 1 — Independent Security Review Package (2026-12-12)

**Status: materials for independent reviewer (G06). Reviewer must NOT be the author.
Findings gate candidate freeze. Owner: UNASSIGNED.**

## 1. Documents for review

| # | Document | Location | Content |
|---|---|---|---|
| 1 | Threat model | `macubuntu/docs/security/THREAT_MODEL.md` | STRIDE analysis, trust boundaries, attack surface |
| 2 | MCP supply chain | `macubuntu/docs/security/MCP_SUPPLY_CHAIN.md` | MCP server risk assessment, credential isolation |
| 3 | Approval issuer key custody | `macubuntu/docs/security/APPROVAL_ISSUER_KEY_CUSTODY.md` | Key custody model, secret distribution |
| 4 | Trusted-path trace (230 sites) | `macubuntu/features/celina/docs/PHASE1_TRUSTED_PATH_TRACE_20261211.md` | AST enumeration of subprocess/Popen/run_command/execute_tool sites, gate tokens per function, 0 shell=True |
| 5 | BD-5 audit residuals | `macubuntu/features/celina/docs/PHASE1_LINUX_BASELINE_EVIDENCE_20261211.md` | Binding/GPU criteria decisions, latch semantics, memory-release evidence |
| 6 | Real llama-server binding evidence | `macubuntu/features/celina/docs/PHASE1_LLAMA_BINDING_EVIDENCE_20261212.md` | verify_owned_endpoint verified=True at one instant; model load (VmRSS 166700 kB); health OK; chat OK; pid_absent=True after unload; GPU evidence NOT tested (no GPU in VM) |
| 7 | D-06 uninstall redesign | `macubuntu/features/celina/docs/PHASE1_D06_UNINSTALL_REDESIGN_SPEC.md` | Receipt-based, preserve-by-default uninstall design |
| 8 | Model prep record | `macubuntu/features/celina/docs/PHASE1_MODEL_PREP_RECORD_20261211.md` | 32 pins, 8 resolved + 20 HTTP 401 + 3 not-present, license analysis |
| 9 | Acceptance checklist | `macubuntu/features/celina/docs/PHASE1_ACCEPTANCE_CHECKLIST_20261211.md` | G01–G16 gate matrix, evidence separation |
| 10 | Phase 1A closure report | `macubuntu/features/celina/docs/PHASE1A_CLOSURE_REPORT_20261212.md` | Consolidated PART A–E deliverables |

## 2. Code files for review

**Security-critical modules (80% coverage floor required in CI):**

| Module | Path | Purpose |
|---|---|---|
| Approval | `macubuntu/features/celina/celina_pkg/approval.py` | Approval broker client, token issuance/verification |
| Evidence | `macubuntu/features/celina/celina_pkg/evidence.py` | Evidence ledger, tamper detection |
| Config | `macubuntu/features/celina/celina_pkg/config.py` | Configuration, BD-1 enrollment hook |
| Connectors base | `macubuntu/features/celina/celina_pkg/connectors/base.py` | Connector security baseline |
| Net policy | `macubuntu/features/celina/celina_pkg/net_policy.py` | Network access policy, allowlists |
| Tools | `macubuntu/features/celina/celina_pkg/tools/__init__.py` | Tool dispatch, approval-gated execution |
| CLI bridge | `macubuntu/features/celina/celina_pkg/cli_bridge.py` | CLI-to-internal bridge, command validation |

**Additional security-relevant modules:**

| Module | Path | Purpose |
|---|---|---|
| Proc binding | `macubuntu/features/celina/celina_pkg/proc_binding.py` | Kernel endpoint-to-child binding, memory-release measurement |
| Admission enrollment | `macubuntu/features/celina/celina_pkg/admission_enrollment.py` | BD-1 enrollment, lazy gate import, pid:boot:nonce participant |
| Writer gate | `macubuntu/features/celina/celina_pkg/writer_gate.py` | Writer lease, coordinated capture |
| SQLite utils | `macubuntu/features/celina/celina_pkg/sqlite_utils.py` | Production connection defaults (WAL, busy_timeout, foreign_keys) |
| Gear 0 storage | `macubuntu/features/celina/celina_pkg/gear0_storage.py` | Shared storage, backend switching audit |
| Installer | `macubuntu/uninstall.sh` | Uninstall/rollback (D-06 redesign needed) |
| Installer main | `macubuntu/install.sh` | Installer with flock fd 9 lock |

## 3. Security properties to verify

### P1: No shell injection
- **0 `shell=True`** across 230 AST-traced sites (verified in trusted-path trace)
- All subprocess calls use argv-list form
- `_scx_set` scheduler allowlist `^[A-Za-z0-9_][A-Za-z0-9_.+-]{0,63}$` before sudo

### P2: Fail-closed defaults
- Approval broker default-off (never installed by installer)
- BD-1 enrollment default-off (`CELINA_ADMISSION_ENROLL=1` exact, `DRY_RUN!=1` skips)
- D-06 uninstall: preserve-by-default (receipt-based redesign needed)
- Uninstall dry-run: zero mutations

### P3: Endpoint-to-child binding
- `verify_owned_endpoint` requires ALL: pid exists, starttime matches (pid reuse guard),
  argv exact match (value-position only), socket inode ownership
- Verified True on real llama-server (PID 3311, socket inode 25603, starttime 1762)
- Does NOT prove: request-lifecycle binding, restart survival, competing listeners

### P4: Memory release honesty
- `assess_memory_release`: verified requires pid_absent=True AND gpu_pid_absent=True
- Host MemAvailable is context-only, never gates verified
- GPU evidence NOT tested (no GPU in test VM) — gpu_pid_absent=None
- Process exit alone is NOT proof of all resource release

### P5: Supply chain integrity
- 32/32 pins BLOCKED (null SHA-256, licenses not verified)
- 2 artifacts hash-verified in quarantine (smollm2, llama-server b13171)
- Local hash match = consistency with source only, NOT independent trust
- No signatures/mirrors/owner sign-off

## 4. Known limitations (do not over-claim)

| Limitation | Impact |
|---|---|
| String-routed dispatch partially visible to static analysis | `callers=0` means "no static caller found", not "unreachable" |
| Gate tokens in body don't prove gate fires on every path | Presence ≠ enforcement on all code paths |
| Absence of gate tokens doesn't prove ungated | Callers may gate before calling |
| Single-point-in-time binding verification | Doesn't prove request-lifecycle binding or restart survival |
| No GPU in test VM | GPU memory release unverified |
| Process exit ≠ full resource release | No smaps/PSS/Uss leak check, no /proc/<pid>/io |
| Same-source hash only | No independent signatures/mirrors |

## 5. Reviewer responsibilities

1. Read documents 1–7 in order
2. Review code files listed in section 2
3. Verify the trusted-path trace against actual source (sample 10–15 sites)
4. Verify BD-1 enrollment logic (env-gated, fail-closed, rollback)
5. Verify D-06 redesign would preserve user data
6. Provide findings that gate candidate freeze
7. Do NOT approve production pinning (Group 2 approvals needed separately)

## 6. Non-approvals

This review does NOT cover:
- Model pin approvals (Group 2, owner sign-off per artifact)
- Push to origin/main (Group 1, governance decision)
- BD-1 default-on (Group 3, enablement decision)
- Pilot/rollout (Group 5, G16)

## 7. Contact

Reviewer assignment: UNASSIGNED. No key material exists in tree by design.
