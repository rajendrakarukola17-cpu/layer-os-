# Phase 1 — Gear 0 stored-vector compatibility: rebuild/rollback plan (proposed)

Status: **Option A partially implemented in code (2026-12-09, committed to
local `main` per user instruction); migration/deletion not done.**
`gear0.cache_store`/`cache_lookup` now use `l1_cache_v2` stamped with
`EMBEDDER_ID = "fallback-sha256-v1"`; the legacy unversioned `l1_cache`
table is never read or written by new code and no stored row was migrated
or deleted (`test_phase1_gear0_l1_versioning.py`, disposable DBs).
Still pending from this plan: admission-coordinated window for any real
install, operator-approved legacy-table archive/deletion, and VM
real-install evidence. Gate: G13 (also G04 data ownership).

## Problem

- `gear0.cache_store`/`cache_lookup` persist 384-dim vectors in the
  `l1_cache` table (`id, input_hash, embedding, response_json, created_at`)
  inside the L0 SQLite DB. The table has **no embedder/version column**.
- Rows written before the embed-fallback increment may have been produced
  by the ONNX path, which synthesized token IDs from Python's randomized
  `hash()` — vectors therefore differ per process and are meaningless
  across processes. Other rows may be deterministic fallback vectors.
  **The two kinds are indistinguishable in storage** (both are 384-dim
  float32 blobs; some legacy rows are JSON lists).
- New queries are always fallback vectors. Comparing them against
  ONNX-era rows yields meaningless cosines (mostly harmless misses at the
  0.92 threshold, but false hits cannot be ruled out and correctness
  cannot be claimed).
- The original input text is **not stored** (only its SHA-256), so old
  rows cannot be re-embedded from the database alone. The cached
  *responses* are also not regenerable from the DB alone.

## Options considered

### A. Quarantine + fresh versioned table (recommended)

Keep the old DB/table untouched during migration:

1. Take a consistent SQLite backup of the L0 DB via the `sqlite3.backup`
   API on a disposable copy first (never copy a live WAL file).
2. Create `l1_cache_v2` (or add the new table alongside) with
   `embedder_id TEXT NOT NULL` (e.g. `fallback-sha256-v1`), plus the
   existing columns. New writes go only to the versioned table.
   `cache_lookup` reads **only** rows whose `embedder_id` matches the
   current embedder; legacy rows are never compared.
3. Leave the legacy table in place, read-only, until the operator
   confirms the new cache is repopulating acceptably; then archive or
   delete it only with explicit approval (blobs are derived cache data,
   but deletion is still a data action requiring backup + confirmation).
4. Rollback: point reads back at the legacy table (flag/constant) — the
   legacy data was never modified, so rollback is a config/code revert,
   not a data restore.

Why recommended: no in-place mutation of user data, no mixed-version
comparisons, clean rollback, and old binaries cannot accidentally read
new-format rows as if they were legacy (see downgrade note).

### B. In-place `ALTER TABLE ... ADD COLUMN embedder_id`

Add a column defaulting to `legacy-unknown`, stamp new writes, filter
reads by version. Rejected as first choice: older installed binaries
selecting `embedding, response_json` would happily read new fallback
rows mixed with legacy rows (downgrade hazard), and a failed migration
leaves a half-migrated user table. Acceptable only with a proven
downgrade story and admission-coordinated window.

### C. Do nothing (status quo)

Leave mixed rows; accept meaningless legacy comparisons. Rejected:
silent wrong-cache-hit risk and no truthful status. Interim mitigation
already in place: all *new* writes/queries are fallback-consistent.

## Prerequisites before any implementation

1. **Writer coordination:** migration/swap must run with Celina writers
   stopped or under the admission protocol (Workstream C). A free lock
   file is not proof of quiescence. SQLite WAL/SHM sidecars must be
   handled via backup/checkpoint semantics, not file copying.
2. **Disposable-copy rehearsal:** build fixture DBs containing (a)
   legacy JSON-list rows, (b) legacy float32 rows, (c) current fallback
   rows, (d) corrupt/short blobs; prove lookup never mixes versions and
   rollback works.
3. **Operator confirmation + backup:** timestamped backup path, row
   counts before/after, and explicit approval to quarantine (and later
   delete) the legacy table. Nothing is deleted by the migration itself.
4. **Privacy/retention note:** embeddings + cached responses may contain
   user content; backups/quarantine follow the same handling as the
   source DB, with a stated retention/deletion path.

## Verification required to call it done

- Focused tests: version-filtered lookup/store; legacy rows ignored;
  JSON-blob and corrupt rows skipped safely; downgrade (old code path)
  cannot see v2 rows as legacy hits.
- Disposable-copy rehearsal log with row counts and hashes (before/after).
- Broader offline regression; then — separately — real-install evidence
  in a disposable VM before any user DB is touched (G04/G11).
- `PRODUCTION_READINESS.md` G13 evidence updated with exact DB format
  state; `PRODUCTION_FEATURE_MATRIX.md` Gear 0 row updated.

## Non-goals

- No tokenizer/ONNX re-enablement is approved by this plan; a verified
  neural embedder would be a *new* `embedder_id` requiring its own
  reference-vector validation.
- `gear0_memory`/`gear0_storage` stores are separate systems; this plan
  covers only the L1 cache vectors. Do not merge or move data between
  stores under this plan.
