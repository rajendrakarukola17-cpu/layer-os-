# Phase 1: selected Celina storage ownership and recovery gaps

This is a **partial, source-level map** of the current local implementation. It does not discover a user's files, prove a module is active, enumerate every constructor-provided path, or authorize migration. Do not merge, rename, delete or overwrite stores based on matching basenames. File paths below describe defaults; explicit caller paths and environment overrides must be preserved.

## Root vocabulary

- `H`: `Path.home()` of the executing process.
- `T`: the home selected in `celina_pkg/config.py`: nonempty `TARGET_HOME`, otherwise the resolved `SUDO_USER` home when valid, otherwise `H`.
- `C`: `T/.local/share/celina`, `config.BASE_DIR` and `SHARED_STORAGE_DIR`.
- `G`: `CELINA_STORAGE_DIR` **if set**, otherwise `H/.celina/storage`; `gear0_storage.SHARED_DIR` is `G/shared`. `Path` does not automatically expand `~` in that environment variable. A relative/empty override has relative-path semantics and needs operator review.
- `L`: `H/.celina/storage/shared`. Most Gear 0 modules listed below hardcode `L`; they do **not** currently follow `CELINA_STORAGE_DIR` or `TARGET_HOME`. This mismatch is a blocker, not a recommended target layout.
- `D`: `XDG_DATA_HOME` if present, otherwise `H/.local/share`. The specific modules below construct `Path` directly from the environment: an empty or relative override is not automatically converted into `T` or an absolute path.

`H` and `T` can differ, and overrides can point anywhere. Lexically distinct paths can also refer to the same file via symlinks or mounts. No equality or inequality of existing files is assumed.

## Selected SQLite stores and path ownership

| Store / source owner | Default path or path rule | Explicit override / notes |
|---|---|---|
| Core `MemoryDB` (`memory.py`, `config.DB_PATH`) | `C/memory.db` | `MemoryDB(db_path=...)` is explicitly supported. Some consumers construct `C/memory.db` directly (`autonomy/engine.py`); MCP server accepts its own root. |
| Gear 0 checkpoint's `memory.db` | `G/shared/memory.db` | Separate checkpoint candidate, **not** proven to have an active reader/writer from this inspection. It may be a different DB from core memory. Preserve both and investigate their consumers before assigning distinct migration targets. |
| Gear 0 semantic memory (`gear0_memory.py`) | `L/semantic_memory.db` | No path override in this module. New tagged embeddings skip legacy untagged vectors; no automatic reindex. |
| Gear 0 context (`gear0_context.py`) | `L/context.db` | No path override in this module. |
| Gear 0 shared backend (`gear0_storage.py`) | `G/shared/celina_shared.db` | `CELINA_STORAGE_DIR` controls `G`, not the other hardcoded `L` modules. |
| Gear 0 contacts, graph, ledger, lists, routines (`gear0_contacts.py`, `gear0_graph.py`, `gear0_ledger.py`, `gear0_lists.py`, `gear0_routines.py`) | `L/contacts.db`, `graph.db`, `gear0_ledger.db`, `lists.db`, `routines.db`, respectively | These modules do not currently use `CELINA_STORAGE_DIR`. |
| Gear 0 assistant (`gear0_brain.py`) | `L/assistant.db` | Source exists, but the prior inventory reports it is not dispatched; do not assume active use. |
| Habit plugin (`plugins/habit_engine.py`) | `L/habits.db` | `CELINA_HABIT_DB` overrides the complete path, including relative/empty values. |
| Self-heal plugin (`plugins/self_heal.py`) | `L/self_heal.db` | `CELINA_SELFHEAL_DB` overrides the complete path. Separate `self_heal.py` also references `H/.local/share/celina/self_heal.db`; do not conflate them. |
| Core cache (`cache.py`) | `C/cache.db` | Constructor can receive an explicit DB path. |
| AST graph (`memory_tiers.py`) | `C/ast_graph.db` for `AstGraphRagStore` | Explicit constructor path is supported; higher-level objects can supply a different root. |
| Bi-temporal KG (`bitemporal_kg.py`) | `H/.local/share/celina/celina.db` | An explicit `db_path` is supported. `H` can differ from `T`. |
| Spotlight (`spotlight_index.py`) | `C/spotlight_index.db` | Constructor `db_path` override. The fixed export list includes the default basename only. |
| Task graph (`planner/task_graph.py`) | No constructor default; several callers explicitly use `C/tasks.db` | Other callers can supply a different path; `tasks.db` in export covers only the selected `C`-relative path. |
| Trace store (`telemetry.DurableTraceStore`) | `C/traces.db` | Constructor `db_path` override; separate from the request log below. |
| Priority graph (`memory_tiers.PriorityGraphIndex`) | `C/priority_kg.db` | Constructor `db_path` override; `FourTierMemory` can supply a different root. |
| Knowledge graph promoter (`kg_promoter.py`) | `C/kg.db` | Constructor `db_path` override; distinct from priority and bi-temporal graphs. |
| Finder tags (`macos_glue.FinderTagStore`) | `C/finder_tags.db` | Constructor `db_path` override; not in the fixed state-export DB list. |
| MCP guard (`security/mcp_guard.py`) | `H/.local/share/celina/mcp_guard.db` | Nonempty constructor `db_path` override; default is not target-home-aware or in the fixed state-export DB list. |
| Exact cache (`l0_cache.py`) | `D/celina/cache/l0_exact.db` | Selected APIs accept `db_path`; not covered by the fixed export DB-name list. |
| Request log (`telemetry.py`) | `D/celina/telemetry/request_log.db` | Separate from `C/traces.db`; not in the fixed export DB-name list. |
| Event stream (`events.py`, JSONL, not SQLite) | `D/celina/events.jsonl` | `CELINA_EVENTS_FILE` overrides the complete path and expands `~`; not in the selected export list. |

