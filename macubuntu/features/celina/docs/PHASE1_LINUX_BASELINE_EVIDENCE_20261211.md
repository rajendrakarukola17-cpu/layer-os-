# Phase 1 — Linux baseline evidence and Dec 11 run clarification (2026-12-11)

**Status: evidence record. Phase 1 remains NO-GO (0 of 16 readiness
gates PASS).** This document reconstructs what the reported Dec 11
Linux runs actually were, establishes a comparable baseline, and
records the micro/mirage lifecycle review that followed. It does not
promote any gate.

## 1. What the reported Dec 11 Linux runs actually were

Two different Dec 11 runs were conflated in later summaries. Neither
has a saved stdout log; both survive only as pytest cache files and
as prose claims. The claims do not survive contact with those caches.

### 1a. `/home/tester/rayanos-test/macubuntu/` — "6804 passed, 127 failed, 19 skipped, 8 errors"

- **Location/revision:** a bare `macubuntu/` subtree copy (no `.git`)
  at `/home/tester/rayanos-test/macubuntu/`, copied 2026-12-11 05:42Z,
  plus venv at `/home/tester/rayanos-test/venv`. The copied tree
  already contained the then-uncommitted micro/mirage lifecycle test
  files, so it is not identifiable with a single commit; its content
  corresponds to the `228ec26` tree plus those uncommitted tests
  (the same content later committed as `baf6044`).
- **Counts reconcile exactly:** 6804 + 127 + 19 + 8 = **6958**, which
  equals the `nodeids` count in
  `macubuntu/.pytest_cache/v/cache/nodeids` (mtime 05:49Z).
  `.pytest_cache/v/cache/lastfailed` (mtime 05:48Z) holds **135**
  entries = 127 failed + 8 errors. **The 8 errors are additional to
  the 127 failures** (pytest reports collection/setup errors
  separately from test failures; both land in `lastfailed`).
  Because the run was made with the cache provider enabled (a
  `-p no:cacheprovider` run writes no cache), the exact command line
  is not recorded anywhere recoverable; by elimination it was a
  full `macubuntu/tests` run from that copy without the historical
  `-o addopts='' -p no:cacheprovider` flags, or with them removed
  for the cache. Do not cite a more precise command than that.
- **Dependency environment (incomplete):** that venv contained
  pytest **9.2.0** (repo pins 9.0.3), PyYAML 6.0.4 (pin 6.0.2), and
  was **missing** pytest-asyncio, pytest-cov, pytest-timeout, httpx,
  and filelock. `pytest.ini` sets `asyncio_mode = auto` and
  `--timeout=60`, which the missing plugins cannot honor.
- **Copy contamination:** the copy was made from the Windows
  working tree, where `core.autocrlf=true`. Files checked out with
  CRLF in the Windows tree (e.g. `gear0.py`, `install_coordinator.py`,
  `release_switch.py`, `test_phase1_backup_manifest.py` — verified
  CRLF in both Dec 11 copies) and files exported from Windows carry
  CRLF endings that change their bytes. The head of that run's
  `lastfailed` list is exactly the six protected-hash boundary tests
  (`approval.py`, `config.py`, `connectors/base.py`, `evidence.py`,
  `landlock_policy.py`, `net_policy.py`) plus L7 manifest tests —
  i.e. hash/content-sensitive tests failing on contaminated bytes
  and/or missing `.git` root resolution, not product regressions.
- **The prose attribution is wrong:** "all pre-existing environment
  issues from POSIX-only imports in `config.py`" cannot describe a
  Linux run — `fcntl`/`pwd`/`os.getuid` are absent on Windows, not
  on Linux. That sentence describes why the suite does not collect
  on Windows; it says nothing about these 135 Linux failures/errors.

### 1b. `/home/tester/rayanos-wsl-test/RayanOS/` — summarized elsewhere as "6894 passed, 39 failed, 19 skipped"

- **Location/revision:** full-tree copy at `baf6044` (verified
  `git rev-parse HEAD`), copied 2026-12-11 06:28Z, venv created
  06:28–06:30Z (pytest 9.0.3, pytest-asyncio/cov/timeout,
  jsonschema, PyYAML 6.0.2, requests, defusedxml, numpy — still
  **missing httpx and filelock**).
- **Its cache contradicts the summary:** `nodeids` = 6958 (same
  collection as 1a), but `lastfailed` (mtime 06:35Z) holds **169**
  entries, many of them whole-file collection-error nodes under
  `tests/audit/unit/` — the signature of imports failing at
  collection (missing `httpx`), not 39 test failures. 6894 + 39 + 19
  = 6952 ≠ 6958 and matches neither cache. **No stdout log for this
  run exists in `/home/tester` or `/tmp`** (searched 2026-12-11);
  the 6894/39/19 numbers are unverifiable and must not be cited.
- The same CRLF contamination applies (`gear0.py` etc. CRLF;
  whitespace-insensitive diff vs HEAD is docs-only, proving the
  code-file differences are line-ending-only).

### 1c. W2 state (checked read-only before any new run)

- `/home/tester/work/RayanOS` is at `228ec26` with uncommitted
  changes: CRLF-only for `gear0.py`/`install_coordinator.py`/
  `release_switch.py`/`test_phase1_backup_manifest.py`, plus real
  small changes to `voice.py` (+23) and `model_selector.py` (4) and
  an untracked whisper-gate test — the held W2 candidate. Its
  fixture run **completed**: `/home/tester/whisperfix2.log`
  (2026-12-11 05:35Z) records 108 passed for the whisper-gate +
  voice suites. In-distro `ps` at 06:38Z showed no pytest or worker
  process (system services and the inspecting shell only); no
  tmux/screen sessions exist. That establishes the run finished;
  it does **not** establish that no owner session will resume work
  in that copy, so it was treated as untouched: no runs, edits, or
  copies were taken from it (read-only `git status`/`diff` only).
- `/root/rt/RayanOS` is root-owned; user `tester` has no sudo and
  cannot read its git state. Untouched.
- Authorization understood: WSL + internet for isolated
  development/testing in new disposable copies; VM/hardware
  experiments, model downloads, HF tokens, protected-file/pin
  changes, production enrollment/wiring, signing, deployment, and
  pushing remain held. Nothing in either Dec 11 run's environment
  authorized reusing those copies as a baseline.

## 2. Comparable baseline established 2026-12-11

Separate disposable **git clones** (not archives, not Windows-tree
copies), identical dependency environment, identical command:

- Copies (under `/home/tester/phase1-env-20261211/`, created fresh):
  - `baseline-git` — clean checkout of `228ec26` (parent of `baf6044`)
  - `candidate-git` — clean checkout of `baf6044`
  - `candidate-fixed-git` — `baf6044` plus the lifecycle fix patch
    (7 files incl. regenerated module manifest), committed **only
    inside the disposable clone** (`aacbcba…`) so git state is clean
    and comparable; the Windows tree carries the same changes
    uncommitted pending the commit gate below.
  - Clones were made `--no-checkout` with `core.autocrlf=false`
    set in the clone before checkout, giving LF files throughout
    (verified: protected files `cr=0`). An earlier archive-based
    attempt produced 67 failures, all in the selfimprove L7 cluster,
    traced to the absence of `.git` (sensitive-path root resolution
    and real-worktree tests require a repository) — that attempt
    was discarded, which is itself evidence that copy method is a
    variable that must be controlled.
- Environment (one venv shared by all three runs, so dependencies
  are identical by construction): Ubuntu 26.04.1, CPython 3.14.4,
  venv at `/home/tester/phase1-env-20261211/venv`, installed from
  PyPI at pinned versions from `macubuntu/requirements-dev.txt` +
  `macubuntu/tools/requirements-ci.txt` (pytest 9.0.3,
  pytest-asyncio 1.3.0, pytest-cov 6.0.0, pytest-timeout 2.3.1,
  jsonschema 4.26.0, PyYAML 6.0.2, requests 2.34.2, defusedxml
  0.7.1, numpy 2.5.5, httpx 0.28.1, filelock 4.3.2). Full freeze:
  `logs/pip-freeze.txt` in the same directory. This matches the
  historical green run's environment (`/root/venv` at `107ef19`,
  read-only `pip list` verified 2026-12-11) plus the two plugins
  the pinned files require. Isolation: per-copy directories,
  `tests/conftest.py` redirects HOME/XDG to a fresh
  `/tmp/macubuntu-test-home-*` per session, latch-file env unset,
  cache provider disabled.
- Command (identical for every run, historical form):
  `cd <copy> && PYTHONPATH=<copy>/macubuntu/features/celina <venv>/bin/python -m pytest macubuntu/tests -o addopts='' -p no:cacheprovider -q`
  with `<venv>/bin` first on PATH, `DISPLAY=:0`, and the user dbus
  address when present. Logs: `logs/full-<label>.log` beside the
  copies, each headed with revision, command, versions, timestamps.

