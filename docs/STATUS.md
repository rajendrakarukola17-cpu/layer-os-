# Project Status (`rayanos-phase1` / `macubuntu`)

**Single source of truth for release gates and the evidence behind them.**
**Overall Release Verdict:** **`NOT RELEASE-VERIFIED` / `NO-GO`** for `0.1.0-rc1` and `1.0.0` GA.
**Repository assessed:** `rajendrakarukola17-cpu/rayanos-phase1`
**Baseline commit assessed:** `1654679550bbcd963a2cacb41e8fe151204667bd` (`1654679`, `origin/main`)
**Assessment date:** 2026-12-13 (UTC)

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

### 1a. Fix branch `arena/c9a7ff43-rayanos-phase1` @ `0fdf473` (PR [#12](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/12))

Every run below is a run of **this** repository on `0fdf473f3ce64cbbca15169b23125182a45e2a9c`.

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

**`ops-layer / Pytest` is not yet diagnosed at test level.** The job emits no annotation of
its own, and the job log blob host (`*.blob.core.windows.net`) is unreachable from the
assessment environment, so the failing test name is **NOT VERIFIED**. Locally, the exact CI
invocation (`PATH` = venv, `PYTHONPATH=features/celina`, minimal `requirements-ci.txt` deps)
reproduces exactly **one** failure, `test_stage00_gates_pass_with_logged_overrides_and_parity`,
for the environment-only reason in §5. On the runner that test is expected to pass (Python
3.12, Ubuntu 24.04). A step-level `::error::` annotation was added to `ops-layer.yml` in this
branch so the next run names its failing test instead of only reporting `exit code 1`.

---

## 2. Gate status — this repository, assessed SHA `1654679` + fix branch

Status vocabulary: **PASS** (evidence observed) · **FAIL** (observed failure) ·
**NOT RUN** (not executed) · **NOT VERIFIED** (no valid evidence either way).
"Local" and "remote" are never conflated: a local pass is not remote CI success.

| Gate | Status | Evidence |
|---|---|---|
| **G0 — supply chain** | **FAIL** | Required CI is still red on the fix branch (§1a). Progress: the two gates that failed on `main` **now pass remotely** — `Celina CI / lint` (F401 + step-8/9/10) and `macubuntu Security` step 35 `P4 D5`. `RY-03` remains **NOT VERIFIED** (§3). Protected hashes 6/6 match locally. Root `LICENSE` present. |
| **G1 — static analysis, types, tests** | **FAIL** on the fix branch; **PASS is not yet established remotely** | Remote: `Celina CI / lint` **PASS**; but `Celina CI / test` and `ops-layer / Pytest` are `failure` (§1a). Two real defects fixed since (§1c); **the next run is required to prove it**, this branch's run does not. |
| **G2 — adversarial security / red-team** | **PASS (local, offline) only** | `bandit -r celina_pkg -ll` → 0 findings; the 48-test acceptance suite passes locally (§5). **Remote: NOT VERIFIED** — `Celina CI / test` has never completed green on any SHA of this repository. |
| **G3 — installer abuse / upgrade / rollback (offline dry-run)** | **PASS (remote + local)** | `ops-layer / install / rollback / health layer` **success** on both `1654679` and `0fdf473` (remote), and `./ops/bin/verify_layer.sh` passes locally. |
| **G4 — live Ubuntu 26.04 VM / 8 GB hardware** | **NOT VERIFIED** | No live VM or hardware run exists, and none can be produced from a CI runner or from this non-Ubuntu sandbox. CI is *not* evidence for G4. |

**Verdict: `NOT RELEASE-VERIFIED` / `NO-GO`.** G0 and G1 do not have passing evidence on
any merged SHA, and G4 has no evidence at all. Two of the three gates that were red at
`1654679` are now observably green **on the branch**, which is progress, not a release.

---

## 3. RY-03 — model pinning: `NOT VERIFIED`

- `models/pins.proposed.json` contains **32 entries, all `status: BLOCKED`** with
  `sha256: null`, `revision: null`.
