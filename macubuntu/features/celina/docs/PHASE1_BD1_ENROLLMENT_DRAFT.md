# Phase 1 — BD-1 pre-import admission enrollment: REVIEWABLE DRAFT (not applied)

**Status: IMPLEMENTED 2026-12-11 under explicit owner approval**
(BD-1 item 1 of the session approvals). This document was written
first as a reviewable draft; §6 records what was actually built and
verified. Source design: `PHASE1_ENROLLMENT_DESIGN.md` (Q3=B design
approval). Default remains **off** (`CELINA_ADMISSION_ENROLL=1` and
`DRY_RUN != 1` required); default-on remains a separate decision.

## 1. Current-code anchors (verified 2026-12-11, read-only)

- `celina_pkg/config.py` (protected): path constants resolve at
  lines 130–152 (`BASE_DIR`/`SHARED_STORAGE_DIR`/`DB_PATH`/
  `CACHE_DB_PATH`); `DRY_RUN`-gated directory setup at 168–182 and
  chmod at 186–192. Proposed hook insertion point: **after line 192**
  (all roots resolved, alongside existing DRY_RUN guards) — see §3.
- `celina_pkg/admission_gate_xproc.py`: `SharedAdmissionGate`
  (line 126) with `register_participant(participant_id)` (269),
  `admit(participant_id) -> str` token (277), `refresh() -> str`
  (308), `recover_controller(controller_id)` (352),
  `acquire_exclusion(controller_id) -> bool` (387),
  `prune_stale(controller_id)` (567). It imports `writer_gate`
  (line 64) and uses `writer_gate.maintenance_lease` (439) —
  confirm at implementation review that it does not import
  `celina_pkg.config` (cycle check required by the design doc).
- Pin tool: `macubuntu/tools/update_protected_hashes.py`
  (`--root` argument; verifies/regenerates
  `macubuntu/selfimprove/protected_hashes.json`, 6 entries).
  `config.py` current pin: `fe103ab8…` (verify before any edit).

## 2. Draft new module `celina_pkg/admission_enrollment.py` (NOT created)

```python
"""Pre-import admission enrollment (BD-1, DRAFT — not in tree)."""

from __future__ import annotations

import os
import secrets
import time
from pathlib import Path
from types import ModuleType

from .admission_gate_xproc import SharedAdmissionGate


class AdmissionEnrollmentError(RuntimeError):
    pass


def _participant_id() -> str:
    try:
        boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        boot_id = "unknown-boot"
    return f"{os.getpid()}:{boot_id}:{secrets.token_hex(8)}:{int(time.time())}"


def enroll_from_config(config_module: ModuleType) -> SharedAdmissionGate:
    """Enroll this process in the admission gate for the config root.

    Fail-closed: any gate error raises AdmissionEnrollmentError so the
    importing process exits before any writer runs. Caller (config.py
    hook) invokes this only when CELINA_ADMISSION_ENROLL=1 and
    DRY_RUN!=1.
    """
    root = Path(config_module.SHARED_STORAGE_DIR)
    gate = SharedAdmissionGate(root)
    participant = _participant_id()
    gate.register_participant(participant)
    token = gate.admit(participant)  # exact token semantics per xproc API review
    return gate
```

Open API questions for implementation review (must be resolved
against `admission_gate_xproc.py` semantics before coding):
whether `admit()` returns a token string to retain/refresh and how
refresh is scheduled without spawning threads (design says token
refresh on existing `refresh()` path — call sites TBD); whether
multi-root processes (differing `CELINA_STORAGE_DIR` overrides)
need one gate per root (design: per effective root).

## 3. Draft protected-file change `config.py` (NOT applied)

Insert after current line 192 (after the DRY_RUN chmod block),
env-gated default-off, local import to avoid cycles:

```diff
+# BD-1 admission enrollment (default OFF; see PHASE1_BD1_ENROLLMENT_DRAFT.md).
+# When enabled, fail closed: enrollment errors abort import before any writer runs.
+if os.environ.get("CELINA_ADMISSION_ENROLL") == "1" and os.environ.get("DRY_RUN") != "1":
+    from .admission_enrollment import AdmissionEnrollmentError, enroll_from_config
+
+    try:
+        _ADMISSION_GATE = enroll_from_config(sys.modules[__name__])
+    except AdmissionEnrollmentError:
+        raise
+    except Exception as exc:  # noqa: BLE001 - fail closed at import by design
+        raise AdmissionEnrollmentError(f"admission enrollment failed: {exc}") from exc
```