### Results

| Tree | Focused lifecycle subset | Full suite |
|---|---|---|
| `228ec26` baseline | 84 passed | **6931 passed, 17 skipped, 0 failed, 0 errors** (293s) |
| `baf6044` candidate | 93 passed, **1 failed** | **6939 passed, 2 failed, 17 skipped** (303s) |
| fixed candidate | 125 passed (incl. module boundaries) | **6953 passed, 17 skipped, 0 failed, 0 errors** (295s) |

`baf6044` has two proven regressions against the baseline under
this identical environment (full-suite totals reconcile:
6948 baseline collected + 10 tests added by `baf6044` = 6958):

1. `test_gear051_mirage_and_headroom.py::test_mirage_fail_closed_when_cactus_unavailable`:
   `baf6044` reordered the mirage weights check before the
   cactus-availability check, so the reported reason became
   "weights not cached" instead of "cactus-compute not installed".
2. `test_module_boundaries.py::test_manifest_is_up_to_date`:
   `celina_pkg` inbound count drifted 108 → 110 from the two new
   `from . import gear05` edges in micro/mirage; the generated
   module manifest (`macubuntu/docs/architecture/modules.manifest.json`
   + `CELINA_MODULES.md`) was never regenerated in `baf6044`.

Neither is an environment issue: baseline passes both tests in the
same venv, copies, and command. The fix patch regenerates the
manifest (verified byte-current by the generator's own `--check`
on Linux) in addition to the lifecycle corrections in §3.

Full-suite totals reconcile exactly: baseline 6948 collected
(6931 + 17 skipped); `baf6044` 6958 (+10 tests it added); fixed
candidate 6970 (+12 net new tests: micro 5→10, mirage 5→12).
Failure sets from the saved logs: baseline ∅, `baf6044`
{the 2 above}, fixed ∅. The fix was therefore committed on the
Windows tree as a new commit on top of `baf6044` (not amended):
`ca60b74` (7 files; content byte-identical to the patch tested in
the disposable clone, verified by patch hash). This evidence
document itself was then added to a fresh disposable clone at
`ca60b74` and the full suite re-run before committing it, because
several Phase 1 tests are structural guards over the docs.

## 3. Micro/mirage review against their in-process architectures

`baf6044` claimed to route both workers "through the owned cleanup
contract". Review against the actual callers and the `gear05`
contract (`_confirm_cleanup` requires `unload()` to return exactly
`True`; `_llama_generate` latches only on unconfirmed cleanup;
dispatch does the same) and the smolLM precedent (`bf045de`: latch
only on `TimeoutExpired`; ordinary unavailability/non-zero exit do
not latch) found:

**Micro (`gear0_5_micro.py`)**
- Latch check ran *after* the `_initialized` shortcut, and only when
  `model_path` was explicit. The production singleton
  (`get_gear05_router()`, `model_path=None`) skipped the latch
  entirely; the tests masked this by always setting a fake path.
- `classify()` never checked the latch, and
  `router._tier0_5_micro_classify` did not consult
  `cleanup_uncertain_models()` (unlike the smolLM tier), so a
  latched micro model could still classify — and execute Gear 0 OS
  actions via `_execute_gear05_intent`.
- Any `initialize()` failure latched the model (conflating "file/
  binding absent" with "cleanup unconfirmed") and set
  `_initialized=True` permanently, so even operator latch recovery
  could not re-enable the router without an `unload()`.
- `unload()` unconditionally returned `True`; no caller passes a
  micro router to `_confirm_cleanup`, so the `True` confirmed
  nothing. No lock protected classify-vs-unload.

**Mirage (`gear0_5_1_mirage.py`)**
- Same shortcut bypass: latch check after the "ready" shortcut.
- Reordered verify-before-cactus (the 1a/2 regression above) and
  latched on missing-weights / missing-cactus / constructor
  failure — ordinary unavailability. Because
  `_tier0_5_smollm_generate` blocks whenever *any* model is latched,
  merely lacking optional mirage weights would poison the smolLM
  tier.
- `unload()` unconditionally returned `True` (no close/release
  attempt, no verification); forced re-initialize overwrote the
  held model without releasing it.

**Fix (uncommitted in the Windows tree; committed only in the
disposable clone for testing):** latch check first, on the
*effective* model path (micro defaults mirror `_init_*`); ordinary
unavailability returns its specific reason without latching
(smolLM semantics); `_initialized` only on success so retries and
operator recovery work; classify/perceive refuse while latched even
if loaded; `unload()` drops the handle, invokes an explicit
`close()`/`release()` when the binding provides one, returns `True`
only if nothing remains loaded, and latches on failure (honestly
documented as handle confirmation, not proof of native memory
release); lifecycle lock held across inference; mirage forced
re-initialize releases the old handle first; router micro tier
gains the same any-latch gate as the smolLM tier. Signed-digest
verification still raises `ModelIntegrityError` before any loader
(existing contract, tested). Tests expanded: micro 5→10, mirage
5→12, covering default-path latch, blocked-while-loaded, retry
after ordinary failure, close-failure latching, force-reinit
release, inference-failure retry, unload/inference serialization,
and the router gate. The generated module manifest is regenerated
(inbound 110) so `test_module_boundaries` is current again.

## 4. Remaining Phase 1 backlog (status at 2026-12-11)

Unchanged by the above except where noted. All items below remain
blocked on the approvals/environments in
`PHASE1_COMPLETION_AUDIT.md` §A–D; fixture evidence is not gate
evidence.

- **Runtime ownership/safety:** one-lifecycle-owner consolidation
  still incomplete (gear05/dispatch/smolLM reviewed-contract;
  micro/mirage now aligned at fixture level by this fix; contract
  doc `CELINA_RUNTIME_CONTRACT.md` remains *proposed, not enforced*).
  Tokenizer correctness still NOT VERIFIED (deterministic fallbacks;
  no artifacts/vectors). Canonical manifest (BD-6) still blocked on
  BD-5 full-suite green **and** G07 trusted pins — a green fixture
  suite alone does not satisfy it.
- **Installer/recovery & data protection:** designs/prototypes
  exist (install coordinator, journaled publish, backup validation
  with signed manifests, sandbox restore rehearsal); in-place
  restore/migration remains disabled by design; D-06 receipt-based
  redesign held; VM evidence plan V1–V15 unexecuted (VM not
  authorized).
- **Admission preparation:** writer-gate/flock prototypes and
  admission models are fixture-tested; production enrollment and
  wiring are design-only (Q3/Q4 held) and touch protected
  `config.py` when unheld.
- **Trusted action paths:** approval broker seams fail closed by
  default; no trusted issuer wired; independent review (G06)
  outstanding.
- **Feature productionization:** guarded matrix
  (`PRODUCTION_FEATURE_MATRIX.md`) maintained; no feature promoted
  on real-environment evidence.
- **Supply chain (G07):** re-verified locally 2026-12-11 —
  `models/pins.proposed.json`: 32/32 `BLOCKED`, `sha256: null`,
  license `NOT VERIFIED`. No pins invented or changed, no token
  requested/stored, 20 HTTP 401s remain unresolved access failures
  (cause undetermined). llama-server build still unselected.
- **Performance:** planning only (`PHASE1_PERFORMANCE_CONTINUATION.md`
  *planned / not implemented*); no Lab/Guardian/Launch Optimizer
  code, no measurements — unchanged, analysis-only per instructions.
- **Rayan Connect:** audit/design only
  (`PHASE1_RAYAN_CONNECT_AUDIT.md`, `RAYAN_CONNECT_ARCHITECTURE.md`
  *proposed / not implemented*); no coordinator, pairing, transport,
  or device evidence — unchanged.
- **Release evidence:** candidate SHA unassigned; exact-candidate
  CI, signing/SBOM, named owners, and pilot (G10/G14/G16) not
  started. **0 of 16 gates PASS; NO-GO.**

## 5. Follow-up addendum (2026-12-11): verification, corrections, BD-5 audit, plan completion

This addendum supersedes §1a/§1b where they conflict. It was
written after re-verification against the saved artifacts; the
pre-existing handoff documents named in §5.4 were **not edited**
(user work preserved) — corrections live here instead.

### 5.1 Artifact index (commit/tree identity + saved logs)

| Content | Windows commit | Tree (`HEAD^{tree}`) | Tested in disposable clone |
|---|---|---|---|
| Baseline | `228ec2682b2afb93c7b02d6cbe3108d1e3220d04` | `9a19f0bff01b794145d9491d38b3b25e6bf894e2` | `baseline-git` @ same commit/tree, clean |
| `baf6044` | `baf6044545fe0e52130beaaf9ffe3dadaef4cb31` | `5b58cc292cd53d1e8db88a728d9a1a320bc8a9c4` | `candidate-git` @ same commit/tree, clean |
| Lifecycle fix | `ca60b74ff81c8a0f5a19e95f17121f3036821271` | `9819f647706c9f8a2d0b79255464ece772e27132` | `candidate-fixed-git` @ `aacbcba…`, **tree identical** to `ca60b74` |
| Evidence doc v1 | `75ae73d5aeeb26b21f2857b481816531462ebf9a` | `897d3c5575a8b512e4c473b56f8d107d9e184dde` | `doc-git` @ `0d7b301…`; doc **blob identical** (`2fb108a5373a89fb6acd5c5101d52a6d3627b93d`), tree differs only by the doc's exec bit (100755 copy vs 100644 committed) — no content/test difference |
| Dispatch hardening + this addendum | two commits on `75ae73d` (dispatch fix, then this doc) | disposable clone tree at full-run time `b6925073f162e3e7d82eb182d33bce303eb65081` (`2016325…`); final doc hash-line update committed in-clone as `9a7e59c…` (tree `87a29581…`) and re-run — see log below. Windows replication verified by blob/tree comparison after committing (recorded in the session report, not self-referentially here) | `combined2-git` @ `2016325…`, then `9a7e59c…` |

Saved logs (WSL `/home/tester/phase1-env-20261211/logs/`, SHA-256
binds identity; logs themselves are not committed — 78–266 KB
each, retained in the WSL test environment):

- `full-baseline-git-228ec26.log` — `00dfe7f7c2d5aa026f2327671af2e1591e30e99d36ba1f548efa070fb4c94ad6` (6931/17/0)
- `full-candidate-git-baf6044.log` — `7186db3556c43231788f60b5f69437df74c990247e2e88ce81f89579217db59c` (6939 + 2 failed/17)
- `full-candidate-fixed-git.log` — `9fd8cc786d5f291ee9b41e4ca1e6e42d877b0e2c3a7eadfacd24400a33eea17a` (6953/17/0)
- `full-doc-git-ca60b-plus-evidence.log` — `bcdd5adc6d02d9e9862deb1bee6bb58399e5b19542ced3bdf658b38f1aaf6715` (6953/17/0)
- `full-combined2.log` — `a2113ce2ede476a6f054df78c611653009e0879625c99ffe6686134a123c2f3d` (6955 passed/17 skipped/0 failed; dispatch hardening + this addendum; an earlier combined run at 6954+1 failed exposed one more identity-less fake in `test_llama_lifecycle_truthfulness.py`, fixed before this run)
- `pip-freeze.txt` — `5ec73e74e15d39f535b715065f55f377ce32fcd177efa0312100d54d45334f51` (28 pinned/transitive packages; Python 3.14.4, Ubuntu 26.04.1)

### 5.2 Correction: Dec 11 headline counts are unverified

§1a's arithmetic (6804+127+19+8 = 6958 = `nodeids`; `lastfailed`
135 = 127+8) shows the reported breakdown is *consistent with*
the cache counts. Consistency is not proof: cache files alone do
not prove the original pass/fail/error split, the exact command,
or that no partial rerun overwrote the cache. The correct citable
statement is: **the Dec 11 runs' headline counts (6804/127/19/8
and 6894/39/19) are unverified prose claims attached to
incomplete, CRLF-contaminated, `.git`-less/incomplete-dependency
copies; no saved stdout log exists for either.** The §2 baseline
(independent, logged, hashed) is the only citable Linux evidence
from 2026-12-11. Generally (pytest semantics) errors are reported
separately from failures — but for these specific runs the split
cannot be proven from artifacts.

