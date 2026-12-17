# Phase 1 repository audit — reference review, baseline and execution plan

**Assessment date:** 2026-12-16 (UTC)
**Repository:** `rajendrakarukola17-cpu/rayanos-phase1`
**Branch / baseline:** `arena/1c7ea201-rayanos-phase1`, `9fd817e76860e533e4ac85dd46fc4180e9bb9449`
**Working-tree state at assessment:** clean before this report was added; no product-code changes made.
**Decision:** Phase 1 remains **NOT RELEASE-VERIFIED / NO-GO**. This is a risk-directed assessment and proposed execution plan, not a line-by-line audit, security certification, production approval, or claim that every feature works.

## 1. Request interpretation and safety boundary

The request initially called for a repository inspection and plan before execution. After that baseline was recorded, the user explicitly authorized autonomous, evidence-backed fixes. This turn includes a regression-first FAISS result-integrity fix, lint-confirmed unused-import cleanup, Ruff formatting, and the evidence JSON correction. Test dependencies were installed only into an ignored sandbox-local `.venv` for validation. No feature defaults were changed, no integrations enabled, no live installer or production service run, no user data touched, and no release gate promoted. Higher-risk Phase 1 work remains sequenced for separate increments and still requires the relevant VM/hardware/release evidence.

The `AGENTS.md` productionization rule remains controlling: code/documentation presence is not proof of readiness; missing runtime, dependency, hardware, release-candidate, or rollback evidence remains **NOT VERIFIED**. Existing fail-closed behavior and default-off boundaries must not be weakened to make a test/demo pass.

## 2. External reference repositories: what is applicable

### `aw-junaid/Hacking-Tools`

Repository: <https://github.com/aw-junaid/Hacking-Tools>

Its README identifies it as a collection of ethical-hacking tools and malware/research material and explicitly warns that some content links to malware, exploit code, and offensive tooling, for authorized isolated labs only. It is **not** a suitable source to import tools, payloads, exploit code, or dependencies into RayanOS. The only relevant use here is as a reminder to review security-sensitive capabilities for explicit authorization, isolation, default-off behavior, and abuse boundaries. No source code or tool from it was copied or executed.

### `stormzhang/ai-coding-guide`

Repository: <https://github.com/stormzhang/ai-coding-guide>

The guide emphasizes checking behavior against primary/official documentation and making workflows runnable and self-verifiable with full commands and expected results. Applied here as process guidance: each future remediation should start with a concrete reproduction, consult the authoritative RayanOS contract/configuration and relevant upstream documentation, make the smallest scoped change, and report exact test commands/results and limitations. The guide is instructional content, not a specification for RayanOS and not evidence that a product behavior is correct. No guide code or configuration was copied.

## 3. Current repository inventory and baseline checks

Tracked source tree at the branch baseline:

| Inventory | Count |
| --- | ---: |
| Tracked files | 1,370 |
| Python files | 883 |
| Shell scripts | 65 |
| Top-level `macubuntu/tests/test_*.py` test files | 380 |
| JSON files | 39 |
| YAML/YML files | 13 |
| `.github/workflows` files | 8 |

This is a large Ubuntu customization/installer and local-first assistant codebase rooted under `macubuntu/`; 883 Python files and 380 test modules make a genuinely exhaustive manual review inappropriate for a single pass. The plan below is risk-directed and should be executed in independently testable increments.

### Checks actually performed in this workspace

