# Release Readiness Review (`rayanos-phase1` / `macubuntu`)

- **Overall Verdict:** **`NOT RELEASE-VERIFIED` — `NO-GO`** for `0.1.0-rc1` and `1.0.0` GA.
- **Repository:** `rajendrakarukola17-cpu/rayanos-phase1`
- **Assessed SHA:** `1654679550bbcd963a2cacb41e8fe151204667bd` (`1654679`, `origin/main`)
- **Review date:** 2026-12-13 (UTC)
- **Live gate table and evidence:** [`docs/STATUS.md`](STATUS.md)

---

## 0. Correction notice — supersedes the previous content of this file

The prior content of `docs/RELEASE_READINESS.md` has been **removed and replaced**. It
reported four green core workflows and a passing G0/G1/G2/G3 for commits that do not exist
in this repository's history, citing `actions/runs/*` URLs under the **different**
repository `rajendrakarukola17-cpu/rayanos`. Those claims were never evidence about
`rayanos-phase1`.

No gate below rests on another repository's CI, on an unmerged SHA, or on a local test run
presented as CI success.

---

## 1. Gate assessment — verified against remote CI on `1654679`

| Gate | Status | Exact evidence | What is missing |
|---|---|---|---|
| **G0 — supply chain, secrets, protected core, `RY-03`** | **FAIL** | Three required workflows red: `Celina CI` [49143095210](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095210) `failure`, `macubuntu Security` [49143095284](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095284) `failure`, `ops-layer` [49143095174](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095174) `failure`. | Green CI on a merged SHA; `RY-03` model pins (`NOT VERIFIED`, §3). |
| **G1 — static analysis, types, flake-free tests** | **FAIL** | `Celina CI / lint` was red at `1654679` (step 7, 3 × F401) and is **green at `0fdf473`**. But `Celina CI / test` and `ops-layer / Pytest` are red on `0fdf473` (§4). | Green `test` and `Pytest` jobs on the same SHA as a green `lint`. |
| **G2 — adversarial security / red-team (offline)** | **NOT VERIFIED** | `Celina CI / test` was **skipped** at `1654679` (`needs: lint`), so the acceptance suite has not run remotely on any recent SHA. Locally it passes. | A remote `Celina CI / test` run on a green lint. |
| **G3 — installer abuse / upgrade / rollback (offline / dry-run)** | **PASS (offline)** | `ops-layer / install / rollback / health layer` **success** at `1654679`; `./ops/bin/verify_layer.sh` passes locally. | Nothing for the offline scope. Live install stays under G4. |
| **G4 — live Ubuntu 26.04 VM / 8 GB hardware** | **NOT VERIFIED** | No live VM or hardware run exists. | All of `G4-1`–`G4-8` on a real host. **CI cannot supply this.** |

---

## 2. Go / No-Go by release track

| Track | Decision | Conditions |
|---|---|---|
| **`0.x` Ops + Installer** (`--profile macos-only`, Celina actuation disabled) | **NO-GO** | Requires G0 and G1 green on a merged SHA, plus `G4-1`, `G4-2`, `G4-7`, `G4-8` with archived logs. |
| **`1.0.0` Celina Core** (live actuation / escalation) | **STRICT NO-GO** | Everything in track 1, plus G2 verified remotely, `RY-03` pinned, and all eight G4 steps with RSS/swap evidence. |
| **Experimental** (autonomy / GUI / Tier-B Apple research / `CELINA_ESCALATION`) | **LAB-ONLY, opt-in, no SLA** | Keep `CELINA_ESCALATION=none`, `CELINA_EMBODIED` unset, `observe_only=True`. |

---

## 3. `RY-03` — model pinning: `NOT VERIFIED` (verification blocker)

`models/pins.proposed.json` holds 32 entries, all `BLOCKED`, with null `sha256`/`revision`.
`macubuntu/tools/check_pins_file.py` refuses it (128 problems). Re-running
`macubuntu/tools/pin_models.py` on 2026-12-13 reproduced
`URLError: <urlopen error TLS/SSL connection has been closed (EOF)>` — **this environment
has no route to `huggingface.co`**.

