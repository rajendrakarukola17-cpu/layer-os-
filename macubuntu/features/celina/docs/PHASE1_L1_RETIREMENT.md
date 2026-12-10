# Phase 1 — Legacy L1 table retirement protocol (EXPERIMENTAL prototype)

Status: **implemented as a default-off prototype, not wired into any
production path** (`celina_pkg/l1_retirement.py`, exercised only on
disposable fixture DBs by `test_phase1_l1_retirement.py`). This executes
step 3 of `PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md` option A under its stated
prerequisites where the prototype can enforce them; prerequisite 1
(admission-coordinated writer window) remains the caller's obligation —
the prototype acquires no gate and proves no quiescence.

## What is being retired

The unversioned `l1_cache` table in the shared L0 DB file holds ONNX-era
vectors partly produced with Python's randomized `hash()` (meaningless
across processes, indistinguishable from deterministic rows). Current
code never reads or writes it (`l1_cache_v2` + `EMBEDDER_ID` filtering
only). Retirement reclaims the space and removes the downgrade hazard
of old binaries reading mixed rows; it loses nothing current code uses.
Rollback of the *code* remains a revert; rollback of the *data* is the
quarantine restore below.

## Protocol

1. **Classify (read-only):** `classify(db)` reports table presence, row
   counts, v2 embedder ids, `integrity_check`. Symlinked/non-regular
   files are refused; corrupt files classify as `corrupt`.
2. **Confirm:** `retire(..., confirm_retire=True)` refuses without the
   explicit flag. Nothing changes before this point.
3. **Snapshot first:** the whole DB is copied via the WAL-safe online
   backup API (`backup_validation.snapshot_database`, read-only source)
   into `<quarantine>/<txid>/snapshot.db`, hash-recorded, and validated
   (`integrity_check` + legacy probe-row count must match classify).
   The snapshot is converted back to a single rollback-journal file.
   A `prepared` manifest (schema, txid, before-counts, snapshot SHA-256)
   is atomically written before any mutation.
4. **Transactional drop:** `BEGIN IMMEDIATE`; `DROP TABLE l1_cache`;
   verify *inside* the transaction (legacy absent, v2 row count
   unchanged, integrity ok) — any mismatch rolls back, DB untouched.
   Only then `COMMIT`. `VACUUM` afterwards is best-effort space reclaim
   (failure is recorded in the manifest, not fatal: the table is gone
   either way).
5. **Post-verify + manifest:** re-classify; manifest becomes
   `completed` with after-counts/integrity/vacuum outcome. A
   post-commit mismatch marks `dropped_unverified` and raises — the
   snapshot remains the operator's restore path.
6. **Idempotent:** retiring an already-retired DB returns
   `already_retired` and writes nothing (no new quarantine entry).

## Restore (narrow by design)

`restore(..., confirm_restore=True)` refuses unless all hold: manifest
`completed`/`dropped_unverified`; snapshot hash + integrity + legacy
probe count validate; current DB classifies clean with legacy absent;
**v2 row count still equals the manifest's after-count** (any
post-retirement write makes the file-replace restore diverge → refuse,
operator merges manually); and no uncheckpointed WAL content remains
(a TRUNCATE checkpoint is attempted; a still-non-empty `-wal` refuses).
The rebuilt DB is produced beside the target via the backup API,
re-verified, then `os.replace`d over the target (directory fsync
best-effort). Manifest becomes `restored`.

Known limitations, stated plainly:

- File-replace restore swaps the DB inode: any process holding the old
  file open keeps writing to the unlinked inode. The caller must stop
  writers first (the admission window prerequisite); the prototype
  cannot prove quiescence.
- Sidecar clearing unlinks `-wal`/`-shm` after a successful truncate
  checkpoint with no connection of ours open; another live writer
  would recreate them — again the caller's window obligation.
- The quarantine snapshot contains user content (cached responses) and
  follows the source DB's handling/retention; deleting quarantine is a
  separate operator decision, not part of this protocol.

## Evidence

- `test_phase1_l1_retirement.py` (9 tests): classify present/absent/
  corrupt/symlink; confirm gates change nothing (file-unchanged reads);
  round-trip retire→verify→idempotent→restore with unrelated table
  intact; diverged-restore refusal; uncheckpointed-WAL refusal;
  no-legacy no-op; corrupt refusal.
- The sqlite single-connect invariant suite passes over the new module
  (destination connects via `init_production_db`, journal converted
  back to DELETE).
- NOT covered: admission-gated execution against a live daemon, VM
  power-loss during DROP/VACUUM/replace, real user DBs. Gate G13/G04
  remain BLOCKED/IN PROGRESS accordingly; in-place restore of *live
  stores generally* remains the separate disabled protocol.