Additional stores include task, trace, other knowledge graph, spotlight, event, plugin and caller-supplied databases. Third-party Evolution/Firefox paths accessed by `app_intents.py` and user-supplied data-oracle databases are not automatically Celina-owned migration candidates. See the broader static lead inventory in `Work_Notes/phase1-db-source-inventory.csv` and inspect actual call sites before deciding ownership.

## Existing snapshot / recovery coverage

- `gear0_storage.create_checkpoint` snapshots a fixed selected list under `G/shared` (including `G/shared/memory.db`), plus selected state files. It does not snapshot the hardcoded `L/context.db` or `L/semantic_memory.db`. If `G/shared != L`, it may omit active Gear 0 or plugin stores. Plugin-specific override paths are not automatically included. It is not a synchronized cross-database backup.
- `state_ops.export_state` has its own fixed DB-name list under its supplied `base_dir` or `C`. That list includes the core `memory.db` and `ast_graph.db`, but does not establish coverage of overrides, `L`, `G`, or all other databases. Selected non-DB files are copied to private staging before hashing and archiving, with ordinary change detection while copying; this consumes temporary space but does not coordinate files or protect against adversarial races. It rejects archive and digest destinations in the data tree (except its ordinary `backups/` directory) or configuration tree to reduce accidental source overwrites. This is not protection for arbitrary paths outside those trees or against concurrent path changes. A busy SQLite snapshot may fail after the progress deadline. A persistent `.celina-export.lock` in the output directory serializes cooperating exporters there; another export fails immediately if the lock is busy. Do not remove the lock while an export may be running. This does not coordinate non-cooperating processes, source writers, or directory replacement. The archive and digest are published separately and can mismatch if digest publication fails or on interruption; the caller receives an error for ordinary failures. The archive's self-contained hashes do not authenticate its source.
- `backup_validation.py` (evidence only): WAL-safe snapshots of any inventoried store can be taken (read-only source, existing destinations refused) and validated by SHA-256, `PRAGMA integrity_check`, and probe row counts; byte corruption and truncation are detected. `build_signed_manifest`/`verify_signed_manifest` additionally HMAC-sign the validation record (store, hash, integrity, probe rows) with a caller-held key file (16–1024 bytes, group/world-readable keys refused on POSIX, key never stored with the snapshot): tampering with snapshot *or* manifest, or verifying under the wrong key, fails closed. A valid signature proves who signed, not that a snapshot is safe to restore. `restore_snapshot_to_sandbox` rehearses restorability by copying a *verified* snapshot into a separate sandbox directory (existing destinations refused, restored copy re-validated by hash/integrity/probe rows, live store byte-untouched) — it never applies over a live store. Applying a validated snapshot in place remains the disabled protocol below. Multi-store sets (`build_snapshot_set`/`verify_snapshot_set`) sign per-store manifests plus declared cross-store probe references: build refuses referentially inconsistent sets, and verification re-checks every link against current snapshot files, so a validly-signed but drifted combination (e.g. traces newer than tasks) fails closed. This detects drift; it does not create coordinated point-in-time snapshots across stores. `restore_snapshot_set_to_sandbox` rehearses restoring a verified set into a separate sandbox (all destinations pre-checked absent, per-file re-validation, links re-checked on restored copies, originals untouched) — still no in-place restore. `capture_snapshot_set` ties capture to the admission gate: live databases are snapshotted and signed only inside `maintenance_exclusion` (real install+writer flocks held), so cooperating writers are refused during capture — but non-cooperating writers are unaffected, so capture is still not atomic point-in-time across stores unless every writer is enrolled and drained. Proven by fault injection: a gate-ignoring writer subprocess mutating traces between per-store snapshots during capture succeeds unblocked, and the signed-set build then refuses the torn combination (link check) instead of signing it.
- Both `gear0_storage.restore_checkpoint` and `state_ops.import_state` apply are deliberately disabled pending a coordinated safe restore. `state_ops.import_state(..., dry_run=True)` inspects an archive using temporary storage and does not write destinations. Inspection rejects duplicate paths and has fixed member count, extracted-byte, manifest and digest-sidecar limits documented in the README; large exports may exceed them. Those checks do not authenticate archives or fully bound archive-parser/OS resources.
- The `db_cutover` CLI apply and `db_migration.complete_cutover` are disabled; the read-only plan is advisory and does not establish integrity or quiescence. Valid v1 receipts remain accepted by the separate path gate for compatibility, not as authenticated proof; receipt inspection is capped at 64 KiB and rejects malformed or changing files, while source hashing itself is not bounded. The raw `copy_sqlite_database` helper still writes, and older binaries/direct tools can bypass this boundary. See `docs/db-cutover.md`.
- The Gear 0 initialization lock covers cooperating initializers only; it does **not** establish that database writers have stopped. Other recovery tools or older installed binaries may still mutate data.