This is a **blocker to verification**, not a failure of the models and not a pass. No hash
was guessed or fabricated; `--allow-unpinned` was not used, and the tool was not re-run
repeatedly against a blocked network.

---

## 4. Round 2 — pushed, and what the remote CI then showed

Commit `0fdf473` (branch `arena/c9a7ff43-rayanos-phase1`, PR
[#12](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/12)) was pushed and CI
ran on it. **Two of the three red required gates turned green remotely**; the third and a
newly-reached one are red for reasons that are *not* the original failures:

| Gate | `1654679` (main) | `0fdf473` (branch) | Meaning |
|---|---|---|---|
| `Celina CI / lint` | `failure` (step 7, 3 × F401) | **PASS** (steps 7–10 execute) | Fixed and **proven remotely**. |
| `ci.yml` P4-D5 (step 35) | `failure` | **PASS** | Fixed and **proven remotely**. |
| `Celina CI / test` | `skipped` (never ran) | `failure` at `Run Groups A+B tests` | Reached for the first time; exposed `A5 wal_on_all_connections` (12 connections, 11 with WAL). |
| `macubuntu Security` full suite | `skipped` behind P4-D5 | `failure`: `test_stage00_..._gates_verify` → `SecureBoot: unknown` | Reached for the first time; exposed a real reporting bug. |
| `ops-layer / Pytest` | `failure` | `failure` | **Not yet named by CI** — no annotation, and the log host is blocked here. An annotation emitter was added so the next run names it. |

Both newly-exposed defects were **reproduced on a clean worktree of `1654679`** before being
touched, so neither is a regression from this branch, and both were fixed at the root:

- `gear0_storage._snapshot_db` now sets `busy_timeout` on both checkpoint connections and
  `journal_mode=WAL` on the destination (setting WAL on the read-only source would fail —
  that distinction is asserted). Two behavioural tests lock it.
- `core/common.sh` branched on the *output* of `detect_secure_boot_enabled`, which prints
  nothing and signals via exit code, so the hardware report rendered a blank state on every
  host. Now branches on the exit code, matching the other three callers. The regression test
  fails on the old code.

---

## 4b. What was fixed before the first push (commit `05a45a0`)

Root causes and fixes are recorded in `docs/STATUS.md` §5. Summary:

1. **`ci.yml` P4-D5 gate** — the pip pattern matched the flag itself
   (`-`, `--require-hashes`), so a correctly hash-pinned install could never pass. Rewritten
   to test requirement tokens; the dead `uvx` probe was also repaired. It then exposed a
   real defect — `pip install --upgrade pip` in `features/celina/install.sh` — which was
   removed.
2. **`Celina CI / lint` step 7** — three unused imports (F401) removed; one of them
   (`gear0_5_1_mirage` in `tools/router.py`) was also forcing Mirage's telemetry-lock
   environment writes on every router import.
3. **`ops-layer / macubuntu test suite`** — CI sets a **relative** `PYTHONPATH=features/celina`;
   subprocess-spawning tests with `cwd=tmp_path` inherited it, resolved it against
   `tmp_path`, and failed with `ModuleNotFoundError: celina_pkg`. `tests/conftest.py` now
   absolutises it.

Local: **7150 passed, 34 skipped, 0 failed** (1 test deselected as Python-3.12-only; see
`docs/STATUS.md` §5a). **A local pass is not remote CI success — and that was not academic:
the first pushed run disproved "the suite is green", because two jobs had been skipped
behind the lint failure and had never executed at all.**

Two truth-invariant tests had to be corrected to make an honest doc possible: one matched
CI run URLs only for the **other** repository (`.../rayanos/actions/runs/...`), the other
required the literal SHA `f8c724b`, which is not an object in this repository. Both now
encode this repository; intent preserved. Details: `docs/STATUS.md` §5b.

---

## 5. Owner steps to a truthful release

1. Merge the fix branch only after all required workflows are green **on that SHA**; record
   the run IDs in `docs/STATUS.md` §1.
2. `RY-03` on a networked host per `models/RY03_PINNING_RUNBOOK.md`.
3. `G4-1`–`G4-8` on a clean Ubuntu 26.04 LTS VM / 8 GB host per
   `docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md`.
4. Only then revisit the verdict. Until all three are done, this verdict stays `NO-GO`.