- `bash macubuntu/ops/bin/verify_layer.sh` — **exit 0**. Bash syntax, ops Python compile, ops JSON, registry references, tracked-secret check, unit-source references, stubbed ops self-test, version/pin consistency, and smoke tests passed. ShellCheck was skipped because it is not installed; Python 3.12 import resolution and pytest suites were skipped because the runtime is Python 3.11 and pytest is absent; target-host dependency/preflight checks were skipped on Debian 12.
- `bash -n` across all **65 tracked shell scripts** — **pass**.
- Python `ast.parse` across all **883 tracked Python files** using Python 3.11 — **883/883 parsed**. After building CPython 3.12.12 core from source, the same syntax pass under actual **CPython 3.12.12** also parsed **883/883**. `macubuntu/ops/bin/check_imports.py --static` under CPython 3.12.12 reported **350 modules and 180 third-party import statements** statically OK. These are syntax/static-import checks only; missing runtime extension modules mean they do not replace Python 3.12 pytest/CI execution.
- Initial JSON parse probe found **37/39** tracked `.json` files were standalone-valid. The two exceptions (`v5_gear05_owned_lifecycle.json`, `v9_gear05_latch_persistence.json`) had human-readable `==== ... result: PASS ====` suffixes after the JSON object.
- Added `macubuntu/tests/test_vm_evidence_json_format.py`; ran it **before the fix** and reproduced errors on exactly those two evidence files. Moved the already-recorded `PASS` labels into a top-level `campaign_result` JSON field without changing the other recorded evidence. The regression test passed after the correction; a strict parse of all tracked JSON files is now **39/39 valid**.
- The first test-environment setup attempt exposed that pinned `numpy==2.5.5` requires Python >=3.12. A temporary ignored `.venv` was used for investigation with the project's pinned dependency sets and a temporary `numpy==2.4.6` substitution, matching the Python 3.11 compatibility workaround already documented in historical test evidence. A Python 3.12 standalone install was attempted but blocked by a GitHub release TLS/network failure; TLS verification was not disabled. A separate source build of CPython 3.12.12 from the allowed GitHub codeload source completed the interpreter core, but the host lacks development headers for OpenSSL, zlib, SQLite, bz2 and lzma, so required extension modules were missing and the runtime was not suitable for the full suite. No system packages were installed.
- Full local suite after the code increment, on Python **3.11.2** with that numpy substitution: **7,244 passed, 38 skipped, 1 failed, 11 subtests passed** in about 5 minutes. The sole failure is `tests/test_phase1_stages_00_99_gates_verify.py::test_stage00_gates_pass_with_logged_overrides_and_parity`; the preflight correctly refuses to run Celina under Python 3.11 (requires >=3.12). This is not an authoritative CI run and is not evidence of a Python 3.12 failure. Eight other environment-induced failures from the first invocation disappeared after fixing `PATH` so subprocesses used the test venv.
- Focused regression tests: FAISS/plugin/resource-manager group **43 passed, 4 skipped**; evidence JSON test **1 passed, 7 subtests passed**. Ruff `F,E9,B` over Celina code/tools passed after fixes; `ruff format --check` passed for 338 Python files. `bandit -r celina_pkg/ -ll -q` exited 0 (with informational warnings about test-like text in comments).
- `python3 macubuntu/tools/update_protected_hashes.py --root macubuntu --check` — **6/6 protected hashes match** after changes.
- `python3 macubuntu/tools/unit_hardening_review.py --gate` — **pass**, no unexplained unit findings.
- Re-ran `PATH=.venv/bin:$PATH bash macubuntu/ops/bin/verify_layer.sh` after provisioning the ignored test environment — **exit 0**. The two targeted pytest checks (unit/code parity and embeddings HTTP retry), ops self-test, smoke tests, version/pin checks and static ops checks passed. ShellCheck remained unavailable; Python 3.12 import-resolution and target-host dependency/preflight gates were skipped.

The baseline tree was clean before the initial audit report. This execution increment adds the report, regression tests, a handoff clarification, two formatting-only changes to archived evidence JSON, and used a temporary ignored local test environment. It also tightens FAISS result pairing to reject mismatched ID/score arrays, removes two lint-confirmed unused imports, and formats six files flagged by Ruff. The FAISS mismatch regression was observed failing before the strict-zip fix. A proper Python 3.12 runtime could not be provisioned with the available system build dependencies/network; no Phase 1 release gate is closed by this local run. Historical reports remain distinct from current-branch evidence.

## 4. Phase 1 findings and execution status

