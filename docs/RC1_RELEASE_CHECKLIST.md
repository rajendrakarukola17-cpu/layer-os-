# `0.1.0-rc1` Owner Release Gate — Checklist to Tag

**Current tip:** `origin/main` — resolve it yourself rather than trusting a SHA written here:
`git fetch origin && git rev-parse origin/main`. Record that value once as `CANDIDATE_SHA` and
use the same commit for RY-03, G4, the CI re-query and the tag.

> Earlier revisions of this file named `7e7645e` / PR #157 / `c4e9569` / `0f676a1` and their run
> IDs. **None of those exist in this repository** — `git cat-file -t 7e7645e` fails, and the PR
> numbers here only reach the low teens. They were carried over from a different history, so
> `git checkout 7e7645e` would abort. Removed rather than left as a trap.

**Branch:** whatever branch the release candidate is built on. `NOT RELEASE-VERIFIED` holds
until the owner flips it after Step 3.

> **Do not tag until all 3 mandatory steps + branch protection are verified. The verdict in `docs/STATUS.md`/`docs/RELEASE_READINESS.md`/`README.md` stays `NOT RELEASE-VERIFIED` + `NO-GO` until you flip it after Step 3.**

---

## 1. Confirm `main` branch protection ruleset (W0-04) is Active — 7 required checks

**Why:** So no PR can land without the 4 core + 3 quality checks. Owner-only.

**Run (owner, on GitHub UI or `gh`):**

```bash
gh api repos/rajendrakarukola17-cpu/rayanos-phase1/rulesets --jq '.[] | "\(.name) \(.enforcement) target=\(.target) \(.id)"'
# Expect one ruleset targeting `main` with enforcement `active`, bypass list limited to owner.
gh api repos/rajendrakarukola17-cpu/rayanos-phase1/rulesets/ID --jq '.rules[] | "\(.type) \(.parameters)"'
# Required status checks must include (exact jobs):
```

**7 required checks (must be `required` + `strict`):**

1. `Celina CI / test` (from `celina-ci.yml` — runs `ruff` + `bandit` + `mypy --strict` + `pytest`)
2. `Celina CI / lint` (ruff format --check)
3. `Celina CI / security` (bandit)
4. `macubuntu Security, Reliability & Hardware CI / lint-and-security-tests` (from `macubuntu Security` workflow)
5. `ops-layer / macubuntu test suite`
6. `ops-layer / install / rollback / health layer`
7. `CodeQL Advanced / Analyze (python)` (and `javascript`, `actions`, `c-cpp`, `rust` as configured in `codeql.yml`)

**Also require:** `Require pull request before merging` (1 approval), `Block force pushes`, `Restrict deletions`.

**If inactive:** Create it via UI `Settings → Branches → Add branch protection rule` or `gh api POST /repos/.../rulesets` (see `docs/BRANCH_PROTECTION.md`). Do not merge further PRs until `enforcement: active`.

---

## 2. Run the RY-03 model-pinning runbook on a networked machine — no `--allow-unpinned`

**Why:** `models/pins.proposed.json` has 32 `BLOCKED` entries (offline TLS EOF; `huggingface.co` unreachable from the sandbox); G0 stays `CONDITIONAL` until HF commit hashes are pinned. `_trusted_issuer_available()` must stay `False` until G4.

**Run (on a networked Ubuntu 26.04 machine with Hugging Face access):**

```bash
git fetch origin
git checkout main && git pull --ff-only origin main
git rev-parse HEAD  # record this as CANDIDATE_SHA; use the same SHA for RY-03 and G4
cat models/RY03_PINNING_RUNBOOK.md        # read exact steps + no --allow-unpinned rule
python3 macubuntu/tools/update_protected_hashes.py --root macubuntu --check  # 6/6 OK before
python3 macubuntu/tools/pin_models.py --out-dir models
python3 macubuntu/tools/check_pins_file.py models/pins.proposed.json
# Every entry must be RESOLVED with a 40-hex revision and 64-hex SHA-256.
jq -r '.[] | select(.status != "RESOLVED") | .filename' models/pins.proposed.json  # expect no output
python3 macubuntu/tools/update_protected_hashes.py --root macubuntu --check  # still 6/6
```

**Do not:** Run with `--allow-unpinned`, flip `_trusted_issuer_available()` to `True`, or commit unpinned URLs. The PR must show `Celina CI` + `ops-layer` + `macubuntu Security` + `CodeQL` all `success` on the new SHA before this step is `VERIFIED`.

---

## 3. Run the G4 Ubuntu 26.04 VM + 8 GB hardware checklist (including live GNOME 46–49 card, live D-04 foreign-UID, live systemd socket activation)

**Why:** G4 has never passed on real hardware; `NOT VERIFIED` blocks `0.1.0-rc1`. Must include the 3 new live checks.

**Run (on a clean Ubuntu 26.04 LTS VM + 8 GB Intel/AMD desktop, not Docker):**