## 4. Pin regeneration (same commit, when approved)

1. `python3 macubuntu/tools/update_protected_hashes.py --root macubuntu`
   (verify exact CLI at implementation time; tool verifies or
   regenerates `selfimprove/protected_hashes.json`).
2. Diff must show **only** the `config.py` entry changing
   (`fe103ab8…` → new digest); any other entry moving = stop.
3. Rollback: `unset CELINA_ADMISSION_ENROLL` restores byte-identical
   behavior (hook is inert); full rollback = revert the commit
   (pin + hook together, never pin alone).

## 5. Tests required before enabling discussion (implementation phase)

- Subprocess import-order: fresh interpreter with env on/off;
  participant record appears only when on; first DB write refused
  while exclusion held (gate-coordinated, fixture root).
- Fail-closed: corrupt/unwritable gate root → import raises
  `AdmissionEnrollmentError`, no DB file created.
- DRY_RUN=1 with enroll=1 → no enrollment, no files.
- Default-off equivalence: with env unset, config import produces
  no gate files and identical constants (byte-level behavior).
- Windows: enrollment enabled on non-POSIX fails closed (flock
  unavailable) rather than silently unenrolled.

Default remains **off** regardless of test outcomes; default-on
would be a separate approval after VM evidence (BD-8).

## 6. Implementation record (2026-12-11)

- `celina_pkg/admission_enrollment.py` created (this supersedes the
  §2 sketch where they differ): lazy gate import inside
  `enroll_from_config()` (importing `config` with enrollment off does
  not load the flock gate subtree); participant id
  `pid:boot_id:secrets.token_hex(8)`; `boot_id` read from
  `/proc/sys/kernel/random/boot_id` (`unknown-boot` fallback);
  enrollment covers every effective root — `SHARED_STORAGE_DIR` and
  the parents of `DB_PATH`/`CACHE_DB_PATH` (today one root) — with
  partial-failure rollback of already-admitted tokens;
  `AdmissionEnrollment` dataclass exposes `participant_id`, `roots`,
  `gates`, `tokens`, `refresh_states()` (state mirror only — xproc
  tokens do not expire, so no refresh thread) and an idempotent,
  never-raising `release()` registered with `atexit`.
- `config.py` hook inserted after the DRY_RUN chmod block
  (now lines 195–213): `_ADMISSION_ENROLLMENT = None` by default;
  enabled only by the exact env value `1` with `DRY_RUN != 1`;
  failures re-raised as `AdmissionEnrollmentError` (fail closed).
- Pin regenerated with `macubuntu/tools/update_protected_hashes.py`:
  exactly one entry changed, `config.py` `fe103ab8…` → `6d45be4f…`
  (verified `--check` clean after regen; no other entry moved).
  Module manifest regenerated (`classify_modules.py`): 298 modules,
  `admission_enrollment` core/inbound 1, 0 boundary violations.
- Tests (`macubuntu/tests/test_phase1_admission_enrollment.py`, 12):
  fresh-interpreter import on/off matrix (exact `1` only; unset/`0`/
  `true`/`yes`/empty create no gate files); enabled run registers +
  admits and releases the token at exit; corrupt gate root and
  CLOSING gate abort the import with `AdmissionEnrollmentError`
  before any DB file exists; DRY_RUN skips enrollment; a live
  enrolled participant blocks `acquire_exclusion` until it exits,
  after which exclusion succeeds and `maintenance_exclusion` makes
  `writer_lease` raise `WriterGateBusy`.
- Rollback **verified, not assumed**: after an enabled run, a new
  process with the env var unset imports successfully, reports
  `_ADMISSION_ENROLLMENT is None`, and adds no participant/token
  (leftover gate files are inert); re-enabling enrolls again. An
  already-imported process stays enrolled until it exits — unset
  takes effect at next process start. Full code rollback = revert
  the implementation commit (hook + pin + module together).
