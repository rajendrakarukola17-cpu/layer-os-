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