Priority is proposed engineering order, not an independently assigned CVSS/severity rating. Repository-level open items below are supported by current Phase 1/readiness documentation; any code fix must first be reproduced against this checkout.

### Completed in this checkout

- **Evidence JSON integrity:** fixed the two archived VM artifacts with trailing text and added a test; strict parser validates all 39 tracked JSON files.
- **FAISS search result pairing:** Ruff identified an unchecked `zip(ids[0], scores[0])`. A regression fixture with two scores but one ID failed to raise before the fix. The code now uses `zip(..., strict=True)` so mismatched arrays cannot silently produce an incomplete ranking. No model semantics or backend defaults changed.
- **Lint and formatting cleanup:** removed unused `dataclasses.field` and `ram_manager` imports; formatted the six source files flagged by the project formatter. Ruff CI lint and format scopes pass locally; Bandit Medium+ scan exited 0.
- **Handoff provenance:** marked an old Windows/local-`main` status snapshot historical and recorded current branch test limitations.

These are bounded local corrections, not closure of release gates or an exhaustive source review.

### P0 — Protect product safety and evidence integrity

1. **Writer admission, service coordination and recovery remain incomplete.** `PRODUCTION_READINESS.md` marks G02 blocked: fixture/prototype coverage does not prove all real writers, service/timer/socket lifecycles, legacy callers, or restart/crash behavior cooperate. Keep admission opt-in/fail-closed until one reviewed protocol covers actual entry points and production roots.
2. **Installer/update publication is not an end-to-end transaction.** G03 is blocked: application, virtual environment, units and data are not atomically published together; the release-preparation prototype is not integrated and directory re-listing still is not an atomic source snapshot. Do not enable the legacy updater or automatic recovery for ambiguous publication states.
3. **Data ownership, migration and restore are not release-ready.** G04 is blocked: coordinated, authenticated, multi-store backups and representative no-loss restore/downgrade evidence are incomplete; apply paths remain disabled by design. Preserve distinct databases and operator overrides.
4. **Trusted approvals and bypass coverage are incomplete.** G06 is blocked: fail-closed broker/issuer seams are an intentional safety property, but a complete independently trusted action path and old/direct entry-point coverage have not been established. Do not bypass or flip fail-closed checks to make actuation demos work.
5. **Model/dependency provenance and candidate evidence need reconciliation.** G07 remains blocked in the readiness tracker. Audit actual shipped/enabled artifacts individually for immutable revision, digest, license, provenance, and download/recovery behavior; do not assume a proposed manifest or historical pin report is current verification.

### P1 — Verify runtime truth, failure handling, and supported scope

6. **Model lifecycle and inference claims need real evidence.** Existing repository reviews identify open questions around Gear 0.5 model/endpoint ownership and cleanup certainty, Gear 0 embedder/tokenizer semantics and stored-vector compatibility, and truthful loaded/healthy status. Reproduce focused regressions first; fixture evidence does not prove pinned-runtime inference, resource use, cleanup, or hardware behavior.
7. **Feature/default inventory is not yet one verified source of truth.** Trace installer stages, ops registry, runtime flags, units, direct callers, dependencies and disabled paths. Reconcile cognition/voice/model/hardware documentation with actual runtime reachability. Keep unsupported and unverified features accurately labeled and optional integrations default-off.
8. **Failure injection, supported hardware and release governance are not closed.** G11/G12/G14 are blocked in `PRODUCTION_READINESS.md`: current evidence does not establish complete power-loss/reboot recovery, supported hardware/user acceptance, or a signed artifact and required checks tied to an exact release candidate.
9. **Some release/status documents are historical.** `README.md`, `docs/STATUS.md`, prior test reports and portions of the Phase 1 backlog contain claims tied to earlier SHAs/environments. The stale Windows/local-`main` snapshot in `PHASE1_AGENT_HANDOFF.md` is now explicitly labelled historical, with this Arena branch and current test limits recorded at the top. Remaining status claims are useful leads, not current-branch test evidence; refresh them only after exact-SHA verification and do not carry over another branch/repository's CI status.
10. **RESOLVED — strict JSON evidence format.** The two VM evidence files now keep the same recorded `PASS` result as a `campaign_result` field inside the JSON object. The new regression test fails on the old format and passes on the corrected artifacts; all 39 tracked JSON files parse strictly. The data was reformatted, not newly rerun or re-verified on hardware.
11. **RESOLVED — FAISS result-pair truncation.** Ruff flagged `zip(ids[0], scores[0])` without strict length checking. A mocked index returning two scores and one ID reproduced silent truncation before the change; `zip(..., strict=True)` now raises `ValueError` instead of returning a partial, potentially misleading ranking. The focused backend/plugin/resource tests pass (43 passed, 4 optional-FAISS skips), and the full Python 3.11 compatibility run is recorded above. This does not validate a live FAISS artifact or model.
12. **RESOLVED — CI lint/format findings.** The configured Ruff lint scope surfaced one `B905` in the FAISS code and two unused imports. The `B905` issue was fixed with explicit strict zipping (regression-tested), and both unused imports were removed. The configured Ruff format scope flagged six source files; they were formatted without intentional behavioral changes. CI-equivalent local Ruff checks and formatting pass. This does not imply the broader `select=["ALL"]` set is clean beyond the CI-enforced scopes.

