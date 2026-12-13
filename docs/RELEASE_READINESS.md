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
| **G1 — static analysis, types, flake-free tests** | **FAIL** at `1654679`; **remote re-run NOT RUN** | `Celina CI / lint` failed at step 7 (3 × F401); steps 8–10 skipped; `ops-layer / macubuntu test suite` failed at step 10. | A remote run of the fix commit. Local results only (§4). |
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

## 4. What was fixed locally in this session (remote CI: NOT RUN)

Root causes and fixes are recorded in `docs/STATUS.md` §5 and in commit `05a45a0`.
Summary:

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
`docs/STATUS.md` §5). **A local pass is not remote CI success — the remote run is the
missing evidence.**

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
