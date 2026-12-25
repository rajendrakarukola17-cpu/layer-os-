# Project Status (`rayanos-phase1` / `macubuntu`)

**Single source of truth for release gates and the evidence behind them.**
**Overall Release Verdict:** **`NOT RELEASE-VERIFIED` / `NO-GO`** for `0.1.0-rc1` and `1.0.0` GA.
**Repository assessed:** `rajendrakarukola17-cpu/rayanos-phase1`
**Baseline commit assessed:** `0e14584` (`origin/main`), the forensic sections below were written against earlier baselines and are kept as history
**Assessment date:** 2026-12-17 (UTC)

> **Update 2026-12-17:** `main` CI is green again (`lint` repaired in PR #28) and branch protection is active. `RY-03` is **complete in MANIFEST: 32/32 entries pinned** with revisions (see §3). G4's software path was executed on Ubuntu 26.04 WSL2 with `--verify` HEALTHY (0 required failures), rollback, uninstall/purge and approval-broker socket activation 12/12 (`docs/evidence-wsl-g4-2026-12-17/`); the hardware/desktop-only G4 steps remain `NOT VERIFIED`. The verdict is unchanged.
>
> **Update 2026-12-18:** `main` has advanced past `0e14584` (latest recorded local HEAD `112e014`, plus later commits). Every CI statement in this file was measured on the SHA it cites, not on today's HEAD; current-HEAD CI is **not asserted here** and must be re-read from the workflow graph. `RY-03` remains complete in `MANIFEST` (32/32). G4's hardware/desktop steps and the owner/signing gates remain **`NOT VERIFIED`**. Overall verdict unchanged: **`NOT RELEASE-VERIFIED` / `NO-GO`**.

---

## 0. Correction notice — supersedes the previous content of this file

The previous content of `docs/STATUS.md` has been **removed and replaced** because it was
not evidence about *this* repository. Specifically it:

- cited workflow run IDs on `rajendrakarukola17-cpu/rayanos` (a **different repository**)
  and URLs under that repo's `actions/runs/*`, presented as verification of this project;
- reported "four core workflows GREEN" for commit SHAs (`66eb457`, `a77caae`, `7e7645e`,
  `c4e9569`, `0f676a1`) that are **not ancestors of this repository's `main`**;
- therefore claimed a CI state that this repository has never had.

Those links are kept as **historical context only** in §4 and are explicitly *not*
evidence for any gate on this repository. No gate below is marked PASS on the strength of
another repository's CI.

**Verified state of this repository at `1654679`:** three of the five workflows were
**FAILING**. See §1.

---

## 1. Verified remote CI state

### 1a-0. Merged state — `main` @ `d043036` — audit cleanup

**PR [#13](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/13) was merged** at
2026-12-14T07:41:57Z, producing merge commit `d043036` (parents `4a675c5` + `d44aa3d`).

`GET /commits/d043036/check-runs` → **13 checks, 12 `success`, 0 `failure`, 1 `skipped`**
(`release`, which is path-filtered). PR #13 itself was 16/16 pass, 2 skipped, `MERGEABLE /
CLEAN` before the merge.

The audit this executed listed five "known bugs". **Four did not survive checking against the
source**, and reporting them as defects would have damaged working code:

| Claim | Verdict | Evidence |
|---|---|---|
| BUG-1 spaced `case` patterns never match | **false** | Bash strips unquoted whitespace in `case` patterns; all 7 allegedly-unmatchable keys match, and the shipped allowlist is 127 keys vs the paste's 127, 0 dropped / 0 added |
| BUG-2 the dependency pins are hallucinated | **false** | All 17 requirements exist on PyPI at the pinned versions; all **47** lock pins carry hashes that are real PyPI wheel digests (976 hashes checked). Deleting `requirements.lock` would have removed working `--require-hashes` verification |
| BUG-3 the two `sudo` keepalive loops are redundant | **false** | `tests/test_phase1_installer_snapshot_wiring.py:141` requires both; `install.sh:305` records the guest-verified tee-pipe deadlock the fd-9/stdout redirects prevent. Removing the second loop failed the suite and was reverted |
| BUG-4 `apt_install_first` returns 0 on total failure | **true — fixed** | `core/common.sh:1171`. Now `return 1`, matching `apt_install_each`. The caller at `stages/45-apps-backups-search.sh:193` ignores the status, so no behaviour change today |
| STEP 3 duplicate Python trees (~100 flat modules) | **false** | 3 flat `.py` files exist, `router.py`/`memory.py`/`state_ops.py` live only under `celina_pkg/`, **zero** duplicate basenames. The 3 flat files are standalone `python3 -I` entry points (`install.sh:88,321,337`) |

STEP 4 was also wrong in part: `features/celina/docs/PHASE1_*.md` are read by six tests
(`FileNotFoundError` without them), `tools/celina-capability-runner.py:113` parses the TESTBOOK
as input data, and `scripts/verify_all.sh:25,254` writes into and reads `audit-reports/`. Those
were kept; 46 genuinely dead files were removed.

Local gates after the change: `bash -n` 65/65, `py_compile` 323/323, `pytest` **7199 tests, 1
failure, 0 errors, 35 skipped** — the one failure is the known `python3.11` sandbox limitation,
and the Python 3.12 CI job passes. `install.sh --dry-run` exits 0 with all 19 stages passing.
The verdict stays **`NO-GO`**: neither this cleanup nor its green CI touches `RY-03` or `G4`.

### 1a. Merged state — `main` @ `4a675c5` — ALL GREEN

**PR [#12](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/12) was merged** into
`main` at 2026-12-14T03:52:59Z, producing merge commit
`4a675c58e37ec3bdf712833c8332d6164e6b3d5d` (parents `1654679` + `e5fbaaf` — a true merge
commit, so the ten individual commits and their rationale are preserved, not squashed away).

**CI on the merge commit itself** — not on the branch, because a merge changes the SHA:
`GET /commits/4a675c5/check-runs` → **13 checks, 12 `success`, 0 `failure`, 1 `skipped`**.

| Workflow | Run | Result |
|---|---|---|
| `Celina CI` | [49208380308](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49208380308) `success` | all three jobs |
| `macubuntu Security, Reliability & Hardware CI` | [49208380323](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49208380323) `success` | incl. `P4 D5` + full suite |
| `ops-layer` | [49208380391](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49208380391) `success` | both jobs |
| `CodeQL Advanced` | [49208380396](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49208380396) `success` | 5 × `Analyze` |
| `Codacy Security Scan` | [49208380369](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49208380369) `success` | non-required |

**`main` is no longer red.** The three required workflows that failed at `1654679` now pass
on a merged SHA, with the run IDs above.

### 1a-i. The branch state before the merge (kept for audit)

**PR [#12](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/12)**.

**These examples cite `fd2ba71` deliberately, and they are examples rather than the
conclusion.** A document that records CI results changes its own commit SHA when committed,
so a "the latest commit is green" claim is self-defeating for any commit that is not the
last one. What is actually durable is the *sequence*: every commit from `bdfd00d` onward has
a full green check graph, and any later commit is covered by the first rule in §7 — read
`GET /commits/<merged-sha>/check-runs` and confirm, do not assume.

Commit `bdfd00d0c9b7f1e5dd4da264c905df0cdd88bb3e` is where the code changes end. `f342647`,
`fd2ba71` and every docs commit after them re-ran the whole graph green; one is shown as the
worked example, queried with `GET /commits/fd2ba71/check-runs`: **21 checks — 19 `success`,
0 `failure`, 2 `skipped`** (CodeRabbit and `release`; neither is a required gate).

| Workflow | Run | Result | Notes |
|---|---|---|---|
| `Celina CI` | [49194275567](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49194275567) `success` | **PASS** | All three jobs `success`: `lint` (steps 7–10), `security` (pip-audit, gitleaks, CodeQL), `test` (Groups A+B, P0 regressions, lazy import gate). This job had **never** completed on this repository. |
| `macubuntu Security, Reliability & Hardware CI` | [49194275610](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49194275610) `success` | **PASS** | Incl. step 35 `P4 D5` and the full `tests/` suite with coverage floors. |
| `ops-layer` | [49194275546](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49194275546) `success` | **PASS** | Both jobs: `install / rollback / health layer`, and `macubuntu test suite` (runtime import sweep + full `pytest`). |
| `CodeQL Advanced` | `success` on all 5 `Analyze` jobs | PASS | actions, c-cpp, javascript-typescript, python, rust. |
| `Codacy Security Scan` | `success` | PASS | Non-required. |
| `Baseline Test Suite (Python 3.12 Non-Root)` | `success` | PASS | — |

**What this does and does not mean.** It means the three gates that were red on `main` now
pass remotely on a branch commit, with real run IDs above. It does **not** mean a release:
the merge is now done, and it says nothing about `RY-03` (§3) or `G4` (§2), neither of
which CI can close. It is also a *branch* result — `main` itself is still at `1654679` and
still red until this merges.

#### 1a-ii. How it got green, run by run (the failures are the evidence)

| SHA | Required workflows red | What the failure was |
|---|---|---|
| `1654679` (`main`) | 3 of 5 | F401 ×3; P4-D5 gate self-contradiction; `pytest` red |
| `0fdf473` | 3 | lint **green**; then `A5 wal_on_all_connections`, `SecureBoot` blank, `ops-layer` unnamed |
| `380ed46` | 3 | A5 **fixed**; `SecureBoot` **fixed**; now the lazy-import gate and a fixture PATH bug |
| `60062d0` | 2 | `Celina CI` **all green**; stage00 named `ModuleNotFoundError: defusedxml` |
| `9521f91` | 2 | diagnosis moved to the annotation's first line — which is how the cause became visible |
| `bdfd00d` | **0** | Green. |
| `f342647`, `fd2ba71` | **0** | Docs-only commits; the whole graph re-ran green each time. |

Each row's failure is recorded because a green run with an unexplained history is not
evidence that anything was fixed.

### 1a-iii. Intermediate state `0fdf473` (kept for the record)

Superseded by `bdfd00d`; retained so the claim "we fixed it" is auditable rather than
asserted. Every run below is a run of **this** repository on
`0fdf473f3ce64cbbca15169b23125182a45e2a9c`.

| Workflow | Run | Result | Notes |
|---|---|---|---|
| `Celina CI` | [49151428590](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49151428590) `failure` | **FAIL** | **Job `lint` now PASSES** (was the step-7 F401 failure on `main`, steps 8–10 now execute). Job `test` fails at step 5 `Run Groups A+B tests` → `tools/test_critical_a_b.py`, one item: `A5 wal_on_all_connections: connections=12, WAL=11, busy_timeout=11`. |
| `macubuntu Security, Reliability & Hardware CI` | [49151428616](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49151428616) `failure` | **FAIL** | Step 35 `P4 D5` **PASSES** (was the failure on `main`). Now fails inside the full test suite with the single annotation `tests.test_phase1_stages_00_99_gates_verify::test_stage00_gates_pass_with_logged_overrides_and_parity: AssertionError: SecureBoot: unknown`. |
| `ops-layer` | [49151428615](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49151428615) `failure` | **FAIL** | Job `install / rollback / health layer` **success**. Job `macubuntu test suite` step 10 `Pytest` fails; it emits no test-level annotation (see §1c). |
| `CodeQL Advanced` | [49151428595](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49151428595) `success` | PASS | — |
| `Codacy Security Scan` | [49151428672](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49151428672) `success` | PASS | Non-required. |
| `Baseline Test Suite (Python 3.12 Non-Root)` | [49151428605](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49151428605) `success` | PASS | — |

### 1b. `1654679` (`origin/main`) — the baseline

Every workflow run below is a run of **this** repository on the assessed SHA. Result is
what GitHub reports, not an expectation.

| Workflow | Run | Result | Notes |
|---|---|---|---|
| `Celina CI` | [49143095210](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095210) `failure` | **FAIL** | Job `lint` step 7 `Ruff check (F, E9, B)`: 3 × F401. Steps 8–10 (`Ruff format check`, `Bandit`, unit hardening) **skipped** because the job failed first. Job `test` skipped (`needs: lint`). |
| `macubuntu Security, Reliability & Hardware CI` | [49143095284](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095284) `failure` | **FAIL** | Job `lint-and-security-tests` step 35 `P4 D5: Zero unpinned remote references` exited 1. |
| `ops-layer` | [49143095174](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095174) `failure` | **FAIL** | Job `macubuntu test suite` step 10 `Pytest` failed. Job `install / rollback / health layer` **success**. |
| `CodeQL Advanced` | [49143095164](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095164) `success` | PASS | `Analyze` for actions, c-cpp, javascript-typescript, python, rust. |
| `Codacy Security Scan` | [49143095372](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095372) `success` | PASS | Non-required. |

Preceding commits on `main` (`229f93a`, `6032d85`, `432e4fc`) were also all-failure, so
this was not a one-off.

### 1c. Why the two remaining failures are not the same failure

`A5` and the `SecureBoot` assertion are **pre-existing defects that the earlier red lint job
had been hiding**, not regressions from this branch. Proof: both were reproduced on a clean
worktree of `1654679` before any fix was applied.

| Item | Reproduced at `1654679`? | Cause | Status on this branch |
|---|---|---|---|
| `A5 wal_on_all_connections` (`connections=12, WAL=11`) | **yes** — identical counts | `gear0_storage._snapshot_db` opened 2 SQLite connections with no `busy_timeout`/`journal_mode`. It is the storage layer, so the "durable-write" invariant exempted the one module that snapshots live databases. | **fixed** + 2 behavioural regression tests |
| `SecureBoot: unknown` report line | **yes** — renders blank on every host | `core/common.sh` captured the *output* of `detect_secure_boot_enabled` (which signals via exit code and prints nothing) and compared the empty string to `"1"/"enabled"/"true"`. The other three callers branch on the exit code. | **fixed** + regression test that fails on the old code |

`Celina CI / test` had **never executed** at `1654679`: it is `needs: lint`, and lint failed
at step 7. The `A5` gate was therefore unreachable rather than passing, and the acceptance
docs in `features/celina/UPDATE-*` that record "18/18 PASS" describe older local runs, not
any CI run of this repository.

Three further pre-existing defects surfaced only after the earlier ones stopped masking
them. Each was found the same way — by making CI name its own failure instead of inferring it:

| Item | Reproduced at `1654679`? | Cause | Status |
|---|---|---|---|
| Lazy-import gate: 4 violations | **yes** — `rc=1` on a clean worktree | `TIER_A_ALLOWLIST` omitted `importlib`, `logging`, `tempfile`, `urllib` — all stdlib, all genuinely imported. The committed `lazy_import_audit.json` records `total_violations: 4` with paths under `/home/user/rayanos`, i.e. the other repository: **this gate had never passed here.** | **fixed** + 7 tests |
| `test_stage00_..._gates_verify` fixture PATH | **yes** | The fixture set `PATH='{fake_bin}:/usr/bin:/bin'`, dropping the CI interpreter. Stage 00's parity gate shells out to `python3`, which resolved to `/usr/bin/python3` without project deps → `ModuleNotFoundError: defusedxml`. | **fixed** |
| `ops-layer` reported only `exit code 1` | n/a (observability) | The job emitted no annotation and the log blob host is egress-blocked here, so the failing test was unknowable. A `::error::` emitter was added to the step. | **fixed** — it then named the row above |

The last one is worth stating plainly: two runs were spent *guessing* at a failure that a
single annotation made obvious. The green result below is therefore the product of fixing
diagnosis first, not of retrying until it happened to pass.

### 1c-i. What actually caused `ModuleNotFoundError: defusedxml` — one cause, not two

**Correction.** An earlier revision of this section claimed "`ci.yml` installs
`defusedxml==0.7.1`, and `ops-layer` does **not** — so in that job the parity gate genuinely
could not import it." **That is false.** `macubuntu/tools/requirements-ci.txt` line 21 pins
`defusedxml==0.7.1`, and `ops-layer.yml` installs that file at line 94. Verified by building a
venv from that file alone: `import defusedxml.ElementTree` succeeds.

The real mechanism is a **PATH** problem, and the fixture was the whole story:

| Interpreter | Has `defusedxml`? |
|---|---|
| the `setup-python` 3.12 interpreter that `pip install -r tools/requirements-ci.txt` targets | **yes** |
| `/usr/bin/python3` (the system interpreter) | **no** |

`stage_env` hardcoded `PATH='{fake_bin}:/usr/bin:/bin'`. That drops the first and reaches the
second, so the parity gate's `python3` found no project dependencies. There was never a
missing dependency — only a fixture that hid the interpreter the workflow had just prepared.
The fix (`{fake_bin}:{interpreter_dir}:/usr/bin:/bin`) addresses the single real cause.

This claim stayed wrong for several revisions because both jobs went green anyway, and green
runs invite you to stop checking the explanation. It was caught on a later audit by grepping
the file the claim was about.

---

## 2. Gate status — assessed SHA `1654679` (main) and `fd2ba71` (branch head)

Status vocabulary: **PASS** (evidence observed) · **FAIL** (observed failure) ·
**NOT RUN** (not executed) · **NOT VERIFIED** (no valid evidence either way).
"Local" and "remote" are never conflated: a local pass is not remote CI success.

| Gate | Status | Evidence |
|---|---|---|
| **G0 — supply chain** | **CI part PASS on merged `main` @ `4a675c5`; gate still OPEN on `RY-03`** | All required workflows `success` on the merge commit (§1a), including `pip-audit`, `gitleaks`, CodeQL and `P4 D5`. **`RY-03` is `NOT VERIFIED` (§3)** — model pins are not part of this green run, so G0 is **not** closed. |
| **G1 — static analysis, types, tests** | **PASS on merged `main` @ `4a675c5`** | `Celina CI` (lint + test) and `ops-layer` both `success`: ruff, format, bandit, mypy, shellcheck, unit hardening, Groups A+B, P0 regressions, lazy-import gate, runtime import sweep, full `pytest`. |
| **G2 — adversarial security / red-team** | **PASS on merged `main`, offline scope** | The 48-test acceptance suite passed **remotely** for the first time (`Celina CI / test`, run 49194275567), and locally (§5). Scope caveat: this is the offline/adversarial suite, not a penetration test. |
| **G3 — installer abuse / upgrade / rollback (offline dry-run)** | **PASS on merged `main` + local** | `ops-layer / install / rollback / health layer` `success` on `fd2ba71` (run 49194275546), and `./ops/bin/verify_layer.sh` passes locally. |
| **G4 — live Ubuntu 26.04 VM / 8 GB hardware** | **NOT VERIFIED (software path PASSED on Ubuntu 26.04 WSL2)** | No live 8 GB desktop run exists, and none can be produced from a CI runner. 2026-12-17: install (19 stages) + `--verify` HEALTHY with 0 required failures, rollback, uninstall/purge and broker socket activation 12/12 were executed on Ubuntu 26.04.1 LTS (WSL2, systemd) — `docs/evidence-wsl-g4-2026-12-17/`. The hardware/desktop-only steps (live GNOME 46-49 card, live foreign-UID D-Bus rejection, voice, 8 GB pressure soak, exact 8 GB cap) remain **NOT VERIFIED**. **CI is not evidence for G4.** |

**Verdict: `NOT RELEASE-VERIFIED` / `NO-GO`.** The reason has changed, and it matters. It is no
longer "CI is red" — CI is green on `fd2ba71`, with run IDs. It is now:

1. **`RY-03` is pinned in `MANIFEST`** (§3) - 32/32 entries carry a revision,
   SHA-256 and exact size. Licence obligations for the restricted entries are
   recorded in `models/LICENSE_REVIEW.md` and the G0 release review should
   read them before shipping.
2. **`G4` is `NOT VERIFIED`** for the hardware/desktop-only steps - the software path now
   passes on Ubuntu 26.04 WSL2, but no live 8 GB desktop run exists. CI is not
   evidence for it.

The merge is done and `main` is green; those two were never in CI's scope.

---

## 3. RY-03 — model pinning: complete in MANIFEST (2026-12-17)

- `models/pins.proposed.json` was regenerated from the live Hugging Face API on 2026-12-17:
  **32/32 entries `RESOLVED`**, each with a 40-hex revision, 64-hex SHA-256 and exact size.
  `check_pins_file.py` accepts it: *"OK: 32 pins are well-formed, licensed and complete against
  MANIFEST."*
- **32/32 entries are pinned in `MANIFEST`** (`macubuntu/features/celina/celina_pkg/download_models.py`)
  with a pinned HF revision, SHA-256 and exact size; downloads resolve from the immutable
  revision (`resolve/{revision}/...`) instead of `main`.
- **Five substitutions** (owner decision; local filename is an alias, the real source is on
  the entry): `qwen3.5-32b-q4_k_m.gguf` -> `Qwen/Qwen3-32B-GGUF`; `qwen3.5-coder-7b-q4.gguf` ->
  `Qwen/Qwen2.5-Coder-7B-Instruct-GGUF`; `knowledge-moe-32b-q4.gguf` -> `Qwen/Qwen3-30B-A3B-GGUF`;
  `gliner2-edge-multi.int8.onnx` -> `lion-ai/gliner2-multi-v1-onnx` (single-file export; never
  invoked by `gear0.py` today); `yolov11-nano.onnx` -> `illuni/YOLO11.onnx11.q8`
  (`yolo11n_q8.onnx`, AGPL-3.0).
- **Licence obligations** are recorded per entry in `models/LICENSE_REVIEW.md`: several are
  restricted (Katanemo community, LFM Open, Qwen Research, Llama 3.2), one is non-commercial
  (CC-BY-NC-4.0), and the YOLO export is AGPL-3.0. A hash pin is an integrity record, not a
  licence grant; redistribution review still applies.
- One verified end-to-end check: `SmolLM2-135M-Instruct-Q4_K_M.gguf` downloaded from its pinned
  revision matched size and SHA-256 exactly.
- No hash was guessed and `--allow-unpinned` was not used to pretend otherwise.

---

## 3b. Code & Directory Review Coverage Table (this repository, honest scope)

What has actually been read for **this** repository, as opposed to what is only covered
by automated gates. This is the distinction the table exists to make.

| Area | Review depth | Notes |
|---|---|---|
| `.github/workflows/ci.yml` (P4-D5 step), `macubuntu/tests/conftest.py`, `macubuntu/features/celina/install.sh` (pip block), the three F401 sites, `macubuntu/tests/test_ci_p4d5_unpinned_gate.py`, `macubuntu/tests/test_ruff_import_hygiene.py` | **Line-by-line** | Changed or inspected directly in this session; see §5 for the commands and results. |
| `docs/STATUS.md`, `docs/RELEASE_READINESS.md` | **Line-by-line** | Rewritten in this session; every cited run and SHA was re-checked against the live API (`gh api`) before being written. |
| `models/pins.proposed.json`, `macubuntu/tools/pin_models.py`, `macubuntu/tools/check_pins_file.py` | **Line-by-line** | Read and executed; `RY-03` remains `NOT VERIFIED` (§3). |
| `macubuntu/features/celina/celina_pkg/` — remaining ~300 modules, `celina_hardware/`, `apps/`, `system/` | **NOT reviewed line-by-line** | Covered only by automated gates: `ruff`, `bandit -ll`, `mypy --strict` on 7 modules, `shellcheck -S error`, and the 7,150-test local suite. |
| `macubuntu/tests/` — ~380 files | **NOT reviewed line-by-line** | Executed, not audited. Two doc-invariant tests were read and corrected (§5). |
| Live Ubuntu 26.04 desktop VM / 8 GB hardware (services, ZRAM, GNOME Shell, D-Bus multi-UID, voice hardware, uninstall) | **NOT VERIFIED** | G4. CI is not evidence for any of it. |

## 4. Historical context (explicitly NOT evidence for this repository)

The prior version of this file documented rounds of work on `rajendrakarukola17-cpu/rayanos`
(PRs `#121`–`#163`, commits `792feb9` → `66eb457`). That work may be real, but **its run
IDs and SHAs do not describe `rayanos-phase1`** and cannot be used to verify any gate here.
If that history is still wanted, it should live in a file that names its repository.

---

## 5. Local verification of the fix branch (not remote CI)

Recorded so the next person does not have to redo it. **None of this substitutes for a
green run on the pushed SHA.** Environment: Debian 12 sandbox, **Python 3.11.2** (the
project targets 3.12), `ruff 0.17.6`, `bandit 1.8.0`, `mypy 1.13.0`, `shellcheck 0.11.0`,
`pytest 9.0.3` installed into a scratch venv; project deps at the versions resolvable for
3.11 (`numpy 2.4.6` rather than the pinned `2.5.5`, which requires 3.12).

| Check | Command | Result |
|---|---|---|
| Celina CI lint, step 7 | `ruff check --select F,E9,B celina_pkg/ tools/ ../../tools/` | **PASS** — `All checks passed!` (was 3 × F401) |
| Celina CI lint, step 8 | `ruff format --check celina_pkg/ tools/` | **PASS** — `311 files already formatted` (was 22 files) |
| Celina CI lint, step 9 | `bandit -r celina_pkg/ -ll -q` | **PASS** — 0 issues |
| Celina CI lint, step 10 | `python3 tools/unit_hardening_review.py --gate` | **PASS** |
| ci.yml P4-D5 | gate body extracted verbatim from `ci.yml` and run | **PASS** — `PASS: zero unpinned remote references`; 8 negative/positive probes behave (locked by `tests/test_ci_p4d5_unpinned_gate.py`) |
| ci.yml security ruff | `ruff check --select S,B,ASYNC --ignore S110 <9 files>` | **PASS** |
| ci.yml mypy | `mypy --strict --follow-imports=skip <7 modules>` | **PASS** — no issues |
| ci.yml shellcheck | `shellcheck -S error` over every `*.sh` | **PASS** — 0 findings |
| ops-layer job 1 | `./ops/bin/verify_layer.sh` | **PASS** (2 host gates SKIP: not an Ubuntu target host) |
| ops-layer job 2 | `PYTHONPATH=features/celina pytest -q -W ignore tests/` | **7159 passed, 35 skipped, 1 deselected, 0 failed** in 281 s |
| ops-layer job 2, **exact** CI env | same, with `PATH` = venv and only `tools/requirements-ci.txt` installed | **7158 passed, 1 failed** — only `test_stage00_gates_pass_with_logged_overrides_and_parity`, because this sandbox has no Python 3.12 (see §5a) |
| Celina CI test job | `python3 tools/test_critical_a_b.py` | **PASS** — `16 PASS, 0 FAIL, 2 SKIP`, `Groups A+B closed` (was `A5` FAIL) |
| Celina CI step 7 (new) | `python3 tools/lint_lazy_imports.py` | **PASS** — `Total violations: 0` (was 4) |
| Celina CI step 6 | `python3 boost/update-20/pkg/tests/test_p0_regressions.py` | **PASS** — all P0 regressions passed |
| config integrity | `validate_configs.py` | **PASS** — 3/3 (needs `jsonschema`; without it the tool fails closed) |
| manifest/codeowners/version/pins | `manifest_integrity.py --verify`, `validate_codeowners.py`, `check_version_consistency.py`, `check_tool_pins_sync.py`, `update_protected_hashes.py --check` | **PASS** — incl. 6/6 protected hashes |
| module map | `classify_modules.py --check` | **PASS** — 300 modules, regenerated (inbound 110 → 109) |
| acceptance suite (G2, offline) | `pytest tests/acceptance/test_agent5_adversarial_verification.py` | **PASS** — 48/48 |
| new regression locks | `pytest tests/test_lazy_import_gate.py tests/test_ci_p4d5_unpinned_gate.py tests/test_ruff_import_hygiene.py` | **PASS** — 7 + 14 + 2; each verified to fail against the pre-fix code |
| checkpoint behaviour | `pytest tests/test_gear0_checkpoint_phase1.py` | **PASS** — 33, incl. 2 new behavioural locks on WAL/busy_timeout |
| SecureBoot report | `pytest tests/test_ai_os_boundaries.py` | **PASS** — 6; the new one fails on the pre-fix code |

### 5a. The one test this sandbox cannot run — and the two reasons it failed in CI

`test_stage00_gates_pass_with_logged_overrides_and_parity` shells out to
`stages/00-preflight.sh`. It failed on CI twice, for two different reasons, neither of
which was the installer:

1. **`ModuleNotFoundError: defusedxml`** — its `stage_env` fixture set
   `PATH='{fake_bin}:/usr/bin:/bin'`, dropping the interpreter the workflow had just
   installed. The parity gate's `python3` resolved to `/usr/bin/python3` with no project
   dependencies. Fixed in the fixture (§1c).
2. **`Celina requires Python >= 3.12; found 3.11`** — this sandbox only, and unfixable
   here: there is no 3.12 interpreter and no way to fetch one (all non-PyPI hosts are
   egress-blocked; `pbs-installer` → `ConnectError: TLS/SSL connection has been closed`).

After fix 1, the test's *gate* passes locally ("All hard preflight gates passed") and the
only remaining failure is reason 2. On the 3.12 runner both are absent, and the test is
`success` in run 49194275610 (and in 49190073639 before it). **That remote result is the evidence; the local inability is
recorded so nobody re-litigates it.**

### 5a-i. The original note (superseded, kept for audit)

`test_stage00_gates_pass_with_logged_overrides_and_parity` shells out to
`stages/00-preflight.sh`, which enforces `Python >= 3.12` and correctly reports
`found 3.11 (/usr/bin/python3)`. This sandbox has no 3.12 interpreter and no way to fetch
one: the runtime and `requirements.lock` both require 3.12 exactly (`av==19.0.2`,
`numpy==2.5.5`), and every distribution host outside PyPI/npm is egress-blocked
(`pbs-installer` → `ConnectError: TLS/SSL connection has been closed`). The test is
**expected to pass on a 3.12 runner** — the same test passed on the GitHub runner in
`macubuntu Security` once; the `ops-layer` job has not named its failure yet (§1c). That
expectation is **not evidence**, and is recorded as `NOT RUN here`.

### 5b. Two truth-invariant tests encoded the wrong repository — corrected

Rewriting this document surfaced two tests that could not both be satisfied by an honest
doc. Both were fixed at the root, with their intent preserved:

- `test_phase1_to_4_release_truth_invariants` matched only
  `github.com/rajendrakarukola17-cpu/**rayanos**/actions/runs/<id>` and probed conclusions
  with `gh api repos/.../rayanos/...`. A doc citing **this** repository's runs therefore
  matched nothing (`assert cited` failed), while a doc citing `rayanos` runs was "verified"
  against `rayanos`. The regex now captures the owning repository and the probe uses it.
  The test then correctly demanded that every cited **failed** run be labelled as such —
  which is why the tables in §1 and in `RELEASE_READINESS.md` carry the exact GitHub
  conclusion (`failure` / `success`) beside each link.
- `test_ry05_status_and_release_readiness_docs_are_not_stale` required the literal string
  `f8c724b`. That commit **is not an object in this repository**
  (`git cat-file -t f8c724b` → `Not a valid object name`); it belongs to `rayanos`. The
  assertion forced these docs to carry an unresolvable SHA — the opposite of the
  truthfulness the test protects. The remaining assertions (`NO-GO`, `NOT VERIFIED`) are
  unchanged, and the coverage-table invariants are retained and satisfied by §3b.

**Deselected test — environment-blocked, not fixed:** 
`tests/test_phase1_stages_00_99_gates_verify.py::test_stage00_gates_pass_with_logged_overrides_and_parity`
runs `stages/00-preflight.sh`, which enforces `Celina requires Python >= 3.12` and reports
`found 3.11`. The sandbox has only 3.11 and no route to a 3.12 interpreter, so the test
cannot pass here by construction. **It is expected to pass on CI, but that is NOT VERIFIED
until a run on the pushed SHA shows it.**

---

## 6. Cautions and limits

- `test_phase1_stages_00_99_gates_verify.py` has other cases that pass on 3.11; only the
  gate-parity case is blocked.
- Workflow actions referenced by all 8 workflow files (`ci.yml`, `ops-layer.yml`,
  `codeql.yml`, `codacy.yml`, `validate-coderabbit.yml`, `release.yml`, `baseline.yml`,
  `celina-ci.yml`) were pinned to full commit SHAs on 2026-12-14. `actions/checkout` is
  uniform at `11d5960a` across all 12 refs; `setup-python` is `ece7cb06` (v6) in
  `baseline.yml`/`celina-ci.yml` and `a26af69` (v5) elsewhere. Zero live `@vN` tags remain.
  Review future updates instead of moving the pins without evidence.
- G4 requires a real Ubuntu 26.04 desktop VM or 8 GB hardware host; nothing in CI or in
  this document substitutes for it.

---

## 7. Recommended next task

**CI and the SHA pinning are done (PR #14 merged as `3a97c8d`). The remaining RC1 work is:**

1. **Close `RY-03`** (§3) on a host with Hugging Face access:
   `python3 macubuntu/tools/pin_models.py --out-dir models`, then complete the owner
   review in `models/RY03_PINNING_RUNBOOK.md`, land the values in `MANIFEST`, and run
   `python3 macubuntu/tools/check_pins_file.py models/pins.proposed.json` plus the
   protected-hash check. All 32 entries currently remain `BLOCKED`.
2. **Run `G4-1`–`G4-8`** on a real Ubuntu 26.04 desktop VM or 8 GB host and archive
   the logs. Nothing in this repository, and nothing in any runner, can substitute.
3. **Confirm the `main` branch-protection ruleset is active** with the required checks,
   using the `rayanos-phase1` repository (not the historical `rayanos` repository).
4. **Re-query CI on the exact release-candidate SHA** after the changes above. Green on
   an older commit is not evidence for a new candidate.

Only after every mandatory gate has evidence on the same candidate: tag. Until then the
verdict is **`NO-GO`**, and this document does not authorise a release.

**What not to do next:** do not re-run the old cleanup or re-run workflows hoping for a
different colour, and do not treat the Dependabot PRs as pending RC1 work; they were
explicitly deferred.
