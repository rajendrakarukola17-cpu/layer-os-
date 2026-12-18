# Release Readiness Review (`rayanos-phase1` / `macubuntu`)

- **Overall Verdict:** **`NOT RELEASE-VERIFIED` — `NO-GO`** for `0.1.0-rc1` and `1.0.0` GA.
- **Repository:** `rajendrakarukola17-cpu/rayanos-phase1`
- **Baseline assessed SHA:** `1654679550bbcd963a2cacb41e8fe151204667bd` (`1654679`) — the SHA the
  gate table below was originally assessed on. `origin/main` has since advanced well past it
  (`4a675c5`, `d043036`, ... `0e14584` as of 2026-12-17). Gate conclusions were not re-verified
  on those newer commits beyond the CI evidence recorded here.
- **Merged:** PR [#12](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/12) → merge commit `4a675c58e37ec3bdf712833c8332d6164e6b3d5d` (`4a675c5`) at 2026-12-14T03:52:59Z. **CI on that merge commit: 12 `success`, 0 `failure`, 1 `skipped`.**
- **Latest merged:** PR [#13](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/13) → merge commit `d043036` at 2026-12-14T07:41:57Z. **CI on that merge commit: 12 `success`, 0 `failure`, 1 `skipped`** (`release`, path-filtered). Audit cleanup: one real defect fixed (`apt_install_first` returned 0 on total failure), 46 dead files removed; the other four reported bugs did not reproduce (see `docs/STATUS.md` §1a-0).
- **Update 2026-12-17:** `main` CI green again after PR #28; branch protection active (7 required checks). `RY-03` complete in MANIFEST (32/32 pinned with revisions - §3) and G4's software path executed on Ubuntu 26.04 WSL2 (`docs/evidence-wsl-g4-2026-12-17/`). Verdict unchanged.
- **Update 2026-12-18:** `main` has advanced past the assessed SHAs (latest recorded local HEAD `112e014`, plus later commits). CI claims here were measured on the SHAs cited and are not re-asserted for today's HEAD. `RY-03` remains complete (32/32); G4 hardware and owner/signing gates remain `NOT VERIFIED`. Verdict unchanged: **`NOT RELEASE-VERIFIED` — `NO-GO`**.
- **Review date:** 2026-12-17 (UTC)
- **Live gate table and evidence:** [`docs/STATUS.md`](STATUS.md)

---

## 0. Correction notice — supersedes the previous content of this file

The prior content of `docs/RELEASE_READINESS.md` has been **removed and replaced**. It
reported four green core workflows and a passing G0/G1/G2/G3 for commits that do not exist
in this repository's history, citing `actions/runs/*` URLs under the **different**
repository `rajendrakarukola17-cpu/rayanos`. Those claims were never evidence about
`rayanos-phase1`.

No gate below rests on another repository's CI, or on a local test run
presented as CI success.

---

## 1. Gate assessment — `1654679` (main, red) vs `fd2ba71` (branch, green)

| Gate | Status | Exact evidence | What is missing |
|---|---|---|---|
| **G0 — supply chain, secrets, protected core, `RY-03`** | **FAIL** — **CI part now PASS on `fd2ba71`** | At `1654679`: three required workflows red: `Celina CI` [49143095210](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095210) `failure`, `macubuntu Security` [49143095284](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095284) `failure`, `ops-layer` [49143095174](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49143095174) `failure`. | **Now green on merged `main`** (§4). `RY-03` is pinned in MANIFEST (32/32, §3) with licence obligations in `models/LICENSE_REVIEW.md`; G0's release review must read them before shipping. |
| **G1 — static analysis, types, flake-free tests** | **PASS on merged `main` `4a675c5`** | At `1654679`: `Celina CI / lint` red (3 × F401), `test` skipped, `ops-layer / Pytest` red. At `4a675c5` (merged): `Celina CI` (lint + test) and `ops-layer` both `success` (§4). | Nothing. Verified on a merged SHA. |
| **G2 — adversarial security / red-team (offline)** | **PASS (remote + local)** | The 48-test acceptance suite ran **remotely and green** for the first time on `bdfd00d`, and again on `fd2ba71` (`Celina CI / test`, run 49194275567); it had been skipped at `1654679` behind the lint failure. | Nothing for the offline scope. This is not a penetration test. |
| **G3 — installer abuse / upgrade / rollback (offline / dry-run)** | **PASS (offline)** | `ops-layer / install / rollback / health layer` **success** at `1654679`; `./ops/bin/verify_layer.sh` passes locally. | Nothing for the offline scope. Live install stays under G4. |
| **G4 — live Ubuntu 26.04 VM / 8 GB hardware** | **NOT VERIFIED** | No live 8 GB desktop run exists. | The hardware/desktop-only steps of `G4-1`–`G4-8` on a real host. **Software path executed on Ubuntu 26.04 WSL2 on 2026-12-17** (install 19 stages + `--verify` HEALTHY, rollback, uninstall/purge, broker socket activation 12/12 - `docs/evidence-wsl-g4-2026-12-17/`), but **CI/WSL is not evidence for the hardware steps**: live GNOME 46-49 card, live foreign-UID rejection, voice E2E, 8 GB pressure soak, exact 8 GB cap. |

---

## 2. Go / No-Go by release track

| Track | Decision | What still blocks it (as of merged `4a675c5`) |
|---|---|---|
| **`0.x` Ops + Installer** (`--profile macos-only`, Celina actuation disabled) | **NO-GO** | ~~G0/G1 on a merged SHA~~ — **done**. Remaining: the hardware/desktop evidence for `G4-1`, `G4-2` (live GNOME login), plus the live-only G4 items; the software path of `G4-1`/`G4-7`/`G4-8` now passes on Ubuntu 26.04 WSL2 (2026-12-17). `RY-03` is pinned; its restricted licences need a release-review read. |
| **`1.0.0` Celina Core** (live actuation / escalation) | **STRICT NO-GO** | Everything in track 1, plus all eight G4 steps with RSS/swap evidence. `RY-03` is pinned (32/32). G2's remote part is met. |
| **Experimental** (autonomy / GUI / Tier-B Apple research / `CELINA_ESCALATION`) | **LAB-ONLY, opt-in, no SLA** | Keep `CELINA_ESCALATION=none`, `CELINA_EMBODIED` unset, `observe_only=True`. |

**The honest headline:** the CI work is finished and merged; the release is not. Of the three
things that blocked it, the merge is now done. `RY-03` and G4 remain, and **neither can be
done from a CI runner or from this sandbox at all** — one needs Hugging Face access, the other
needs physical Ubuntu 26.04 hardware.

---

## 3. `RY-03` — model pinning: complete in MANIFEST (2026-12-17)

`models/pins.proposed.json` was regenerated from the live HF API on a networked host:
32/32 entries `RESOLVED` with 40-hex revision, 64-hex SHA-256 and exact size.
`macubuntu/tools/check_pins_file.py` accepts it (*"OK: 32 pins are well-formed, licensed and
complete against MANIFEST."*), and all 32 are pinned in `MANIFEST` so downloads use the
immutable revision URL. Five entries were substituted where the original upstream does not
exist (Qwen3-32B, Qwen2.5-Coder-7B-Instruct, Qwen3-30B-A3B, lion-ai GLiNER2, illuni YOLO11n);
licence obligations for the restricted entries are in `models/LICENSE_REVIEW.md`.

No hash was guessed or fabricated; `--allow-unpinned` was not used.

---

## 4. Round 4 — merged, and green on the merge commit

PR [#12](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/pull/12). The code changes
end at `bdfd00d0c9b7f1e5dd4da264c905df0cdd88bb3e`; every commit after it is docs-only and
re-ran the full graph green. One is cited here as a worked example, `fd2ba71`
(**21 checks, 19 `success`, 0 `failure`, 2 `skipped`** — neither skipped check is required),
via `GET /commits/fd2ba71/check-runs`. **Do not treat that SHA as the merge target's
evidence**: confirm the actual merged commit with the same query. The three required
workflows are:

| Workflow | Run | Result |
|---|---|---|
| `Celina CI` | [49194275567](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49194275567) `success` | lint + security + test |
| `macubuntu Security, Reliability & Hardware CI` | [49194275610](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49194275610) `success` | incl. P4 D5 and the full suite |
| `ops-layer` | [49194275546](https://github.com/rajendrakarukola17-cpu/rayanos-phase1/actions/runs/49194275546) `success` | both jobs |

`main` subsequently advanced through PR #12 (`4a675c5`), PR #13 (`d043036`) and PR #14
(`3a97c8d`). The branch runs above are historical evidence; always query
`GET /commits/<current-main-sha>/check-runs` before making a current CI claim.

Three further defects had to be fixed to get there, each exposed only once the one before it
stopped masking it — a lazy-import allowlist missing four stdlib modules (its committed audit
file shows `total_violations: 4` with paths from the *other* repository, so it had never
passed here), a test fixture that dropped the CI interpreter from `PATH`, and an `ops-layer`
job that reported only `exit code 1` with no annotation. The last one is why two runs were
spent guessing: a single `::error::` line would have named the cause immediately. Diagnosis
was fixed before the run went green.

---

## 4a. Round 2 — the intermediate state that exposed those defects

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

1. PRs #12, #13 and #14 are merged. Record the current `main` SHA and query its check-runs;
   do not rely on the historical branch or merge claims above for a new candidate.
2. Complete `RY-03` on a Hugging Face-enabled host per
   `models/RY03_PINNING_RUNBOOK.md`, including human hash/licence review.
3. Confirm the `main` branch-protection ruleset is active with the required checks.
4. Run `G4-1`–`G4-8` on a clean Ubuntu 26.04 LTS VM / 8 GB host per
   `docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md` and archive the evidence.
5. Re-run all required checks on the exact release-candidate SHA. Only then revisit the
   verdict. Until those items are complete, the verdict stays `NO-GO`.