### 5.3 Isolation actually enforced for the §2 runs

| Dimension | Enforced | Not enforced / caveat |
|---|---|---|
| User/OS | Ran as unprivileged `tester` in WSL Ubuntu 26.04 (not root, not a VM); disposable clone dirs only; pre-existing copies (`work`, `rayanos-test`, `rayanos-wsl-test`, `/root/rt`) untouched except read-only git inspection as noted in §1c | WSL ≠ VM evidence (different kernel, no power-loss semantics) |
| HOME/XDG | `tests/conftest.py` creates one fresh `/tmp/macubuntu-test-home-*` per pytest **session** and sets `HOME`/`XDG_CONFIG_HOME`/`XDG_DATA_HOME` before any `celina_pkg` import; real tester HOME not used by in-process config resolution | One temp HOME is *shared across all tests in a run* (per-test isolation is via fixtures/`tmp_path`, not per-test HOME); subprocess-spawning tests inherit the session env |
| Latch/storage env | Runner unset `CELINA_GEAR05_LATCH_FILE`, `CELINA_STORAGE_DIR`, `CELINA_MODELS_DIR`; lifecycle tests redirect the latch file to `tmp_path` explicitly | Default latch file lives under the session temp HOME (shared within the run) |
| pytest plugins | Installed: asyncio, cov, timeout. **Active:** asyncio (`asyncio_mode=auto` ini) and timeout — `-o addopts=''` removes the CLI `--timeout=60` flag but the ini `timeout=60`/`timeout_method=thread` still applies via pytest-timeout's ini handling, so a 60s per-test timeout *was* enforced. **Inactive:** cov (no `--cov`) | Plugin *loading* effects (unknown-mark warnings etc.) present; metrics in logs |
| Cache/bytecode | `-p no:cacheprovider` (no `.pytest_cache` writes in clones) | `__pycache__` writes inside disposable clones (immaterial there; would matter in a real tree) |
| Networking | — | **No network isolation was enforced or demonstrated** (no netns/firewall/route removal; WSL had internet, used only for the separate pip-install step). The suite is designed to run offline against fakes, but that is a property of the tests, not an enforced sandbox |
| Env scrubbing | `PATH` pinned to the venv first; `DISPLAY`/user-bus set when present | Session env otherwise inherited; no `env -i` |
| Wall-clock timeout | Per-test 60s (above); harness wait 900s (never hit; suites ~300s) | No `timeout(1)` wrapper in the runner script |

Do not claim stronger isolation than this table for any §2 run.

### 5.4 Corrections to pre-existing handoff/progress statements (separate correction; originals untouched)

The following pre-existing, uncommitted user documents were
**not edited**; this section is the correction of record. Apply
or discard only by explicit owner decision:

- `PHASE1_AGENT_HANDOFF.md` (uncommitted working copy) —
  "full suite: 6804 passed, 127 failed, 19 skipped, 8 errors —
  all pre-existing environment issues from POSIX-only imports in
  `config.py` … No WSL started for W2": **incorrect/outdated.**
  POSIX-only imports cannot fail a Linux run; the counts are
  unverified (§5.2); W2's run had completed before that text's
  Dec 11 update (§5.5). Superseded by §1–§2 of this document.
- `OPENCODE_NEXT_AGENT_HANDOFF.md` (uncommitted working copy) —
  Task 4b "micro + mirage code + tests complete but NOT
  committed": **superseded** by `baf6044` (since committed,
  unamended) and `ca60b74`. Its broader-suite Windows numbers
  (116 passed/1 failed/13 errors) describe a Windows environment
  with no comparable baseline and are not Linux evidence.
- `baf6044` commit message — repeats Run A's counts as
  "pre-existing… unrelated to this change": **unsupported** (no
  baseline existed then). History is not rewritten (holds: no
  amend/rebase); this document + `ca60b74` are the correction.
- `../Work_Notes/PHASE_1_PROGRESS.md` (outside the repo): not
  edited (preserve user work). Its newest entries should be read
  subject to this document where they repeat the counts above.
- `PHASE1_COMPLETION_AUDIT.md` (untracked, pre-existing): its
  provenance for the historical 6911-at-`107ef19` run is
  consistent with the Dec 10 log (`/home/tester/fullsuite.log`,
  6911 passed/17 skipped at that tree in `/home/tester/work`)
  and is **not** corrected here.

### 5.5 W2 completion — observation wording

During the 2026-12-11 inspection (not a live assertion about any
current state): `/home/tester/whisperfix2.log` (mtime 05:35Z)
recorded `PYTEST_RC=0`, 108 passed for the whisper-gate + voice
suites in the disposable copy at `/home/tester/work/RayanOS`;
an in-distro `ps` at 06:38Z showed no pytest/worker process.
This does **not** assert W2's current state, that no session
will resume work in that copy, or the held candidate's integrity
(no hash comparison of the candidate files was performed). The
copy and the staged candidate remain exactly as found; applying
W2 remains an owner decision (§5.12, group 3).

### 5.6 BD-5 acceptance audit (dispatch ownership + cleanup guarantees)