- `macubuntu/tools/check_pins_file.py` refuses the file (**REFUSED: 128 problem(s)**).
- `python3 macubuntu/tools/pin_models.py --only bekko-embedding-a8m.onnx` was re-run on
  2026-12-13 and reproduced the blocker:
  `[BLOCKED] ... URLError: <urlopen error TLS/SSL connection has been closed (EOF)>`.
- **This is a verification blocker, not a pass and not a failure of the models.** The
  sandbox has no route to `huggingface.co`. No hash was produced, guessed, or fabricated,
  and `--allow-unpinned` was not used.

**To close:** run `python3 macubuntu/tools/pin_models.py` on a host with Hugging Face
access, review per `models/RY03_PINNING_RUNBOOK.md`, land the pins in `MANIFEST`, then
validate with `check_pins_file.py`.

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
| ops-layer job 2 | `PYTHONPATH=features/celina pytest -q -W ignore tests/` | **7150 passed, 34 skipped, 1 deselected, 0 failed** in 245 s |
| ops-layer job 2, **exact** CI env | same, with `PATH` = venv and only `tools/requirements-ci.txt` installed | **7150 passed, 1 failed** — only `test_stage00_gates_pass_with_logged_overrides_and_parity`, because this sandbox has no Python 3.12 (see below) |
| Celina CI test job | `python3 tools/test_critical_a_b.py` | **PASS** — `16 PASS, 0 FAIL, 2 SKIP`, `Groups A+B closed` (was `A5` FAIL) |
| checkpoint behaviour | `pytest tests/test_gear0_checkpoint_phase1.py` | **PASS** — 33 tests, incl. 2 new behavioural locks on WAL/busy_timeout |
| SecureBoot report | `pytest tests/test_ai_os_boundaries.py` | **PASS** — 6 tests; the new one fails on the pre-fix code and passes after |
| config integrity | `validate_configs.py` | **PASS** — 3/3 (needs `jsonschema`; without it the tool fails closed) |
| manifest/codeowners/version/pins | `manifest_integrity.py --verify`, `validate_codeowners.py`, `check_version_consistency.py`, `check_tool_pins_sync.py`, `update_protected_hashes.py --check` | **PASS** — incl. 6/6 protected hashes |
| module map | `classify_modules.py --check` | **PASS** — 300 modules, regenerated (inbound 110 → 109) |
| acceptance suite (G2, offline) | `pytest tests/acceptance/test_agent5_adversarial_verification.py` | **PASS** — 48/48 |

### 5a. The one test this sandbox cannot run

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
- Workflows are inconsistent about action pinning: `ci.yml` (2), `ops-layer.yml` (4),
  `codeql.yml` (4) and `codacy.yml` (2) reference actions by **tag** (`@v4`), while
  `celina-ci.yml` (13), `baseline.yml` (3), `release.yml` (2) and
  `validate-coderabbit.yml` (2) pin by **SHA**. That is a supply-chain gap, **out of scope
  for this change and not fixed here**.
- G4 requires a real Ubuntu 26.04 desktop VM or 8 GB hardware host; nothing in CI or in
  this document substitutes for it.

---

## 7. Recommended next task

1. **Confirm the `ops-layer` failure** on the next pushed SHA. That run now carries
   `::error::` annotations naming each failing test (added to `ops-layer.yml` in this
   branch), so the name comes from CI rather than from inference. If it is the
   Python-3.12-only case, the cause is the test's own host assumption, not the code.
2. If `Celina CI / test` and `ops-layer / Pytest` are green on that SHA, record the run IDs
   here and only then consider **G0/G1** passing. **G4 and RY-03 stay `NOT VERIFIED`**
   regardless — neither can be closed by CI.
3. Only after G0–G3 carry passing evidence on one merged SHA: RY-03 on a networked host,
   then G4 on a real Ubuntu 26.04 / 8 GB host. `v0.1.0-rc1` is not tagged before that.

**Nothing in this document authorises a release.** The verdict is `NO-GO` and the branch
under assessment is unmerged.