## 5. Proposed execution sequence

### Phase A — Freeze an auditable baseline (first implementation increment)

- Record the exact branch/commit, clean/dirty status, Python/tool versions, supported test commands, protected-path list, and test environment.
- Provision or use a clean Python >=3.12 test environment; install only declared pinned test dependencies. Run the current targeted tests and full CI-equivalent checks **before** product edits. Save exit codes and logs with current SHA and environment; distinguish skipped gates from passes.
- Reconfirm protected hashes, existing unit-hardening gate, active defaults, and authoritative instructions. Do not alter protected files unless their owning instructions permit it.

**Exit condition:** A reproducible pre-change baseline or a clearly recorded blocker; no test result inferred from prior commits.

### Phase B — Focused regression-first safety work

- For each candidate fix, identify the actual runtime/installer entry point and authoritative configuration; write a minimal failing regression test that demonstrates the current behavior without changing production state.
- Prioritize the G02/G03/G04/G06 boundaries and known model-lifecycle correctness issues. Separate designs/prototypes from integrated enforcement; use disposable filesystems, accounts, VMs and data snapshots for destructive, privilege, service, migration, or recovery testing.
- Make one concern per change; retain fail-closed and default-off behavior. Add missing-dependency, denial, crash, interruption, cleanup and recovery tests as applicable.

**Exit condition:** Reproduction fails before the fix and passes after it; relevant regression suite passes; no fixture is represented as live-system evidence.

### Phase C — Feature and evidence reconciliation

- Trace actual entry points and enabled defaults; create/update the planned production feature matrix only after source/runtime inspection.
- Reconcile stale docs and reports against the exact tested SHA. Convert the two VM evidence artifacts to a truthful documented format without changing their recorded result.
- Verify model identity, integrity, licensing, real inference and resource/cleanup claims separately. Maintain `NOT VERIFIED` where required hardware, signatures, owner decisions or real runtime are missing.

**Exit condition:** Each supported claim links to current evidence and documents limitations; unverified features remain unpromoted.

### Phase D — Candidate gates (not automatically authorized by this plan)

- Run Python 3.12 CI-equivalent tests, lint, type/security/dependency gates and ops-layer checks on the proposed candidate SHA; run VM and hardware scenarios from current checklists on disposable/authorized environments.
- Verify clean install, upgrade interruption, reboot, rollback, backup/restore, service restart, broker/socket activation, cross-UID denial, real pinned model execution, and supported hardware tiers as relevant.
- Re-run protected-path/hash and release checks; obtain responsible security/release-owner review and bind evidence to exact artifact/build inputs before changing any release verdict.

**Exit condition:** All required gates have exact-candidate evidence and approvals. Otherwise keep **NO-GO / NOT RELEASE-VERIFIED**.

