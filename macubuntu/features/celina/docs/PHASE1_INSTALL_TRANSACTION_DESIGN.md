# Install transaction design — journaled publish over release generations (prototype)

**Status: prototype design + default-off module (`celina_pkg/install_coordinator.py`),
not wired to the installer, not approved for deployment.** The production
installer still uses the legacy layout and its own narrower journal
(`features/celina/install_transaction.py`, phases `venv`/`publishing` for
in-place venv/app publication). This design covers only the managed-layout
path built by the `release_prepare`/`release_switch` prototypes. Gate: G03.

## Protocol

A publish transaction journals each phase transition to
`<root>/transactions/<txid>.json` (checksummed, atomic replace, best-effort
directory fsync) around the one atomic operation that matters — the
`current` symlink flip inside `release_switch.activate` (itself under the
install lock, retaining both generations):

1. **prepared** — journal created after validating the candidate generation
   (`release_switch._release`: READY marker, layout, no `.PREPARING`) and
   recording the previous pointer target.
2. **publishing** — journal rewritten, then `activate(name)` flips the
   pointer atomically (single relative symlink replace + directory sync;
   a sync failure there raises `SwitchDurabilityUncertain` and leaves the
   journal in `publishing` for classification, never an auto-retry).
3. **committed** — after re-resolving the pointer and re-validating the
   generation, journal rewritten as `committed`. This is the commit point:
   an operator decision that the flipped generation was verified.

Crash hooks (`after_journal`, `after_journal_publishing`, `after_pointer`,
`before_commit`) exist only as a fault-injection seam for tests.

## Crash matrix (what `recover` reports; recover itself is read-only)

| Crash point | Pointer | Journal | `recover` status | Recovery action |
|---|---|---|---|---|
| Before journal | unchanged | none | `no-transaction` | Nothing happened; retry with a new txid |
| After `prepared` | unchanged | prepared | `prepared-not-published` | Discard or publish later |
| After `publishing`, before flip | unchanged | publishing | `aborted-not-flipped` | Safe to discard generation; old current intact |
| After data snapshot (before journal) | unchanged | none (snapshot residue only) | `no-transaction` | Retained snapshot dir for review; nothing else happened |
| After units applied, before flip | unchanged | publishing + `units_applied` | `aborted-units-applied` | `rollback` restores unit backups (deleting newly-added files), then concludes rolled-back |
| After flip, units restored mid-rollback | new generation | publishing + restored | `rollback-interrupted` | Re-run `rollback` to flip the pointer back |
| After flip, before commit | new generation | publishing | `needs-verify` | Verify then `commit_verify`, or `rollback` to previous |
| After commit | new generation | committed | `committed` | Forward-fix only; rollback refused |
| Any phase, other boot | any | boot mismatch | `different-boot` | Fail-closed report; no automatic action (legacy journal has the same rule) |
| Journal torn/tampered | any | invalid checksum | — (raises) | Manual review; never guess from a corrupt journal |

`rollback` is allowed only from `publishing` with the pointer at the
published generation: it flips back via `activate(previous)` (or unlinks
`current` for a first install) and journals `rolled_back`. After commit,
rollback is refused by design — pointer rollback cannot undo data/schema
effects a running new generation may have produced.

## Ordering with admission (production wiring, not yet implemented)

Intended sequence once wired: admission close + drain verified →
`maintenance_exclusion` (install lock then writer lease, atomically
acquired) → journal `prepared`/`publishing` → pointer flip → verify →
`committed` → release locks while admission stays closed → designated
restart (restart tokens) → verified reopen. The prototype currently
assumes a single controller for journal transitions (activate's internal
install lock serializes only the flip itself); serializing the whole
publish under admission is wiring work, as is root reconciliation
(gate root == installer root, already enforceable in the xproc gate).

## Unit publication (prototype extension, 2026-12-09)

`publish(..., units_source=..., units_dir=...)` optionally journals
unit files into the same transaction: at prepare time each staged
regular `*.service`/`*.timer`/`*.socket` file is hash-recorded and the
current live contents are backed up under
`transactions/<txid>.units-backup/` (symlinked live units refused).
During publishing all staged hashes are re-verified before any live
file is touched (mutation since journaling aborts cleanly), units are
applied via per-file atomic replace, and `units_applied` is journaled
before the `after_units` crash point — after the pointer flip the
live hashes are verified again before commit, and `commit_verify`
rechecks them. `recover` reports `units_state`
(absent/not-applied/applied/diverged/restored) alongside the pointer
status (`aborted-units-applied` when units landed but the flip did
not). `rollback` restores backups (deleting files that did not exist
before) before flipping the pointer back, and can conclude a
units-only abort without a pointer flip. No service is
started/stopped/reloaded by this prototype; timing vs. service
lifecycle is wiring work.

## Data snapshots (prototype extension, 2026-12-09)