```bash
git checkout "$CANDIDATE_SHA"  # must be the same SHA that passed RY-03
cat docs/VM_HARDWARE_VERIFICATION_CHECKLIST.md   # full G4-1..G4-8 steps
bash macubuntu/tools/vm-verification-checklist.sh --dry-run  # expect 0 failures dry-run
sudo bash macubuntu/install.sh --profile minimal --dry-run    # or --profile macos-only per checklist
# Then on real hardware (not dry-run), per-checklist:
# G4-1 install + reboot + G4-2 memory switching RSS/swap logs + G4-3 voice E2E +
# G4-4 cross-UID D-Bus + G4-5 live GNOME 46–49 approval card (44s auto-dismiss on 46, 45s on 50) +
# G4-6 live D-04 foreign-UID rejection (D-Bus GetConnectionCredentials → AccessDenied for other UID) +
# G4-7 live systemd socket activation (celina-approval-broker.socket 0600, LISTEN_FDS, --expected-uid, revoke_all) +
# G4-8 rollback/uninstall + archive logs under macubuntu/gate45-baseline/ (see checklist).
```

**Collect:** `gate45-baseline/` logs, `vm-*.log`, `dmesg` + `oomd` + `broker` + `GNOME` screenshots. Attach them to the release PR — no `N/A — NOT VERIFIED` remains. Until logs exist, `G4` stays `NOT VERIFIED` and `_trusted_issuer_available() == False` (fail-closed).

---

## 4. Optional: align `pytest-cov` to `7.1.0` and configure `CODACY_PROJECT_TOKEN` (or leave Codacy non-required)

**Why not blocking:** `pytest-cov` is `6.0.0` in `macubuntu/tools/requirements-ci.txt` + `macubuntu/requirements-dev.txt` vs `7.1.0` in `macubuntu/tests/audit/requirements-tools.txt`; `check_tool_pins_sync.py` enforces the first two, the third is a separate audit tool (see `docs/STATUS.md#G0`). `Codacy` has failed on earlier runs with empty SARIF (token not configured) — it is **non-required**.

**If you choose to align (one docs+pin commit before tag):**

```bash
# Edit both files to 7.1.0, then:
python3 macubuntu/ops/bin/check_tool_pins_sync.py  # must pass
pip install -r macubuntu/tools/requirements-ci.txt  # verify no break
```

**If you choose to enable Codacy:** Add `CODACY_PROJECT_TOKEN` to `Settings → Secrets → Actions` (from codacy.com project), re-run workflows — `Codacy Security Scan` should flip `failure` → `success`. Do not make it `required` until it has passed once.

**If you leave as-is:** Document "optional, not blocking `0.1.0-rc1`" in the PR body — this matches `STATUS.md` G0 note.

---

## 5. Flip `NOT RELEASE-VERIFIED` → `RELEASE-VERIFIED` and tag `0.1.0-rc1`

**Only after Steps 1–3 are green on the same SHA.**

**In a final docs-only PR from `main`:**

1. Edit the 3 truth docs to flip the verdict:
   - `docs/STATUS.md`: `Overall Release Verdict: **NOT RELEASE-VERIFIED**` → `**RELEASE-VERIFIED**` (add SHA + date of G4 logs)
   - `docs/RELEASE_READINESS.md`: `Overall Verdict: **NOT RELEASE-VERIFIED**` → `**RELEASE-VERIFIED**` + `Go: 0.x ops+installer` → `GO`
   - `README.md`: `**NOT RELEASE-VERIFIED** — NO-GO` → `**RELEASE-VERIFIED** — GO for 0.1.0-rc1`
2. Keep the gates table: G0 `CONDITIONAL` → `PASS` (once RY-03 32 pinned), G4 `NOT VERIFIED` → `VERIFIED` (once logs attached).
3. Merge the PR (requires the 7 checks from Step 1 to be green).

**Tag:**

```bash
git checkout main && git pull origin main  # SHA must be the RY-03+G4 SHA
git tag -a 0.1.0-rc1 -m "0.1.0-rc1: ops+installer+Celina read-only, actuation fail-closed. G0 RY-03 32 pinned, G4 VM+8GB logs. Branch protection 7 checks active. See docs/RC1_RELEASE_CHECKLIST.md."
git push origin 0.1.0-rc1
gh release create 0.1.0-rc1 --title "0.1.0-rc1 (ops+installer+read-only)" --notes "See docs/RELEASE_READINESS.md + docs/STATUS.md at tag. G4 logs: gate45-baseline/. Actuation remains fail-closed."
```

**After tag:** `docs/decisions/WAVE-0-DECISIONS.md` W0-01→W0-04 remain, `docs/decisions/LICENSE_PROVENANCE.md` provenance NOT ESTABLISHED stays, next lane is `1.0.0` (Celina actuation + G4 live re-check).

