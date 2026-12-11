# Phase 1 — BD-1 pre-import admission enrollment: REVIEWABLE DRAFT (not applied)

**Status: draft for approval. No code in the tree implements this;
no protected file was touched to produce it.** Source design:
`PHASE1_ENROLLMENT_DESIGN.md` (Q3=B design approval). This draft
pins the design to current line numbers/APIs so implementation,
when separately approved, is a mechanical diff + test run.
Applying any part requires the grouped approval in the session
report (protected `config.py` + pin regeneration).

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