## 6. Non-goals and explicit exclusions

- Do not import or execute offensive tooling, payloads, exploit code, or malware from `Hacking-Tools`.
- Do not enable Tier-2 actuation, experimental integrations, model downloads, remote services, or unverified features.
- Do not mutate real user data, run live installer/update/uninstall or privileged system operations, perform destructive recovery, or claim a release gate passed. A pull request is being created only because the user explicitly requested it; that does not authorize merging, deployment, or release promotion.
- Do not delete, invent, or silently alter historical test results; any evidence-format normalization must preserve the recorded values and explicitly identify that the result was not rerun.

## 7. Source documents and external references

- Repository policy: [`AGENTS.md`](../AGENTS.md), [`docs/PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md`](PHASE1_FEATURE_PRODUCTIONIZATION_BACKLOG.md)
- Current gate tracker: [`PRODUCTION_READINESS.md`](../PRODUCTION_READINESS.md)
- Runtime and source audit leads: [`docs/RAYANOS_REPOSITORY_REVIEW.md`](RAYANOS_REPOSITORY_REVIEW.md), [`docs/AGENT_HANDOFF_CURRENT.md`](AGENT_HANDOFF_CURRENT.md)
- Current-branch checks and historical evidence inventory: [`docs/TEST_RESULTS.md`](TEST_RESULTS.md), `docs/real-pc-campaign-2026-12/`
- External methodological reference: <https://github.com/stormzhang/ai-coding-guide>
- External security-scope reference only: <https://github.com/aw-junaid/Hacking-Tools>

### Follow-up after PR CI failure (2026-12-17)

The failed Celina CI `Run Groups A+B tests` step was reproduced locally on the PR tree. Its B1 source scan failed because the plugin installer cleans up a private, uniquely generated staging directory with `shutil.rmtree` after copy failure. Review of `installer.py` also exposed a substantive issue: source validation and copying were separate path-based traversals, so a file or directory could be swapped for a symlink after validation and followed by `copy2`.

Reworked plugin installation to copy through directory descriptors opened with no-follow flags; reject symlinks, special files and hard-linked files; verify entry identity/metadata during the copy; confirm the copied manifest still matches; and clean only the private generated staging path on failure. Added regressions for a symlink swap and hard-link input. Narrowed B1's static exception to that generated staging cleanup, with structural checks for the staging creation and atomic publish path. The original failure was reproduced before the code fix; afterward the critical A+B script reports **16 PASS, 0 FAIL, 2 documented SKIP** (user-state contacts DB absent; update signing deferred to Phase 5), and `tests/test_plugin_manifest.py` reports **18 passed**. Python compile and `git diff --check` pass. Pytest emits three warnings because optional pytest plugins are not installed in this minimal temporary test target.

These results are local only and do not update PR #27's checked commit. PR #27 remains OPEN/UNSTABLE with the original failed check until this fix is committed, pushed, and GitHub reruns CI. No release or hardware gate is closed.

### Follow-up: P0 gate after first CI fix (2026-12-17)

GitHub CI on `d8340aa020411136717ddf70c0951c37263a0d79` confirms `Run Groups A+B tests` now passes, but `Run P0 regression tests` then failed. Although the downloadable Actions log again returned EOF, `gh run view --json jobs` identified the failing step, and local reproduction isolated P0-02: its older broad text scan still rejected the same narrowly scoped private-stage cleanup. Updated P0-02 with the same strict structural exception as B1, preserving rejection of other `shutil.rmtree`, `rm -rf`, and `find -delete` uses. Local P0 result is **14 PASS, 0 FAIL, 3 SKIP**; the three skips are host-provisioned storage checks. Groups A+B remains **16 PASS, 0 FAIL, 2 SKIP**; plugin manifest tests **18 passed**; Ruff lint/format and `git diff --check` pass. This P0 gate adjustment is not yet included in the remote PR SHA; it must be pushed and CI rerun before its status is known.