BD-5 is **not declared fully complete** on fixture evidence.
Fixture-proven by the green suites: latched-model refusal before
load (gear05, smolLM, micro, mirage, dispatch specialist),
confirmed-cleanup-or-latch on every owned path exercised,
same-turn `can_retry_main_brain=False` propagation, RAM inputs
validated fail-closed in dispatch (sleep ack ≠ reclaimed RAM).
This session additionally hardened dispatch (see below).

Real-resource residuals — what fixtures do **not** prove:

1. **Endpoint-to-child binding.** `llama-server` starts via
   check-port-then-spawn (non-atomic); endpoint replies plus a
   live `_proc` do not cryptographically prove the replies came
   from the owned child. Mitigations in code: gear05 requires
   `running()` + strict served-model identity after `start_ready`;
   `LlamaServer.load()` polls lenient identity + `ready_for` +
   child-alive. **Gap found and fixed this session:** dispatch
   previously went `start_ready → chat` with no `running()`/strict
   re-check (only `load()`'s lenient polling). Dispatch now
   mirrors gear05 (running required; strict preferred, lenient
   fallback, neither → refuse; wrong/ambiguous → no chat, own
   child still cleaned up, no latch on confirmed cleanup).
   Residual: strict identity is still the endpoint's
   *assertion* (basename/path), not artifact-digest proof, and
   the check-then-chat window remains (documented in
   `PHASE1_GEAR05_LIFECYCLE_FINDINGS.md`).
2. **Cleanup ≠ resource release.** For subprocess workers
   (gear05/dispatch/smolLM-timeout), `wait()` after terminate/kill
   proves child *exit*; nothing measures host RSS/GPU/device
   memory returning to baseline, fragmentation, or driver
   retention. For in-process workers (micro/mirage), `unload()`
   proves the Python handle was dropped (and an explicit
   close/release succeeded if provided) — native bindings may
   retain memory invisibly. No memory-release claim is made
   anywhere; V5/V14 measurement steps remain the only path to one.
3. **Injected-runner bypass (dispatch).** With `runner=` injected
   (tests/fakes), `server is None` and no `_confirm_cleanup`/latch
   applies — the runner's lifecycle is unguarded by contract.
   Production default is `runner=None`; the contract should state
   explicitly that any future non-test runner must provide
   equivalent confirm-or-latch semantics. Recorded, not changed
   (changing the injection seam risks test-double churn beyond
   this audit's scope; flagged for BD-5 completion review).
4. **Concurrency.** gear05 uses a fixed default port (8081):
   concurrent requests collide at `load()`'s port check and fail
   as unavailable (safe, not queued). Dispatch allocates
   `free_port()` then re-checks inside `load()`. Micro/mirage are
   lock-serialized across inference+unload (this session's fix);
   `LlamaServer.chat` is serialized by its own lock decorator.
   Cross-process decompositions (two daemons) rely on the
   persistent latch file + port checks, not on a shared owner —
   the single-owner consolidation remains a design target.
5. **Crash/power-loss.** Latch persistence across restart is
   fixture-proven (file record + CLI); across reboot/power-loss
   it is V9-only. PID-1/systemd, OOM, and SIGKILL-mid-chat real
   behavior are unexercised (no real server exists in-tree).

BD-5 completion therefore still requires: V5/V9 real pinned-server
evidence (blocked on G07 pins + authorized VM/hardware), the
runner-seam contract decision, and memory-release measurements.
**BD-6 remains blocked** on all of the above plus trusted pins.

### 5.7 Trusted-action / direct-entry trace (2026-12-11 recount)

Independent recount of the Windows tree (`celina_pkg/**/*.py`)
reproduces the P2-05 inventory totals exactly: **144**
`subprocess.(run|Popen|call|check_output|check_call)` sites,
**76** `run_command(` sites, 12 `execute_tool(` sites, 7
`eval/exec(` matches, across 73 files (pattern set differs
slightly from P2-05's file count). Per-function gating was
**not** fully traced this session (remains UNKNOWN beyond the
samples below) — no completeness claim is made.

Sampled direct-entry surfaces and their gates:

- **D-Bus** (`dbus_service._on_method_call`): 16 methods; every
  call resolves caller UID and passes `caller_uid` to the
  backend; state-changing methods (`SetFocusMode`, `Offload`,
  `UndoLast`, `SubmitGoal`, `CancelTask`) rely on backend UID
  verification (same-user boundary), `SetEdgeGlow`/`SetLiteMode`
  verify UID in the handler itself. No approval-broker check in
  the handler — approval happens (or fails closed) inside the
  router/tool seams for `AskPrompt` paths. Cross-UID evidence
  remains V12.
- **Automation** (largest subprocess surface, 29 sites):
  input actions check `_broker_owned_input_executor_available()`
  at 8 sites — fail-closed when no broker executor (production
  default), per the seam definition at `automation.py:825`.
- **Tools/dispatch:** `execute_tool` callers concentrated in
  `everyday_agents`, `tools/router`, `router`; tool execution
  remains subject to approval seams (fail-closed defaults in
  `approval.py`: `_trusted_issuer_available()` gates issuance).
- **Model subprocesses:** gear05/dispatch (owned `llama-server`),
  `gear0_5_smolLM` (CLI), voice workers — lifecycle-gated as in
  §5.6, not approval-gated (they generate/classify; Gear 0
  handlers execute actions).
- **Installer/stages (bash, root):** outside the Python approval
  model entirely; dry-run/refusal guards fixture-tested, live
  behavior V1–V4.

### 5.8 Installer / data-safety / recovery / admission / productionization

No new code authorized or made in these areas this session
(production enrollment touches protected `config.py`; live
install/restore is VM work). Status re-verified against source
and the green full suite (all guard tests pass in §2 env):
writer-gate/flock prototypes, admission models, install
coordinator journal, backup-validation signed manifests +
sandbox-restore rehearsal, storage inventory guards, feature
matrix + toggle-default guards — all fixture-level. In-place
restore/migration stays disabled by design; D-06 held;
`snapshots` remain evidence-only until a snapshot is verified
per-snapshot. Productionization: matrix maintained, **zero
features promoted** on real-environment evidence.

### 5.9 Provenance research update (2026-12-11, metadata only)

Re-ran the `PHASE1_PINNING_RESEARCH.md` method (HF API
`/api/models/<repo>?blobs=true`, unauthenticated, **no artifact
bytes fetched**, no token): all 8 resolved rows still **MATCH**
exactly (SHA-256, size, repo SHA, license tag) — SmolLM2-135M
`09816acd…` apache-2.0; LFM2.5-1.2B-Thinking `b7194580…` other;
LFM2.5-VL-3B `6f730e9a…` other; Qwen2.5-Coder-3B `f74adce6…`
other; Granite-4.2-3B `c40945d7…` apache-2.0; Granite-4.2-8B
`40810e10…` apache-2.0; Qwen3.5-0.8B `6ab46149…` apache-2.0;
brittlewis12 Llama-3.2-3B `2f58b68d…` license none-in-card.
Sample of the unresolved set (Qwen3.5-9B, BotPsy-0.8B,
Arch-Router-1.5B, Llama-Guard-3-1B) still returns HTTP 401
unauthenticated — recorded as unresolved access failures only;
**a 401 is not proof that a token is required or would suffice**,
and no token was requested/stored. `other`/empty license rows
still require card-text review before any pinning. **No pin was
changed** (`pins.proposed.json` untouched; still 32 BLOCKED);
applying the 8 rows remains the owner sign-off in
`PHASE1_PINNING_RESEARCH.md` §Proposal. Single-source upstream
metadata is research evidence, not trusted provenance: pinning
additionally needs a trusted-channel decision (e.g. verified
mirror/signing) under G07.

### 5.10 Performance planning — completion check (analysis only)

`PHASE1_PERFORMANCE_CONTINUATION.md` P0–P4 reviewed end-to-end.
Planning is complete as a *plan*; execution is blocked on
authorized target hardware (WSL timings are explicitly not
representative and none are claimed here). Remaining plan gaps:
no named benchmark owner, no raw-data retention location, and
P1 Guardian thresholds/hysteresis deliberately undefined until
P0 data exists (correctly sequenced — do not invent values).
Completion criteria in the doc (baseline → per-change raw
evidence → safety/privacy/regression sign-off) are adopted as-is
for §5.12 group 4. No Lab/Guardian/Optimizer code exists or was
added; preload NVMe-skip effectiveness remains unmeasured.

### 5.11 Rayan Connect — threat-model outline (design only, STRIDE)

Audit (`PHASE1_RAYAN_CONNECT_AUDIT.md`) + proposed architecture
re-verified: no coordinator, pairing, transport, encryption, or
device session exists; clipboard fail-closed; LocalSend is a
registry GUI entry, not a verified adapter. Threat outline for
any future v1 (mitigations are *requirements to design*, not
implemented controls):

| Element | STRIDE | Threat | Required mitigation before build |
|---|---|---|---|
| Pairing handshake | S/T | Impostor device pairs; MITM swaps keys | User-verified authenticated pairing (compare-and-confirm), per-device identity keys, no blanket trust |
| Transport | T/I | Eavesdrop/tamper with files, clipboard, notifications | Encrypted authenticated channel; integrity per message/file |
| Capability grant | E | Paired device inherits all capabilities | Default-deny, per-device/per-capability grants, revocation list honored offline |
| Clipboard/notifications | I/E | 2FA codes, passwords, private notifications leak/sync | Off by default; explicit per-item share; redaction; never persist bodies by default (ANCS precedent) |
| File transfer | T/D | Malicious file, oversized transfer, path traversal on receive | Size/type bounds, sandboxed receive dir, virus-scan hook point, resume integrity |
| Local registry | S (false assurance) | Registry entry mistaken for enforced policy on external apps (LocalSend GUI) | Documented non-enforcement; adapter verification step before automation claims |
| Audit trail | R | Unattributable transfers/actions | Signed local audit log (who/what/when/device) with retention + export; `audit-logging` patterns apply |

Status: **proposed / not implemented**; product decision whether
Connect v1 is in release scope at all remains the owner's
(§5.12 group 1). No listener/pairing/permission was created.

### 5.12 VM / real-model / security / release evidence — plan gap check

`PHASE1_VM_EVIDENCE_PLAN.md` V1–V15 + P1–P4 mapped to gates
G01–G16: coverage is complete for lifecycle (V5/V9→G01/G08),
installer/transactions (V1–V4/V7/V8→G03/G05/G11), admission
(V6→G02), data/backup/keys (V10/V15→G04/G13/G14), D-Bus (V12→G06),
voice (V13→G12), soak (V14→G08/G12). Gaps recorded (plan-level,
fill under the approvals in the final report's grouped list —
no gap is filled by assertion here):

- No explicit step *selects* the endpoint-binding mechanism
  (authenticated child IPC vs inherited FD vs other) — V5
  captures binding *evidence* (`ps`/`ss`/argv) but the mechanism
  decision, including pinned-server capability verification,
  needs its own prerequisite step once a binary is named (P2+).
- No step measures device/GPU memory release (V5 is host-RSS
  only); add GPU/swap/PSI series + idle-return criteria.
- G07 pinning has no verification step (independent re-hash of
  downloaded artifact in the VM vs pinned digest before load).
- G10 exact-candidate CI, G14 signing/SBOM procedure, G06
  independent-review assignment, and G16 pilot criteria/rollback
  triggers are named as gates but have no procedural plan in
  tree (BD-9) — they cannot be self-attested.

**Grouped approvals requested (unchanged holds):** (1) push +
candidate SHA/owners + pre-existing-doc commits (with §5.4
corrections); (2) protected `config.py` enrollment (BD-1),
per-artifact pin approvals + access routes + llama-server build
naming (BD-7/G07), then BD-6 wiring; (3) production wiring/
enablements (Q4/Q6/Q7, token implementation, D-06 redesign,
key ceremony/backend Q13/Q14), W2-candidate apply decision;
(4) VM/hardware execution BD-8 (V1–V15) incl. pinned real-model
evidence; (5) BD-9 release machinery: exact-candidate CI,
signing/SBOM, independent security review (G06), pilot (G16).
Until then: **NO-GO, 0/16 gates PASS.**

## 6. Addendum (2026-12-11, second session): BD-1 + disposable-VM evidence

### 6.1 BD-1 enrollment implemented (`267f124`, then `b34b189`)

Owner approval (second session) implemented the §5.12/(2) BD-1 item:
`admission_enrollment.py` + env-gated `config.py` hook (default OFF,
exact `CELINA_ADMISSION_ENROLL=1` and `DRY_RUN != 1`, fail-closed),
single-entry protected-pin regen (`config.py` `fe103ab8…` →
`6d45be4f…`, verified with `--check`), module-manifest regen
(298 modules). 12 fresh-interpreter tests incl. **verified** env-unset
rollback (new process imports clean, adds no participant/token;
already-running processes stay enrolled until exit). Full suite on
the exact tree: 6985 passed (log `full-bd1-enrollment.log` SHA-256
`e4081bcc1ae78917f3ff255b0e0c014e851f2d1f73bc9e70a8f19711af5ffcad`).
Follow-on `b34b189` fixed Windows PowerShell `$(...)`/quote
interpolation in `os_shim` notification + screenshot paths (trace
§7) and added the model-prep record; full suite: **6987 passed,
17 skipped, 0 failed** (log `full-osshim-escape.log` SHA-256
`3d2a98eba9dce3234764e2c6a0106d817d80a28425acc44dc9eb4b14dc49ef95`).

### 6.2 VM environment identity (what was actually run)

- **Host:** Windows 11 Pro, AMD Ryzen 5 PRO 8500G, 16 GB RAM,
  12 logical CPUs, C: 417 GB free. Hyper-V role **not** installed
  (`vmms` absent; only WSL2's `vmcompute`/`HvHost`); no
  VirtualBox/VMware/QEMU binaries pre-existing; no existing VMs
  found or touched. Installing Hyper-V was **not** attempted
  (elevation + reboot).
- **Hypervisor used:** QEMU 10.2.1 (`qemu-system-x86_64`,
  `qemu-utils`, Ubuntu resolute debs) **extracted user-locally**
  under `/home/tester/phase1-vm/root` in WSL2 — no `apt install`,
  no sudo, no system change. Acceleration: **TCG**
  (`-accel tcg,thread=multi`, `-cpu max`, 3 vCPU, 3072 MiB).
  `/dev/kvm` exists in WSL2 but `tester` is not in group `kvm` and
  `sudo` requires interactive authentication (unavailable to the
  agent; no passwordless sudo created) — KVM is a grouped request
  in §6.5, TCG is the recorded limitation.
- **Guest image:** `ubuntu-26.04-server-cloudimg-amd64.img` from
  `cloud-images.ubuntu.com/releases/26.04/release/`, 845,607,424 B,
  SHA-256 `28e6cfe70a195c262710462f8047639f7948b48adcb4a3f1417fe1a53850ab6d`
  verified against the release `SHA256SUMS` (`sha256sum -c` OK).
  Disposable overlay qcow2 (20 GiB) at
  `/home/tester/phase1-vm/overlay.qcow2` (preserved after shutdown,
  943 MB); NoCloud seed ISO (`CIDATA`, `genisoimage`) with a
  disposable ed25519 keypair kept only under
  `/home/tester/phase1-vm/` (never in the repo).
- **Guest:** `rayanos-vm1`, Ubuntu **26.04.1 LTS**, kernel
  `7.0.0-44-generic`, Python 3.14.4, cloud-init `status: done`,
  `/dev/vda1` ext4 19G. Network: QEMU user-net NAT
  (`hostfwd 2222→22`).
- **Candidate:** clone commit tree-identical to Windows HEAD
  `b34b189…` (tree `31a78609…`; `ls-tree` diff empty incl. modes);
  transferred as `candidate.tar.gz` SHA-256
  `acc12b40c6392d834d72bde73bfd44de55b2ed5c02fe972635f3ee40feef60a8`.
  Guest venv from the same pinned `pip-freeze.txt` (28 packages,
  pytest 9.0.3).

### 6.3 Guest test runs (real guest OS/kernel, fixture suites)

| Run | Command scope (guest, candidate tree) | Result |
|---|---|---|
| Stage 3 | `test_phase1_admission_enrollment.py` + `test_os_shim.py` + `test_phase1_stage_matrix.py` + `test_phase1_toggle_defaults.py` + `test_phase1_storage_inventory.py` + `test_phase1_writer_inventory.py` | **50 passed** |
| Stage 4 | `test_phase1_install_coordinator_prototype.py` + `test_phase1_admission_xproc_prototype.py` + `test_phase1_backup_manifest.py` + `test_phase1_writer_gate.py` | **101 passed** |

These are the repo's fixture suites executed on a real guest
kernel/filesystem (not WSL) — they promote the VM column from
"none" to "guest-OS fixture evidence" for G02/G03-adjacent claims
only. Live installer stage execution, kernel replacement (V3),
destructive opt-ins (V4), and real-model steps (V5/V9/V11, needs
P2 artifacts) were **not** run.

### 6.4 Hard power-off drill (BD-1/V8-adjacent, guest-self-contained)

Sequence (all inside the guest except the kill): enrolled runner
(`CELINA_ADMISSION_ENROLL=1`) fsync-wrote `fixture.db`
(`committed-before-powerloss`), controller claimed + began close
(`acquire_exclusion=False` while the participant was active —
drain semantics on a real guest), runner observed CLOSING, then
the host `kill -9`'d QEMU (hard power-off, 13:15:38Z as printed by
the harness) and restarted the same overlay.

Post-reboot (new boot_id `a2c164e7…` vs recorded `5c012162…`):

| Artifact | Pre-kill SHA-256 | Post-boot SHA-256 | Verdict |
|---|---|---|---|
| `record.json` (state=closing) | `f71e4a9c…611b65` | identical | durable state survived |
| `participants.json` | `704aacf1…927af` | identical | registration survived |
| `active.json` (stale pid 5246 token) | `bd03fbd0…9955dc` | identical | stale token visible (not silently dropped) |
| `fixture.db` | `49d45673…923bcbb44d5035663ec6d4948bfd42fe56558a08892849c8dd49132` (full) | content `committed-before-powerloss` intact | fsync durability held |

- Re-enrollment **refused fail-closed**: import aborted with
  `AdmissionEnrollmentError: … admission record is from a different
  boot; refusing…` (rc=1) — never a silent "ok".
- Operator recovery verified: stale gate files hashed, moved to
  `stale-gate-backup/`, fresh enrollment succeeded (`rc=0`,
  `ENROLLED:True`).
- **Honesty note:** the launch `ssh` client wedged post-connect
  for ~2 h 47 m (backgrounded guest job held the session channel;
  stdin not redirected). Only that stuck client PID was terminated
  (guest responsive throughout; drill script, QEMU, and guest
  runner untouched) and the drill then proceeded as designed.
  Future launches must redirect stdin (`< /dev/null`).

### 6.5 Limitations — what this does and does not prove

- **TCG emulation**, not KVM/hardware: timing-sensitive criteria
  (boot-time budgets, performance) are not evidenced here.
- Power-off at an **idle marked point after fsync** — not a
  mid-write tear (torn-write detection remains fixture/`_checksum`
  evidence) and not host power loss.
- No P2 artifacts (llama-server/model): V5/V9/V11/V13/V14 not run.
  No live install/uninstall, no Secure Boot variants, no sign-off
  or reviewer — per the VM plan, no gate moves to PASS on this
  alone (G10/G06 still required). **Phase 1 remains NO-GO, 0/16.**
- Grouped approvals now: pins G1–G6
  (`PHASE1_MODEL_PREP_RECORD_20261211.md`); BD-5 completion-review
  decisions (binding/GPU criteria, injected-runner) + V5/V9 after
  pins; enablements (Q4 default-on, Q5/Q6/Q7, D-06 when unheld);
  optional owner-run WSL elevation for KVM
  (`sudo usermod -aG kvm tester` + QEMU rerun for timing evidence —
  owner completes any authentication prompt personally; no
  passwordless sudo); BD-9 machinery (exact-candidate CI,
  SBOM/signing, independent review, pilot); push decision.

## 7. Addendum (2026-12-11, third session): live-guest cases, binding evidence, trace fixes

### 7.1 Remaining guest cases (same preserved overlay, TCG; boot `efbc4c7a…`)

Labels are deliberate: **LIVE-GUEST** = real guest OS processes/filesystem;
**PROTOTYPE-IN-GUEST** = experimental coordinator/gate/backup APIs driven in
the guest with real process kills (not the production installer).

| Case | Kind | Result |
|---|---|---|
| Stage-00 refusal (fake `lsb_release` 20.04) | LIVE-GUEST | rc=1; OS + RAM gates fired; **zero files** in scratch HOME |
| Stage-00 with RAM override (guest has 3 GiB) | LIVE-GUEST | Hard gates pass (override announced); stage then fails rc=1 at its Python-env step: `defusedxml` missing from the **system** interpreter (venv PATH does not take — script pins its interpreter). Recorded finding, not a pass |
| Dry-run `--profile macos-only --only 00,10,20` | LIVE-GUEST | **rc=0**, all 3 stages pass; scratch HOME empty afterwards; no `/tmp/macubuntu-dryrun-virtual` created — zero-side-effect dry-run proven live |
| Coordinator kill-matrix (6 crash points, real `os._exit` in child) | PROTOTYPE-IN-GUEST | **6/6 MATCH**: `no-transaction`, `prepared-not-published`, `aborted-not-flipped` (rollback correctly refused), `aborted-units-applied` (rollback restores), `needs-verify` ×2 (`commit_verify` ok) |
| Admission controller kill mid-close | PROTOTYPE-IN-GUEST | Takeover refused while alive (`WrongController`); kill → `recover_controller` → REVIEW → `verify_and_reopen` → OPEN |
| Backup tamper sequence | PROTOTYPE-IN-GUEST | Good snapshot `ok=True`; byte-flipped copy `ok=False, hash_match=False`; signed verify ok; tampered manifest `ok=False`; sandbox restore ok for good, refused (`BackupValidationError`) for tampered |
| Import timings (planning only) | LIVE-GUEST | `config` import 0.48–0.52 s; `router` import 3.45–8.77 s (TCG variance — not representative of target hardware) |

Detection fix along the way: my first driver read `recover()["state"]`
(actual key: `status`) — driver bug, corrected; the 6/6 matrix above is
the rerun.

### 7.2 Runtime binding/memory evidence (`c287c60`, guest-verified)

`proc_binding` implements the §7-trace proposal as *evidence*, not a gate:
spawn capture in `llama_server` (owned pid/argv/starttime), observe-only
capture in `gear05` after `running()` and measured release assessment
after confirmed cleanup. **Identity checks and child exit are explicitly
not treated as proof** of ownership or memory release (see module
docstring): `verified` needs starttime-pinned pid + exact argv +
socket-inode ownership for binding, and pid-absent + GPU-absent for
release, with missing measurements = unverified. (Superseded on the
host-band clause by §8.1: the band is context only since `242806d`.)
15-test suite passes on WSL and in-guest (live child socket binding).
Remaining BD-5 decisions (enforcement point, tolerance band,
injected-runner seam) are grouped for the completion review; V5 real
evidence still needs P2 artifacts. Full suite: 7002 passed
(`full-proc-binding.log` SHA-256 `8994c641…`).

### 7.3 Trace fixes (`0e58e96`) + one pre-existing flake fixed

Spotlight rofi payload validation and `os_shim.open_url` http(s)-only
allowlist (trace §8). Full-suite run first exposed a pre-existing flake in
`test_restart_token_consumed_by_restarted_process`: tampering by appending
`ff` is a no-op for tokens already ending `ff` (~1/256). Fixed to flip the
first hex char; 6/6 repeats pass. Final full suite on the exact tree:
**7022 passed, 17 skipped, 0 failed** (`full-trace-fixes2.log` SHA-256
`9dab147b…`); spotlight/os_shim/binding suites also pass in-guest (60).

### 7.4 Performance / Connect / release notes (planning & design only)

- **Performance:** guest timings above are emulator planning data only.
  P0 still needs authorized target hardware; no optimization claimed.
- **Connect (design options, no implementation):** recommended —
  direct LAN **mTLS with QR-code pairing + short-authentication-string
  confirmation**, device keys pinned after pairing, no cloud relay
  (privacy), no unauthenticated listener. Rejected: plain TCP (no
  identity), cloud relay (metadata/third-party trust), D-Bus-only
  (same-machine scope). Pairing/transport approval still required.
- **Release prep:** candidate-freeze preflight is now concrete —
  protected-hashes `--check`, module-manifest `--check`, clean-tree +
  tree-hash equality proof (as performed for `c287c60`/`0e58e96`
  candidates), full-suite log retention. CI/SBOM/signing/pilot remain
  owner-unassigned procedures (§E of the checklist); nothing executed.

**Phase 1 remains NO-GO, 0/16 gates PASS** (guest evidence feeds gates;
it does not pass them without G10 exact-candidate CI, G06 review, and
sign-off).

## 8. Addendum (2026-12-11, fourth session): binding race review + semantics fix

### 8.1 Endpoint-binding mechanism review (observe-only until enforcement decision)

Reviewed `proc_binding` + spawn capture + `gear05` hooks for races and
failure modes. The mechanism stays **observe-only**; nothing here gates
dispatch yet.

- **Capture window:** `llama_server.load` captures pid/argv/starttime
  immediately after `Popen`, before any `poll()` — so even a child that
  dies instantly is an unreaped zombie whose `/proc/<pid>/stat` still
  yields the correct starttime; unverified then comes from the empty
  cmdline/socket checks, not a missing starttime. Full-argv equality
  against the spawn-captured argv is now **required** for `verified`
  (review fix: token checks restricted to `-m`/`--port` value positions,
  `expected_argv=None` can never verify).
- **TOCTOU:** `verify_owned_endpoint` now re-reads starttime after all
  other reads and fails if it changed mid-call; gear05 re-captures
  evidence post-chat (observe-only). The remaining capture→chat window
  (child dies → foreign server rebinds the port) is addressed at
  enforcement time by immediate pre-chat re-verification plus this
  post-chat re-capture, with unverified = refusal. A `pidfd` (Linux
  pidfd_open/poll) remains the stronger future primitive: it pins the
  exact process incarnation and reports its exit without pid-reuse
  ambiguity — evaluated, not adopted yet (platform surface + test cost).
- **Socket ownership:** listen-state (0A) inode from `/proc/net/tcp[6]`
  (field 9) ∩ pid fd `socket:[inode]` set. Dual-stack appears in tcp6
  (unioned). TIME_WAIT/established excluded. `hidepid` can hide other
  users' fds — our child is same-uid, and any unreadable evidence yields
  unverified, never assumed.
- **Unavailable evidence:** non-Linux, missing `/proc`, missing
  `expected_starttime`, missing `expected_argv`, a GPU row with unknown
  (`[N/A]`) memory for the pid, or absent GPU tooling (incl. ROCm-only
  hosts) all yield `verified=False` fail-closed (review fix: unknown
  GPU rows and unpinned pid-absence are `None`, never `True`).
- **Memory semantics corrected this session:** global `MemAvailable`
  recovery is **context only** — it neither proves per-model release
  nor vetoes per-model evidence. `verified` now requires per-model
  evidence only (starttime-pinned pid absent + no GPU memory for pid);
  an out-of-band host reading with pid+GPU absent still verifies, and
  in-band alone with unknown GPU still does not. RED→GREEN test added;
  full suite re-run on the amended candidate (see §8.3 log line).

### 8.2 Stage-8/9 live-guest results (KVM-as-root in WSL; overlay preserved)

| Case | Kind | Result |
|---|---|---|
| Binding suite in-guest (band + argv-exact files) | LIVE-GUEST | 17 passed |
| Stage-00 live (guest `defusedxml==0.7.1` installed; RAM override announced) | LIVE-GUEST | **rc=0** (prior system-interpreter failure resolved guest-side) |
| Live install subset (00,10,20, macos-only, fail-fast) | LIVE-GUEST | rc=1 with **recorded failures**: pipx `gnome-extensions-cli==1.4.0` failed; MacTahoe GTK theme failed. All other subset work executed (apt stage‑10 completed) |
| `--verify` after subset install | LIVE-GUEST | rc=1: **13 required failures, 44 optional warnings** (stable across reruns; per-item categorization from the preserved guest log remains open — counts only) |
| Interruption (SIGKILL process group mid-stage‑20) | LIVE-GUEST | Kill effective mid-install |
| Installer `--rollback` after interruption | LIVE-GUEST | **rc=1 “No snapshot to roll back”** — recovery gap: snapshots from the prior completed install were not discovered/applied by rollback. Recorded as a technical finding, not a pass |
| Reinstall to completion | LIVE-GUEST | rc=1, same two recorded failures (deterministic) |
| Admission controller kill **inside** `maintenance_exclusion` | PROTOTYPE-IN-GUEST | Writer lease refused during exclusion; kill → REVIEW → reopen OPEN |
| WAL snapshot under active writer | PROTOTYPE-IN-GUEST | 3/3 snapshots `ok=True`; final snapshot 99 rows validated |
| **True power-off mid-publish** (pause after pointer flip → host `kill -9` QEMU → reboot same overlay) | PROTOTYPE-IN-GUEST | New boot: `different-boot`; old boot: `needs-verify/publishing, current=gen2`; `commit_verify` → `committed`. Durable journal classification exactly as designed |
| D‑06 dry-run (guest) | LIVE-GUEST | rc=0; plan shows the wrong `ydotoold.service` disable/rm lines (installed unit is `ydotool.service` per stage‑30/verify) |
| D‑06 live uninstall (guest only, no purge) | LIVE-GUEST | rc=0 “rollback complete”; `/etc/macubuntu` removed; data preserved. Orphan checks inconclusive for ydotool/wrappers (stages 30/features never installed in this guest) — code review remains primary D‑06 evidence |

Guest was shut down cleanly after each stage; overlay preserved at
`/home/tester/phase1-vm/overlay.qcow2`. Two guest-side `ssh` client wedges
(post-connect hangs on background-launch sessions) were resolved by
terminating **only** the wedged clients; guest, QEMU, and drill children
were untouched and healthy throughout (verified by independent probes).

### 8.3 Log lines + incomplete-vs-held matrix

Full-suite logs (WSL clones, `/home/tester/phase1-env-20261211/logs/`):
`full-mem-band-context.log` SHA-256
`d9ebbaa74c61ab133ca463806e94f9ebecbd8caf8518c0d31b6e21f2620d7735`
(7023 passed); `full-argv-exact.log` SHA-256
`9fc00356fa80d4cd044a8d84ed3b4a33d4fa6cfcba3a0dcc6b2c7bd37adcd34f`
(7024 passed). Binding guest reruns: 15 → 17 passed across stages.

**Technically incomplete (not approval-blocked):** installer rollback
snapshot discovery after interruption (above); verify 13-required-failure
categorization; pipx/theme recorded install failures; binding enforcement
wiring (observe-only by design pending BD‑5 decision); D‑06 receipt
redesign implementation (review complete, replacement not built).
**Held for approval:** model downloads/pins (G1–G6), BD‑1 default-on,
D‑06 live-host application, real devices, signing/pilot/push, hosted CI.
See `PHASE1_APPROVAL_PACKAGE_20261211.md` for the decision-ready record.

### 8.4 Stage-14–31 fix verification (rollback, stage‑00/35/45, verify)

All installer defects reproduced in the disposable guest were root-caused
and fixed with guest re-verification (commits `40c5c12`, `24b464a`,
`6357bfe`, `722fc52`, `3051bc2`, `c0c8272`):

| Defect (guest-reproduced) | Root cause | Fix | Guest re-proof |
|---|---|---|---|
| Rollback “No snapshot” despite valid snapshots | (1) unprivileged discovery vs root‑owned 0700 dirs; (2) glob expanded by unprivileged shell; (3) current run's fresh `RUN_SNAP_ID` preferred over existing snapshots | Sudo discovery fallback (plain-first), glob inside `sudo bash -c`, fallback-to-discovery when preferred ID has no manifest | Stage‑18/31: rollback rc=3, latest snapshot applied, entries removed/restored correctly |
| Snapshot manifest lost earlier entries | Unprivileged `[[ ! -f manifest ]]` always “missing” on 0700 root dir → recreated empty each call | Create-if-missing inside privileged appends; tolerant already-check | Stage‑18: placeholder + existed entries both preserved |
| Stage‑00 live rc=1 (missing `npu_detect.sh`) | hw_detect.sh sources sibling never installed | Install via `copy_root_file` (direct + sysext staging) | Stage‑15/18: probe writes valid `hardware.json` |
| Stage‑00 NPU parse SyntaxError | Nested escaped quotes in f-string expression | Env-passed heredoc (`PYEOF`) | Stage‑18: `npu=none(none)` parsed, stage‑00 rc=0 |
| Sysext merge rc=1 | Stage‑00 staged to `$WORKDIR` but merge script read repo path; systemd 259 `merge` takes no name arg | `SYSEXT_SRC` override from stage‑00 + arg-less merge + dst mkdir | Stage‑18: “Sysext merged successfully” |
| Stage‑35 recorded failure `apt: systemd-socket-proxyd` | No such apt package (binary ships with `systemd`) | Presence-check the binary, apt-install `systemd` only if absent | Stage‑14: stage‑35 rc=0 |
| Stage‑45 hard-exit rc=1 | `evince-thumbnailer` package absent on 26.04; bare `apt_install_each` returns 1 → `set -e` abort | `evince` package + `|| true` guards on bare sites (stages 10/30/45) | Stage‑31: stage‑45 rc=0 PIPELINE COMPLETE |
| Verify required phantom failures | `INFO` counted as required failure (HW_ASSERT-gated sites); double-escaped `\K` grep patterns; preset sections vs resident max conflated; Ulauncher required while thirdparty installs forbidden | INFO never counts; slice/models.ini undeployed → WARNING; PCRE patterns fixed; sections excluded from healthy condition; Ulauncher required only with `INSTALL_THIRDPARTY=true`; generator emits tier `parallel_slots` | Stage‑31: **verify rc=0 HEALTHY, Required 0 under both default-8gb and macos-only profiles** (optional warnings 17/15 remain: LUKS/AirPlay/iOS-USB/Sidecar/KeePassXC/PowerTOP/battery/stage‑40/50 items not in subset scope) |
| Stage‑70 slice mismatch + models.ini never deployed | Profile loaded by legacy tier name (no such file); generator had no installer caller; `ollama pull` inherited lock fd 9 | Ram-tier-first profile load (+CPU/IO weights), stage‑70 generates models.ini, pull closes fd 9 | Stage‑25: slice 3500M/4200M/35 exact, models.ini generated; stage‑31 verify healthy both profiles |

Full-suite chain for these fixes (exact trees): 7043 → 7046 → 7048 →
7051 → 7052 → **7055 passed, 17 skipped, 0 failed** (logs
`full-rollback-fallback.log`, `full-stage70-fix2.log`,
`full-verify-modelsini.log`, `full-stage45-fixes2.log` in
`/home/tester/phase1-env-20261211/logs/`).

**Still technically incomplete (not approval):** full stage-set live
install (stages 25/32/33/40/50/55/60/61 not run live); apt/manual
installs are outside snapshot rollback by design; D‑06 receipt redesign
implementation (review complete, held); binding enforcement wiring
(observe-only by decision). **Phase 1 remains NO-GO, 0/16 gates PASS** —
guest verify-healthy is subset-scope evidence, not a gate pass.

## 9. 2026-12-12 addendum — exact-HEAD suite, 312 attribution, binding exclusivity, WSL-host ownership experiment

### 9.1 Full suite on exact HEAD `fa7bac7` (fresh LF clone, WSL)

Method: `git clone -c core.autocrlf=false` of the Windows repo into
`/home/tester/phase1-env-20261211/clone-candidate`, checkout
`fa7bac7307b1cf677f2953926d169679d1142e15`, verified tree
`426fece805058475272a356e5333afd5762e3c80`, `git status` dirty = 0.
Command (recorded in `logs/full-candidate.log.env`):

```
PYTHONPATH=<clone>/macubuntu/features/celina PATH=/home/tester/phase1-env-20261211/venv/bin:$PATH \
  /home/tester/phase1-env-20261211/venv/bin/python -m pytest <clone>/macubuntu/tests/ \
  -o addopts='' -p no:cacheprovider -q
```

Environment: Python 3.14.4 (pinned venv), Ubuntu WSL2 kernel
`6.18.58.1-microsoft-standard-WSL2`, `bash` 5.3.9 at `/usr/bin/bash`.

**Result: 7064 passed, 17 skipped, 0 failed, exit 0, 269 s**
(`logs/full-candidate.log`, finished 2026-12-12T09:33:39Z).
This is the first full-suite run recorded on this exact tree.

### 9.2 The earlier "312 failed" run — attribution by reproduction + baseline

The 312-failure run (6682 passed / 89 skipped / 312 failed) was
executed in the dirty detached clone
`/home/tester/phase1-env-20261211/media-git` (HEAD `cc5ae8c`,
18 dirty paths incl. copied Windows files). Its log was **not
retained** in `logs/` (searched 2026-12-12 — no file contains
"312 failed"), so a literal failure-set diff is impossible; the
following controlled comparisons were executed instead:

- Focused tests (`test_read_version_sh_returns_4_4_0`,
  `test_live_socket_binding_against_real_child`) with correct PATH
  (`venv/bin:$PATH`): **pass in both** the clean clone and media-git.
- Same focused tests with `PATH=<venv>/bin` only (no `/usr/bin`):
  **fail in both trees** with the exact recorded signature
  `FileNotFoundError: [Errno 2] No such file or directory: 'bash'`
  (subprocess lookup). 51 test files reference `"bash"`, 191 use
  `subprocess` (177 `"bash"` lines) — a PATH-less invocation
  plausibly fails tests at the 312 scale.
- Clean-clone full-suite baseline on `753606f86e7a3f0504babf526eea79af22329697`
  (tree `930e3e5641861a8d2d7db7747c42c0a4893e8523`; the
  `753606f..fa7bac7` delta is docs-only, 5 files, +337/-5),
  identical method/env/clone procedure:
  **7064 passed, 17 skipped, 0 failed, exit 0, 267 s**
  (`logs/full-baseline753.log` + `.env`, finished
  2026-12-12T09:38:16Z) — identical counts to the candidate run
  in §9.1, as expected for a docs-only delta.

Attribution: the 312 failures track the **invocation environment**
(PATH without system directories), not the candidate delta and not
the dirty tree per se — identical outcomes in both trees under
both PATH conditions for the traced signature. The earlier
headline numbers from that run remain unverified and are not used
as evidence anywhere in this record.

### 9.3 Binding exclusivity fix (`proc_binding`, observe-only preserved)

`verify_owned_endpoint` previously set
`listening_socket_owned = bool(port_inodes & own_inodes)`: a foreign
`SO_REUSEPORT` listener sharing the port would not fail
verification even though the kernel load-balances the request
stream. Fix adds a seventh check,
`listening_socket_exclusive` (every loopback listen inode on the
port belongs to the owned pid; empty/unreadable/dead-pid cases fail
closed), which `verified` now also requires. No dispatch gating
changed (BD-5 enforcement still pending decision).

Tests (`test_phase1_endpoint_binding.py`, WSL focused run:
**31 passed**, incl. by name
`test_verify_competing_listener_on_port_is_not_exclusive` PASSED and
`test_live_reuseport_competitor_breaks_exclusivity` PASSED — the
latter is a live-kernel pair of SO_REUSEPORT listeners where both
opt in; the check logic, not the kernel default, is what fails
verification there).

### 9.4 WSL-host real-server ownership experiment (quarantine artifacts)

Host caveat: WSL2 Ubuntu (not the QEMU guest, not hardware).
Artifacts re-hashed this session before use (consistent with
pre-recorded digests): `smollm2-135m-q4_k_m.gguf`
SHA-256 `2e8040ce…c68c2d`, llama-server b13171 tarball
`9dfd0678…401e9b`. First launch failed: `libgomp.so.1` absent in
WSL (guest had it). Remediated **without distro change**: Ubuntu
`libgomp1_16-20260322-1ubuntu1.1_amd64.deb` (SHA-256
`ae9eb46d…9d4cf`) downloaded into quarantine and extracted locally;
only `LD_LIBRARY_PATH` for the experiment pointed at it.

Recorded (`logs/runtime-ownership-exp.json`): llama-server b13171 +
smollm2 on loopback port 34101, pid 2335883, starttime 17896769.

- Health OK; chat completion OK; `verify_owned_endpoint`
  **verified=True** with all seven checks True (single listen
  inode `8162624` in both port table and pid fd set; exact argv).
- Plain competing bind: `FAILED errno=98 Address already in use`.
- Live SO_REUSEPORT competitor attempt: **never joined the port**
  (single inode throughout; re-verified True after competitor
  exit). Consistent with the kernel rule that REUSEPORT sharing
  requires every group member to opt in before bind — llama-server
  does not opt in, so kernel refusal, not our check, provided the
  exclusivity here. The check itself is proven by §9.3 unit/live
  tests where both sides opt in.
- Memory at load (after one chat): VmRSS **169412 kB**, PSS
  **164349 kB**, Private_Clean 115628 + Private_Dirty 47652
  (USS≈163280 kB), Shared_Clean 6132 kB; `/proc/<pid>/io`
  read_bytes 21540864, write_bytes 0 (mmap page-ins are not
  read_bytes — recorded, not interpreted as model residency proof).
- SIGTERM exit code 0. `assess_memory_release`: `pid_absent=True`,
  `gpu_pid_absent=None` (no GPU query — **GPU still NOT TESTED**),
  `host_memory_within_band=False` (context only, tolerance 0),
  `verified=False` — honestly unverified, as designed.
- After owned death, a foreign fake HTTP endpoint on the same port
  claimed `smollm2-135m-q4_k_m.gguf` via `/v1/models` and health
  OK, while `verify_owned_endpoint` for the old pid returned
  **verified=False** (`process_exists=False`,
  `starttime_match=False`, port inode = fake's, pid inodes = ∅).
  Endpoint assertions alone would have accepted the fake.

Scope limits (unchanged): single-instant verification per capture;
pre/post-chat captures in `gear05._llama_generate` narrow but do
not cryptographically bind replies to the child (documented
residual, `gear05.py:824-827`); no GPU host; WSL ≠ hardware.

### 9.5 Focused admission / recovery suites (independent verification)

- Admission (G02), 6 test files on exact tree `426fece8…`:
  **59 passed** (`logs/focused-admission-g02.log`).
- Backup/validation + installer snapshot wiring (G03/G04):
  **89 passed** (`logs/focused-recovery-installer.log`).
- Security-package integrity: all 24 references in
  `PHASE1_SECURITY_REVIEW_PACKAGE.md` verified to exist;
  `shell=True` grep over `celina_pkg` hits only 2 docstrings
  (consistent with the AST trace's 0 sites).

**Phase 1 remains NO-GO, 0/16 gates PASS.** §9.1–9.5 are fixture /
WSL-host evidence; no Real (hardware) or Release column is filled
by them. G07 unchanged (32/32 BLOCKED); BD-5 enforcement, BD-1
default-on, D-06, pins, push, signing, pilot all still held.