`publish(..., data_dir=..., data_databases=[...])` optionally snapshots
listed SQLite databases at prepare time using the WAL-safe online
backup API (read-only source connection, bounded busy retries — the
same pattern as `gear0_storage._snapshot_db`, never a live file copy)
into `transactions/<txid>.data-snapshot/`, recording per-database
SHA-256 hashes in the journal. A crash hook point `after_data_snapshot`
sits between snapshotting and the first journal write, so a crash
there leaves only a retained snapshot directory (no journal, pointer
untouched) for manual review. Snapshots are re-verified (hash +
`PRAGMA integrity_check`) before commit in both `publish` and
`commit_verify`; tampering blocks commit. `recover` reports
`data_state` (absent/snapshotted/snapshot-diverged/snapshot-corrupt).
Snapshots are **evidence/backup only**: rollback never restores them
and no live database is modified by snapshotting — real restore and
migration remain disabled fail-closed protocols (G04), and any future
restore must be a separately reviewed, admission-coordinated action.

## Gate serialization (prototype, 2026-12-09)

`publish`/`rollback`/`commit_verify` accept `gate=` + `controller_id=`
(a `SharedAdmissionGate` rooted at the publish root; mismatch is refused
before any journal write). With a gate, every journal transition and the
pointer flip run inside `maintenance_exclusion` — the flip via
`release_switch._activate_locked` because the install lock is already
held — so journal writes are serialized under the real install+writer
flocks and a second publisher fails fast (`OSError` on the nonblocking
install flock) instead of interleaving journals, leaving no journal
behind. `recover` stays read-only and ungated so crash classification
works from any process. Remaining: units/services/data/schema remain
outside the transaction, legacy-layout migration is separate, and the
gate must be enrolled by the real installer/controller (production
wiring approval) before this serialization means anything in production.

## End-to-end rehearsal (prototype, 2026-12-09)

`test_full_rehearsal_admission_publish_restart_reopen` exercises the
whole chain on disposable fixtures with real subprocesses: participant
enrolls/admits in a child process → controller closes admission →
child drains → gate-serialized publish (units + data snapshot,
committed) → restart tokens issued → restarted service consumes its
token in its own process (the second designated service never restarts;
its token is controller-revoked) → verified reopen → ordinary admission
works again. This is a protocol rehearsal only: no real service is
stopped/restarted, no production path is wired, and VM/power-loss
validation remains required.

## Kill-matrix (prototype, 2026-12-09)

Real subprocesses are SIGKILLed at each rehearsal stage and the
reachable state must fail closed with a defined recovery:
participant killed during drain (leaked token keeps exclusion denied
until controller `prune_stale`, then publish proceeds); publisher
killed inside the gate at `after_units` (locks die with it, gate stays
EXCLUSION, journal classifies `aborted-units-applied`, rollback under
the gate restores units, verified reopen works); restart consumer
killed *before* consuming (token stays outstanding, reopen blocked,
real consumer then succeeds). All covered in
`test_phase1_install_coordinator_prototype.py` kill-matrix tests.

## Legacy migration (planning prototype, cutover disabled)

`inspect_legacy_layout` classifies a root read-only
(legacy-only / legacy-partial / managed-only / mixed / neither, with
app/venv dev+inode identities) and `plan_legacy_migration` returns the
step plan for a `legacy-only` root — snapshot legacy app/data, prepare
a managed generation with a freshly built venv (the legacy venv is
never copied across layouts), stage units, publish under admission,
verify via the launcher, retire legacy trees last. The cutover step
itself (moving legacy `app`/`venv` aside so the pointer flip is
allowed) is **hard-disabled**: `execute_cutover=True` always refuses.
The preserved refusal is proven by rehearsal: publishing into a
legacy-present root fails in `activate` exactly as before, the journal
classifies `aborted-not-flipped`, and the legacy tree is byte-untouched.
A real migration needs that retirement step designed and approved as
its own protocol (identity checks, operator confirmation, rollback of
the retirement itself); mixed layouts are reported, never repaired.
**Update (2026-12-09):** the retirement step is now prototyped behind
an explicit `enable_cutover=True` opt-in (default refuses):
`execute_legacy_migration` runs inside one `maintenance_exclusion` —
identity-verified move of legacy `app`/`venv` to
`.retired-legacy/<txid>/` under its own checksummed journal
(`prepared→retired→restored`), then the gate-serialized publish; on
publish failure the pointer is rolled back and the legacy layout
restored (original identities re-verified) before the failure
propagates, and cleanup failures are chained loudly.
`recover_legacy_retirement` classifies retired/partial/restored/
identity-mismatch states read-only for crash-after-retire recovery.
Exercised only on disposable fixtures; production enablement still
requires the approvals and VM validation above.

## Explicit non-goals / limits

- Services, timers as *schedules*, model downloads, and **data
  mutation/restore** are not part of this transaction (unit *files* and
  data *snapshots* are covered by the extensions above; nothing
  starts/stops/reloads services and rollback never restores data). A
  generation flip does not migrate or roll back data; schema/data
  compatibility and backup/restore (G04) are separate protocols.
- The legacy in-place installer journal is a different record in a
  different place (`<root>/.install-transaction.json`); the two journals
  must never be merged or confused during a future migration.
- Power-loss durability beyond `release_switch`'s existing directory-sync
  reporting is not claimed; torn journals fail closed to manual review.
- No legacy-layout adoption: `activate` still refuses existing
  `app`/`venv` beside a managed pointer.

Tests: `test_phase1_install_coordinator_prototype.py` (happy path, crash
at journal/pointer/commit boundaries, rollback rules, other-boot refusal,
real subprocess `os._exit` after the flip, missing-generation refusal).