## Machine-checked coverage (2026-12-09)

`tests/test_phase1_storage_inventory.py` enforces this section: every
`celina_pkg` module matching a DB signal (`sqlite3.connect` /
`init_production_db`) must be named here, and every `.db` filename
literal in `gear0_storage.py`, `state_ops.py`, `config.py`, `gear0.py`,
or `memory.py` must appear here. Modules not in the table above:

| Store / source owner | Default path or path rule | Explicit override / notes |
|---|---|---|
| L1 semantic cache (`gear0.py`) | Same DB file as L0 exact cache (`D/celina/cache/l0_exact.db` by default); versioned `l1_cache_v2` rows filtered by `EMBEDDER_ID`, legacy unversioned rows ignored (see `PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md`) | `db_path` argument on store/lookup APIs |
| Cutover engine (`db_migration.py`) | No default store; caller-supplied source/destination paths only | Apply remains disabled; see `docs/db-cutover.md` |
| Install coordinator snapshots (`install_coordinator.py`) | No live store of its own; reads caller-listed DBs under a caller-supplied data dir (read-only WAL-safe backup) into `transactions/<txid>.data-snapshot/` | Snapshot copies are transaction evidence, never auto-restored |
| Backup validation harness (`backup_validation.py`) | No live store of its own; snapshots any caller-supplied DB read-only via the online backup API and validates hash + `integrity_check` + probe rows | Evidence only: no restore path exists in this module; existing destinations and symlinked sources are refused |
| Legacy L1 retirement (`l1_retirement.py`) | No live store of its own; caller-supplied L0 DB path only (read-only classify; confirmed retire drops legacy `l1_cache` transactionally after a WAL-safe quarantine snapshot) | Experimental/unwired; quarantine snapshots are evidence, restore refuses on diverged v2 counts (see `PHASE1_L1_RETIREMENT.md`) |
| Graph store (`graph_store.py`) | Caller-supplied `db_path` required; no default literal in source | Root is whatever the caller passes — trace callers before cutover |
| Island UI (`island_ui.py`) | No own DB; uses the router's `MemoryDB` (`C/memory.db`) plus `C/live_os_events.json` | — |
| Finder tags (`macos_glue.py`) | `C/finder_tags.db` (table above) | Constructor `db_path` override |
| Data oracle (`plugins/data_oracle.py`) | Caller-supplied third-party SQLite databases, read-only by default | Not Celina-owned stores; do not migrate as Celina state |
| Self model (`self_model.py`) | Defaults to `config.DB_PATH` (`C/memory.db`, the shared core store) | `db_path` constructor argument |
| Self-improve L4 store (`selfimprove/l4/store.py`) | Caller-supplied `db_path` required | — |
| Approval spend ledger (`selfimprove/wiring/_token_store.py`) | `<directory>/approval-spends.sqlite3` | Directory is caller/config supplied; security-sensitive ledger, trace before any move |
| Production DB helper (`sqlite_utils.py`) | No own store; `init_production_db(path)` opens the caller-supplied target | The path each caller passes decides ownership |
| State export (`state_ops.py`) | Fixed DB list under supplied `base_dir` (default `C`): `memory.db`, `cache.db`, `spotlight_index.db`, `kg.db`, `tasks.db`, `traces.db`, `working_memory.db`, `ast_rag.db` (legacy retain), `ast_graph.db`, `priority_kg.db` | Output must avoid the source tree except `backups/` (see coverage above) |
| Token speed cache (`token_speed.py`) | `H/.local/share/celina/token_cache/cache.db` (`TOKEN_CACHE_DIR`, `Path.home()`-based) via `init_production_db` | **Distinct file** from `C/cache.db` even when `H == T` (different subdirectory); constructor `cache_dir` override supported — do not conflate the two cache.db stores |
| IoT checkpoint orphan (`iot.db`) | Checkpoint candidate `G/shared/iot.db`; **no current module opens it** — `gear0_iot.py` is JSON-config based (`~/.config/celina/gear0_iot_devices.json`, via `Path.home()`) with MQTT/HTTP subprocess commands and no SQLite. An old plan (`tools/P0_SAFETY_FIXES.md`) sketched `~/.celina/iot.db` but it was never implemented | Checkpoint copies it if present in `G/shared`; do not invent a live consumer — if a future IoT DB is introduced, inventory it then |

