# SQLite cutover planning — apply disabled

**Database cutover is not available.** `celina_pkg.db_cutover --apply` refuses
before inspecting source or destination paths, even with `--writers-stopped`.
The Python `db_migration.complete_cutover` API also refuses without touching
paths. A boolean assertion cannot establish that writers have stopped, and the
old copying batch was not crash-safe or coordinated. This is an intentional
compatibility break, not a replacement migration or recovery procedure.

The CLI still provides an **advisory plan** of direct `.db` children of explicitly
supplied directories. It reports ordinary naming and sidecar conflicts without
creating a destination. For example, with appropriately reviewed paths:

```text
python -m celina_pkg.db_cutover --source-dir /absolute/path/to/legacy-shared \
    --source-dir /absolute/path/to/other-legacy --destination-dir /absolute/path/to/new-db
```

Paths are illustrative, not authorization to inspect or migrate anyone's data.
A `--map-name /absolute/source/memory.db gear0-memory.db` option can distinguish
same-basename sources in a plan. The tool does not discover home overrides,
plugin stores, consumers, or all active sources; incomplete inputs can hide
conflicts. It does not open every database or check its integrity. A `ready`
entry can therefore be corrupt or changing, and does **not** establish that a
cutover is safe. It does not stop services, coordinate writers, switch runtime
consumers, validate all sidecars, authenticate data or provide crash durability.
Paths and files can race; reading may change filesystem access timestamps, and
JSON includes filenames and paths that may themselves be sensitive.

The runtime's existing receipt-based path-resolution mechanism remains for
compatibility with valid v1 receipts. Inspection now limits receipts to 64 KiB,
rejects duplicate keys, malformed fingerprints, symlinks and nonregular files,
and detects some changes while reading receipt, source/WAL and destination.
Oversized or malformed legacy receipts now fail closed and need manual review;
preserve them. Hashing source and WAL can still be expensive or stall on a
filesystem, and access timestamps may change. These checks do not remove
ancestor/path races, stop writers or prove a consistent snapshot. In particular,
a v1 receipt does not record the destination's contents: an earlier in-place
change to that same destination inode can still be accepted. Receipt
matching is not authentication, proof of destination content integrity or proof
that data was consistently migrated. An old receipt is not an authorization to
perform further migration. Do not delete old receipts or databases to clear a
conflict; preserve and review them.

The lower-level `db_migration.copy_sqlite_database` function remains callable
and **writes a snapshot** when invoked. It does not create a cutover receipt,
coordinate writers or provide a cross-file backup, and it is not a replacement
migration tool. Older installed binaries and direct filesystem/SQLite tools
also remain outside the disabled interfaces. Do not use them to bypass this
boundary. A reviewed ownership map, verified writer/service coordination,
WAL/SHM handling, authenticated recovery, durable multi-file publication and
crash/reboot tests are required before a new apply process can be enabled.
