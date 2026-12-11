# Phase 1 — Pre-import admission enrollment design (Q3, DESIGN ONLY)

Status: **design only — no code changed, no protected file touched.**
Approval given: Q3=B (design doc, no implementation). Implementing any
part of this requires a fresh approval plus a protected-pin update
(see §5). **Update 2026-12-11:** implementation followed under explicit
owner approval (env-default-off, fail-closed, single-entry pin regen);
see `PHASE1_BD1_ENROLLMENT_DRAFT.md` §6 for the as-built record. The
design text below is preserved as approved. Prototype surface: `celina_pkg/admission_gate_xproc.py`
(`SharedAdmissionGate.register_participant/admit/refresh/recover_controller/
acquire_exclusion/prune_stale`), inventories in
`PHASE1_ADMISSION_ENROLLMENT_CRASH.md` (machine-checked by
`test_phase1_writer_inventory.py`).

## Problem

Admission only protects writers that enroll. Enrollment must happen
*before* a participant's first DB open, in every process that writes —
including processes that import `celina_pkg.config` transitively.
`config.py` is the one module nearly everything imports first (it also
sets `umask 0o077` at import, line 49), making it the natural — and
only reliable — enrollment point. That is why the hook belongs in a
protected file and needs explicit approval + pin regeneration.

## Proposed mechanism (when approved)

1. **New module** `celina_pkg/admission_enrollment.py` (unprotected):
   - `enroll_from_config(config_module) -> SharedAdmissionGate | None`
   - Reads participant identity + roots from the already-resolved
     config values (`SHARED_STORAGE_DIR`, `DB_PATH`/`CACHE_DB_PATH`
     derived roots — enrollment is per effective root, per the
     inventory doc's warning, not per module name).
   - Identity: `f"{os.getpid()}:{boot_id}:{start_time_nonce}"` —
     pid alone is insufficient (pid reuse); boot_id from
     `/proc/sys/kernel/random/boot_id`.
   - Calls `SharedAdmissionGate(root).register_participant(...)` then
     `admit(...)` to obtain this process's active token.
   - Failure policy: **fail closed** — if enrollment is enabled and
     either call raises, raise `AdmissionEnrollmentError` at import so
     the process exits before any writer runs. A silently unenrolled
     writer is worse than a loud refusal (it would write uncoordinated
     while believing itself protected).
2. **Hook in `config.py`** (protected, ~line 150, after path constants
   resolve and alongside the existing `DRY_RUN` guards at lines
   157–186):
   ```python
   if os.environ.get("CELINA_ADMISSION_ENROLL") == "1" and os.environ.get("DRY_RUN") != "1":
       from .admission_enrollment import enroll_from_config  # local import: no cycle
       _ADMISSION_GATE = enroll_from_config(sys.modules[__name__])
   ```
   Default **off** (env unset ⇒ byte-identical behavior to today).
   Local import avoids the config↔gate import cycle (gate imports
   nothing from config by design; confirm at implementation review).
3. **Lifetime:** token refreshed on the gate's existing `refresh()`
   path; `atexit` deregistration is best-effort only (crash leaves a
   stale participant — already handled by pid-liveness + controller
   `prune_stale`/`recover_controller`). No threads spawned by the hook.
4. **Tests planned (implementation phase):** subprocess import-order
   tests (spawn fresh interpreters importing `celina_pkg.config` with
   env on/off; assert participant file appears only when on, and a
   first DB write is refused under held exclusion); fail-closed test
   (corrupt gate root → import raises, no DB file created); DRY_RUN
   test (no enrollment, no files).

## Alternatives considered

- **Enroll in each writer module:** 35 DB openers — unenforceable, and
  every new writer is a new chance to forget. Rejected.
- **Enroll in `sqlite_utils.init_production_db`:** attractive second
  chance (it sees every production connect), but read-only connects
  bypass it, enrollment there is *after* first open by definition, and
  `sqlite_utils` is also imported by tests/fixtures that must not
  enroll. Rejected as primary; possible defense-in-depth later.
- **Daemon-only enrollment (`dbus_service`):** covers the two current
  lease participants but not future writers; the inventory shows
  enrollment must be per-root and universal. Rejected as sole mechanism.

## Risks / open questions for approval

- Import-time failure changes startup behavior for every Celina
  process when enabled — needs the fail-closed test above *before*
  any default-on discussion (default stays off regardless).
- Gate root location must derive from config roots (not a new env
  path) to avoid split-brain gates; multi-root processes enroll once
  per root — API shape needs one review pass.
- `config.py` also imports on Windows-incompatible paths (`fcntl`
  at line 8): enrollment code must stay POSIX-gated like the rest of
  the gate (flock), with Windows failing closed if enabled there.

## §5. Protected-file procedure (when approved)

`config.py` is pinned in `macubuntu/selfimprove/protected_hashes.json`
(6 files). Implementation commit must: (1) make the change above,
(2) regenerate that pin entry in the same commit, (3) run the pin
verification + full config-importing suites, (4) keep the change
env-gated default-off so rollback is `unset CELINA_ADMISSION_ENROLL`.

## Explicitly not in this design

Production wiring of maintenance windows into installer/router (Q4,
deferred by user), token delivery to services (Q5 design, separate
doc), any default-on behavior.