Checkpoint DB list (`gear0_storage._CHECKPOINT_DB_FILES`, all under
`G/shared`): `celina_shared.db`, `habits.db`, `self_heal.db`,
`gear0_ledger.db`, `memory.db`, `contacts.db`, `graph.db`, `lists.db`,
`routines.db`, `iot.db`, `assistant.db`. This fixed list — not operator
choice — decides checkpoint coverage; anything outside it (overrides,
`L`/`D`/`H` roots, `approval-spends.sqlite3`) is absent unless listed
in the table above as covered by another mechanism.

## Required before cutover

1. Review actual active consumers and paths for a representative installation, with the operator's permission. Include services, other versions, dynamically supplied paths, symlinks, aliases and mount boundaries.
2. Assign the two potential `memory.db` stores distinct destination identities and preserve their respective consumers. Do not infer equality or merge content. Preserve explicit overrides.
3. Design writer/service coordination, WAL/SHM handling, validation, durable multi-file publication and rollback before enabling any restore or changing default paths.
4. Test on disposable copies including both memory stores, conflicting roots, overrides, concurrent writers, corrupted inputs, interrupted publication and downgrade. Only then plan a separately reviewed real-data cutover.

`tests/test_phase1_storage_paths.py` exercises separate temporary core and Gear 0 checkpoint memory paths and several explicit overrides. Passing fixtures are not proof of complete ownership or live recovery readiness.
