"""EXPERIMENTAL journaled install-publish coordinator — not wired in.

Layers a transaction journal over the existing release primitives
(``release_prepare`` builds generations, ``release_switch.activate``
flips the ``current`` pointer under the install lock) so a publish can
be interrupted at any point and later classified/recovered:

    prepared ──► publishing ──► committed
                      │
                      └──► rolled_back (only before commit)

Journal records live in ``<root>/transactions/<txid>.json``
(checksummed, atomic replace). ``recover`` is read-only classification;
``rollback`` flips the pointer back only from ``publishing``;
``commit_verify`` marks ``committed`` after re-validating the pointed
generation. After commit there is no rollback here (forward-fix only).

Explicit limitations (do not mistake this for a transactional installer):
- Without a gate, a single-controller assumption applies: journal
  transitions are not flock-serialized (``activate`` serializes only
  the flip). With ``gate=`` + ``controller_id`` (a
  ``SharedAdmissionGate`` rooted at the same directory), publish /
  rollback / commit_verify run inside ``maintenance_exclusion`` —
  journal writes and the flip (via ``_activate_locked``) are serialized
  under the real install+writer flocks, and a second publisher fails
  fast instead of interleaving journals. ``recover`` stays read-only
  and ungated by design (classification must work after a crash).
- Directory fsync is best-effort; power-loss durability of the journal
  or pointer beyond what ``release_switch`` already guarantees is not
  claimed. Pointer-vs-journal ordering races on power loss can leave
  states this prototype classifies as needs-verify — by design.
- Rolling the pointer back does not roll back data the new generation
  may have written after activation (schema/data migration is a
  separate protocol). Commit is an operator decision point.
- Generations must already be prepared and READY (via
  ``release_prepare``); this module never builds, migrates legacy
  layouts, or touches services. ``activate`` still refuses legacy
  ``app``/``venv`` coexistence.
- Optional unit publication covers only regular ``*.service`` /
  ``*.timer`` / ``*.socket`` files in a flat staged directory applied
  to a caller-supplied live units directory: previous contents are
  backed up under ``transactions/<txid>.units-backup/`` at prepare
  time, staged hashes are re-verified before applying, symlinked live
  units are refused, and no service is started/stopped/reloaded —
  activation timing vs. the pointer flip is the caller's wiring.
- Optional data snapshots are evidence, not restore: listed databases
  are copied with the WAL-safe online backup API into
  ``transactions/<txid>.data-snapshot/`` at prepare time and verified
  (hash + integrity_check) at commit, but rollback never restores
  them and no live database is modified by snapshotting. Real
  restore/migration remains disabled by design (G04).
- ``crash_hook`` is a test fault-injection seam, not a runtime feature.

Nothing in production imports this module.
"""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import closing, nullcontext
import re
import sqlite3
import tempfile
import time
from pathlib import Path

from . import release_switch
from .sqlite_utils import init_production_db

_FORMAT = "celina.install-tx.prototype.v1"
_PHASES = {"prepared", "publishing", "committed", "rolled_back"}
_TXID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")


class InstallTxError(RuntimeError):
    """Transaction journal or protocol refusal (fail closed)."""


def _checksum(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(canonical).hexdigest()


def _sync_dir(path: Path) -> None:
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass  # best-effort on platforms without directory fsync


def _write_journal(root: Path, record: dict) -> dict:
    payload = {k: v for k, v in record.items() if k != "checksum"}
    payload["format"] = _FORMAT
    payload["updated_at"] = time.time()
    payload["checksum"] = _checksum(payload)
    tx_dir = root / "transactions"
    tx_dir.mkdir(parents=True, exist_ok=True)
    target = tx_dir / f"{record['txid']}.json"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{record['txid']}.", suffix=".tmp", dir=tx_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, target)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
    _sync_dir(tx_dir)
    return payload


_UNIT_NAME = re.compile(r"[A-Za-z0-9@._-]+\.(service|timer|socket)\Z")
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validated_staged_units(units_source: Path) -> list[Path]:
    src = Path(units_source)
    if src.is_symlink() or not src.is_dir():
        raise InstallTxError(f"staged units source must be a non-symlink directory: {src}")
    staged: list[Path] = []
    for entry in sorted(src.iterdir()):
        if entry.is_symlink() or not entry.is_file():
            raise InstallTxError(f"staged unit is not a regular file: {entry.name}")
        if not _UNIT_NAME.fullmatch(entry.name):
            raise InstallTxError(f"staged unit has invalid unit name: {entry.name}")
        staged.append(entry)
    return staged


def _snapshot_live_units(root: Path, txid: str, units_dir: Path, staged: list[Path]) -> list[dict]:
    """Record staged hashes and back up current live unit contents."""
    backup_dir = root / "transactions" / f"{txid}.units-backup"
    meta: list[dict] = []
    for staged_path in staged:
        live_path = units_dir / staged_path.name
        existed = os.path.lexists(live_path)
        backup_sha = None
        if existed:
            if live_path.is_symlink() or not live_path.is_file():
                raise InstallTxError(
                    f"live unit is not a regular non-symlink file: {staged_path.name}"
                )
            backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            data = live_path.read_bytes()
            backup_sha = hashlib.sha256(data).hexdigest()
            (backup_dir / staged_path.name).write_bytes(data)
        meta.append(
            {
                "name": staged_path.name,
                "staged_sha256": _sha256_file(staged_path),
                "existed_before": existed,
                "backup_sha256": backup_sha,
            }
        )
    return meta


def _write_live_unit(units_dir: Path, name: str, data: bytes) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{name}.", suffix=".tmp", dir=units_dir)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, units_dir / name)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass


def _apply_units(units_dir: Path, staged_by_name: dict[str, Path], meta: list[dict]) -> None:
    # Re-verify every staged hash before touching any live file.
    for entry in meta:
        actual = _sha256_file(staged_by_name[entry["name"]])
        if actual != entry["staged_sha256"]:
            raise InstallTxError(f"staged unit changed since journal: {entry['name']}")
    for entry in meta:
        _write_live_unit(units_dir, entry["name"], staged_by_name[entry["name"]].read_bytes())
    _sync_dir(units_dir)


def _restore_units(root: Path, txid: str, units_dir: Path, meta: list[dict]) -> None:
    backup_dir = root / "transactions" / f"{txid}.units-backup"
    for entry in meta:
        live_path = units_dir / entry["name"]
        if entry["existed_before"]:
            backup_path = backup_dir / entry["name"]
            if not backup_path.is_file() or _sha256_file(backup_path) != entry["backup_sha256"]:
                raise InstallTxError(f"unit backup missing or changed: {entry['name']}")
            _write_live_unit(units_dir, entry["name"], backup_path.read_bytes())
        elif os.path.lexists(live_path):
            if live_path.is_symlink() or not live_path.is_file():
                raise InstallTxError(f"live unit is not a regular file: {entry['name']}")
            live_path.unlink()
    _sync_dir(units_dir)


_DB_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.db\Z")


def _wal_safe_backup(src: Path, dest: Path) -> None:
    """Online SQLite backup via the backup API (same bounded pattern as
    gear0_storage._snapshot_db); never copies a live WAL file directly."""
    deadline = time.monotonic() + 10.0

    def progress(_status: int, _remaining: int, _total: int) -> None:
        if time.monotonic() > deadline:
            raise TimeoutError(f"SQLite snapshot timed out for {src.name}")

    with closing(
        sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.05)
    ) as src_conn:
        # Destination via the shared helper; convert back to DELETE so the
        # evidence snapshot is a single rollback-journal file (no sidecars).
        with closing(init_production_db(dest, timeout=0.05)) as dst_conn:
            src_conn.backup(dst_conn, pages=128, progress=progress, sleep=0.05)
            dst_conn.execute("PRAGMA journal_mode=DELETE;")


def _snapshot_data(root: Path, txid: str, data_dir: Path, names: list[str]) -> list[dict]:
    """Snapshot listed databases into transactions/<txid>.data-snapshot/."""
    src_dir = Path(data_dir)
    if src_dir.is_symlink() or not src_dir.is_dir():
        raise InstallTxError(f"data source must be a non-symlink directory: {src_dir}")
    if len(set(names)) != len(names):
        raise InstallTxError("duplicate database in snapshot list")
    snap_dir = root / "transactions" / f"{txid}.data-snapshot"
    meta: list[dict] = []
    for name in names:
        if not _DB_NAME.fullmatch(name):
            raise InstallTxError(f"invalid data database name: {name!r}")
        src = src_dir / name
        if src.is_symlink() or not src.is_file():
            raise InstallTxError(f"listed data database missing or unsafe: {name}")
        snap_dir.mkdir(parents=True, exist_ok=True)
        dest = snap_dir / name
        try:
            _wal_safe_backup(src, dest)
        except (OSError, sqlite3.Error, TimeoutError) as exc:
            raise InstallTxError(f"data snapshot failed for {name}: {exc}") from exc
        meta.append({"name": name, "sha256": _sha256_file(dest)})
    return meta


def _verify_data_snapshot(root: Path, txid: str, meta: list[dict]) -> str:
    """Classify snapshot integrity: snapshotted/diverged/corrupt."""
    snap_dir = root / "transactions" / f"{txid}.data-snapshot"
    for entry in meta:
        path = snap_dir / entry["name"]
        if path.is_symlink() or not path.is_file() or _sha256_file(path) != entry["sha256"]:
            return "snapshot-diverged"
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
                rows = conn.execute("PRAGMA integrity_check").fetchall()
        except sqlite3.Error:
            return "snapshot-corrupt"
        if rows != [("ok",)]:
            return "snapshot-corrupt"
    return "snapshotted"


def _live_units_match(units_dir: Path, meta: list[dict]) -> bool:
    for entry in meta:
        live_path = units_dir / entry["name"]
        if live_path.is_symlink() or not live_path.is_file():
            return False
        if _sha256_file(live_path) != entry["staged_sha256"]:
            return False
    return True


def _validate(payload: object) -> dict:
    if not isinstance(payload, dict) or payload.get("format") != _FORMAT:
        raise InstallTxError("transaction journal has wrong format")
    checksum = payload.get("checksum")
    body = {k: v for k, v in payload.items() if k != "checksum"}
    if not isinstance(checksum, str) or _checksum(body) != checksum:
        raise InstallTxError("transaction journal checksum mismatch (torn or tampered)")
    txid = payload.get("txid")
    generation = payload.get("generation")
    phase = payload.get("phase")
    boot_id = payload.get("boot_id")
    previous = payload.get("previous")
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError("transaction journal has invalid txid")
    if not (isinstance(generation, str) and _ID.fullmatch(generation)):
        raise InstallTxError("transaction journal has invalid generation")
    if phase not in _PHASES:
        raise InstallTxError(f"transaction journal has unknown phase {phase!r}")
    if not isinstance(boot_id, str) or not boot_id:
        raise InstallTxError("transaction journal has invalid boot_id")
    if previous is not None and not (isinstance(previous, str) and _ID.fullmatch(previous)):
        raise InstallTxError("transaction journal has invalid previous")
    # Units fields are optional for backward compatibility with journals
    # written before unit publication existed (filled after checksum).
    units = payload.get("units", [])
    if not isinstance(units, list):
        raise InstallTxError("transaction journal units malformed")
    for entry in units:
        valid_entry = (
            isinstance(entry, dict)
            and isinstance(entry.get("name"), str)
            and _UNIT_NAME.fullmatch(entry["name"])
            and isinstance(entry.get("staged_sha256"), str)
            and _HEX64.fullmatch(entry["staged_sha256"])
            and isinstance(entry.get("existed_before"), bool)
            and (
                entry.get("backup_sha256") is None
                or (
                    isinstance(entry.get("backup_sha256"), str)
                    and _HEX64.fullmatch(entry["backup_sha256"])
                )
            )
        )
        if not valid_entry:
            raise InstallTxError("transaction journal unit entry malformed")
    for flag in ("units_applied", "units_restored"):
        if flag in payload and not isinstance(payload[flag], bool):
            raise InstallTxError(f"transaction journal {flag} malformed")
    payload.setdefault("units", [])
    payload.setdefault("units_applied", False)
    payload.setdefault("units_restored", False)
    data = payload.get("data", [])
    if not isinstance(data, list):
        raise InstallTxError("transaction journal data malformed")
    for entry in data:
        valid_entry = (
            isinstance(entry, dict)
            and isinstance(entry.get("name"), str)
            and _DB_NAME.fullmatch(entry["name"])
            and isinstance(entry.get("sha256"), str)
            and _HEX64.fullmatch(entry["sha256"])
        )
        if not valid_entry:
            raise InstallTxError("transaction journal data entry malformed")
    if payload.get("data_dir") is not None and not isinstance(payload.get("data_dir"), str):
        raise InstallTxError("transaction journal data_dir malformed")
    payload.setdefault("data", [])
    payload.setdefault("data_dir", None)
    return payload


def _read_journal(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InstallTxError(f"unreadable transaction journal {path.name}: {exc}") from exc
    return _validate(payload)


def _latest_journal(root: Path, generation: str) -> dict | None:
    tx_dir = root / "transactions"
    if not tx_dir.is_dir():
        return None
    candidates = []
    for path in sorted(tx_dir.glob("*.json")):
        if path.name.endswith(".retire.json"):
            continue  # retirement journals share the transactions directory
        journal = _read_journal(path)
        if journal["generation"] == generation:
            candidates.append(journal)
    if not candidates:
        return None
    return max(candidates, key=lambda j: (float(j.get("updated_at", 0)), j["txid"]))


def _current_name(root: Path) -> str | None:
    active = release_switch.resolve_active(root)
    return active.name if active else None


def _hook(crash_hook, point: str) -> None:
    if crash_hook is not None:
        crash_hook(point)


def _gate_context(root: Path, gate, controller_id):
    """Admission-gate serialization context for journal transitions.

    Without a gate this is a nullcontext and the caller accepts the
    documented single-controller assumption. With a gate, the whole
    publish/rollback/commit runs inside ``maintenance_exclusion``
    (admission check + install/writer flocks held), so a second
    publisher fails fast on the nonblocking install flock instead of
    interleaving journals. The gate root must resolve to the publish
    root (root reconciliation), else InstallTxError before any write.
    """
    if gate is None:
        if controller_id is not None:
            raise InstallTxError("controller_id requires a gate")
        return nullcontext()
    if controller_id is None:
        raise InstallTxError("gate requires controller_id")
    gate_root = getattr(gate, "root", None)
    if gate_root is None or Path(gate_root).resolve() != root.resolve():
        raise InstallTxError("gate root does not match publish root; refusing")
    return gate.maintenance_exclusion(controller_id)


def _publish_inner(
    root: Path,
    name: str,
    *,
    txid: str,
    boot_id: str,
    crash_hook=None,
    activate_locked: bool,
    units_source=None,
    units_dir=None,
    data_dir=None,
    data_databases=None,
) -> dict:
    """Journal and publish one prepared generation, then commit it.

    Crash points (``crash_hook`` receives os-style point names):
    ``after_journal``, ``after_journal_publishing``, ``after_units``,
    ``after_pointer``, ``before_commit``. Any hook exception
    propagates, leaving the journal at the last completed phase for
    ``recover`` to classify.

    With ``gate`` (a SharedAdmissionGate) + ``controller_id``, every
    journal transition and the pointer flip run inside
    ``maintenance_exclusion``; the flip uses
    ``release_switch._activate_locked`` because the install lock is
    already held. Without a gate, ``activate`` takes that lock itself
    and journal transitions rely on the single-controller assumption.

    With ``units_source``, staged unit files (regular ``*.service`` /
    ``*.timer`` / ``*.socket`` only) are snapshotted against the live
    ``units_dir`` at prepare time (previous contents backed up under
    ``transactions/<txid>.units-backup/``), hash-reverified and
    applied during publishing *before* the pointer flip, and their
    applied flag is journaled before the ``after_units`` point.
    Rollback restores the backups. Symlinked live units are refused.
    """
    if (root / "transactions" / f"{txid}.json").exists():
        raise InstallTxError(f"transaction {txid!r} already exists")
    candidate = release_switch._release(root, name)  # validates READY layout
    previous = _current_name(root)
    if previous == name:
        raise InstallTxError(f"generation {name!r} is already current")
    if units_source is not None and units_dir is None:
        raise InstallTxError("units_dir is required with units_source")
    staged_files = _validated_staged_units(Path(units_source)) if units_source is not None else []
    units_meta = (
        _snapshot_live_units(root, txid, Path(units_dir), staged_files) if staged_files else []
    )
    if data_databases is not None and data_dir is None:
        raise InstallTxError("data_dir is required with data_databases")
    if data_dir is not None and not data_databases:
        raise InstallTxError("data_databases is required with data_dir")
    data_meta = (
        _snapshot_data(root, txid, Path(data_dir), list(data_databases)) if data_databases else []
    )
    if data_meta:
        _hook(crash_hook, "after_data_snapshot")
    record = {
        "txid": txid,
        "generation": candidate.name,
        "previous": previous,
        "phase": "prepared",
        "boot_id": boot_id,
        "created_at": time.time(),
        "units": units_meta,
        "units_applied": False,
        "units_restored": False,
        "units_dir": str(Path(units_dir)) if staged_files else None,
        "data": data_meta,
        "data_dir": str(Path(data_dir)) if data_meta else None,
    }
    _write_journal(root, record)
    _hook(crash_hook, "after_journal")
    record["phase"] = "publishing"
    _write_journal(root, record)
    _hook(crash_hook, "after_journal_publishing")
    if staged_files:
        _apply_units(Path(units_dir), {p.name: p for p in staged_files}, units_meta)
        record["units_applied"] = True
        _write_journal(root, record)
        _hook(crash_hook, "after_units")
    if activate_locked:
        release_switch._activate_locked(root, name)
    else:
        release_switch.activate(root, name)
    _hook(crash_hook, "after_pointer")
    if _current_name(root) != name:
        raise InstallTxError("pointer did not move to the published generation")
    release_switch._release(root, name)  # re-validate before commit
    if staged_files and not _live_units_match(Path(units_dir), units_meta):
        raise InstallTxError("live units do not match staged units")
    if data_meta:
        snap_state = _verify_data_snapshot(root, txid, data_meta)
        if snap_state != "snapshotted":
            raise InstallTxError(f"data snapshot verification failed: {snap_state}")
    _hook(crash_hook, "before_commit")
    record["phase"] = "committed"
    return _write_journal(root, record)


def publish(
    root: Path,
    name: str,
    *,
    txid: str,
    boot_id: str,
    crash_hook=None,
    gate=None,
    controller_id: str | None = None,
    units_source: Path | None = None,
    units_dir: Path | None = None,
    data_dir: Path | None = None,
    data_databases: list[str] | None = None,
) -> dict:
    """Journal and publish one prepared generation, then commit it.

    Thin wrapper over ``_publish_inner``: validates root/txid, then runs
    the whole journaled publish inside the gate context when a gate is
    given (see ``_publish_inner`` for crash points and limits).
    """
    root = release_switch._check_root(root)
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError(f"invalid transaction id: {txid!r}")
    with _gate_context(root, gate, controller_id):
        return _publish_inner(
            root,
            name,
            txid=txid,
            boot_id=boot_id,
            crash_hook=crash_hook,
            activate_locked=gate is not None,
            units_source=units_source,
            units_dir=units_dir,
            data_dir=data_dir,
            data_databases=data_databases,
        )


def commit_verify(
    root: Path,
    name: str,
    *,
    boot_id: str,
    gate=None,
    controller_id: str | None = None,
    units_dir: Path | None = None,
) -> dict:
    """Mark a flipped-but-unverified publish committed after validation."""
    root = release_switch._check_root(root)
    with _gate_context(root, gate, controller_id):
        journal = _latest_journal(root, name)
        if journal is None:
            raise InstallTxError(f"no transaction journal for generation {name!r}")
        if journal["boot_id"] != boot_id:
            raise InstallTxError("transaction journal is from a different boot; refusing")
        if journal["phase"] != "publishing":
            raise InstallTxError(f"cannot commit-verify from phase {journal['phase']}")
        if _current_name(root) != name:
            raise InstallTxError("pointer is not at the published generation")
        release_switch._release(root, name)
        meta = journal.get("units") or []
        if meta:
            live_dir = (
                Path(units_dir) if units_dir is not None else Path(journal.get("units_dir") or "")
            )
            if not str(live_dir) or not _live_units_match(live_dir, meta):
                raise InstallTxError("live units do not match staged units")
        data_meta = journal.get("data") or []
        if data_meta:
            snap_state = _verify_data_snapshot(root, journal["txid"], data_meta)
            if snap_state != "snapshotted":
                raise InstallTxError(f"data snapshot verification failed: {snap_state}")
        journal["phase"] = "committed"
        return _write_journal(root, journal)


def _rollback_locked(root: Path, name: str, *, boot_id: str) -> dict:
    """Flip the pointer back, only while the transaction is uncommitted."""
    journal = _latest_journal(root, name)
    if journal is None:
        raise InstallTxError(f"no transaction journal for generation {name!r}")
    if journal["boot_id"] != boot_id:
        raise InstallTxError("transaction journal is from a different boot; refusing")
    if journal["phase"] != "publishing":
        raise InstallTxError(
            f"rollback is only allowed before commit (phase={journal['phase']}); "
            "after commit use forward-fix, not pointer rollback"
        )
    meta = journal.get("units") or []
    live_dir = Path(journal["units_dir"]) if meta and journal.get("units_dir") else None
    if _current_name(root) != name:
        if meta and journal.get("units_applied"):
            # Pointer never flipped, but units were applied: restore
            # them and conclude the transaction as rolled back.
            _restore_units(root, journal["txid"], live_dir, meta)
            journal["units_applied"] = False
            journal["units_restored"] = True
            journal["phase"] = "rolled_back"
            return _write_journal(root, journal)
        raise InstallTxError("pointer is not at the published generation; nothing to roll back")
    if meta and journal.get("units_applied"):
        _restore_units(root, journal["txid"], live_dir, meta)
        journal["units_applied"] = False
        journal["units_restored"] = True
        _write_journal(root, journal)  # persist before pointer flip
    previous = journal["previous"]
    if previous is None:
        # Caller holds the install lock (gate exclusion or wrapper lock).
        link = root / "current"
        if not link.is_symlink() or os.readlink(link) != f"releases/{name}":
            raise InstallTxError("current pointer does not name the published generation")
        link.unlink()
        _sync_dir(root)
    else:
        release_switch._activate_locked(root, previous)
    journal["phase"] = "rolled_back"
    return _write_journal(root, journal)


def rollback(
    root: Path, name: str, *, boot_id: str, gate=None, controller_id: str | None = None
) -> dict:
    """Flip the pointer back, only while the transaction is uncommitted.

    With a gate, runs inside ``maintenance_exclusion``; without one,
    holds the install lock for the whole rollback. Either way the
    flip itself uses ``_activate_locked`` under that held lock.
    """
    root = release_switch._check_root(root)
    if gate is not None:
        with _gate_context(root, gate, controller_id):
            return _rollback_locked(root, name, boot_id=boot_id)
    with release_switch._install_lock(root):
        return _rollback_locked(root, name, boot_id=boot_id)


def recover(root: Path, name: str, *, boot_id: str, units_dir: Path | None = None) -> dict:
    """Classify a generation's transaction state. Read-only.

    ``units_state`` reports unit publication separately: ``absent``
    (transaction had no units), ``not-applied``, ``applied`` (live
    hashes match staged, when ``units_dir`` is given — or the journal
    applied flag otherwise), ``diverged`` (live hashes differ),
    ``restored`` (rollback restored the backups).
    """
    root = release_switch._check_root(root)
    current = _current_name(root)
    journal = _latest_journal(root, name)
    if journal is None:
        return {
            "status": "no-transaction",
            "txid": None,
            "generation": name,
            "phase": None,
            "previous": None,
            "current": current,
            "units_state": "absent",
            "data_state": "absent",
        }
    meta = journal.get("units") or []
    if not meta:
        units_state = "absent"
    elif journal.get("units_applied"):
        live_dir = (
            Path(units_dir)
            if units_dir is not None
            else (Path(journal["units_dir"]) if journal.get("units_dir") else None)
        )
        if live_dir is not None and not _live_units_match(live_dir, meta):
            units_state = "diverged"
        else:
            units_state = "applied"
    elif journal.get("units_restored"):
        units_state = "restored"
    else:
        units_state = "not-applied"
    data_meta = journal.get("data") or []
    data_state = _verify_data_snapshot(root, journal["txid"], data_meta) if data_meta else "absent"
    base = {
        "txid": journal["txid"],
        "generation": name,
        "phase": journal["phase"],
        "previous": journal["previous"],
        "current": current,
        "units_state": units_state,
        "data_state": data_state,
    }
    if journal["boot_id"] != boot_id:
        return {"status": "different-boot", **base}
    phase = journal["phase"]
    if phase == "prepared":
        status = "needs-verify" if current == name else "prepared-not-published"
    elif phase == "publishing":
        if current == name:
            status = (
                "rollback-interrupted"
                if meta and journal.get("units_restored") and not journal.get("units_applied")
                else "needs-verify"
            )
        elif meta and journal.get("units_applied"):
            status = "aborted-units-applied"
        else:
            status = "aborted-not-flipped"
    elif phase == "committed":
        status = "committed" if current == name else "committed-pointer-moved"
    else:  # rolled_back
        status = "rolled-back"
    return {"status": status, **base}


def _layout_identity(path: Path) -> list[int] | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    import stat as _stat

    if path.is_symlink() or not _stat.S_ISDIR(info.st_mode):
        return None
    return [info.st_dev, info.st_ino]


def inspect_legacy_layout(root: Path) -> dict:
    """Classify a root as legacy-only / managed-only / mixed / neither.

    Read-only. ``legacy-only`` means in-place ``app`` + ``venv`` exist
    and no ``current`` pointer; ``managed-only`` means a pointer with
    no legacy siblings. Either legacy half alone is ``legacy-partial``
    via classification ``mixed`` inputs are reported, never repaired.
    """
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise InstallTxError(f"install root must be an existing non-symlink directory: {root}")
    app_present = os.path.lexists(root / "app")
    venv_present = os.path.lexists(root / "venv")
    current_present = os.path.lexists(root / "current")
    if app_present and venv_present:
        legacy = "both"
    elif app_present or venv_present:
        legacy = "partial"
    else:
        legacy = "none"
    if current_present and legacy != "none":
        classification = "mixed"
    elif current_present:
        classification = "managed-only"
    elif legacy == "both":
        classification = "legacy-only"
    elif legacy == "partial":
        classification = "legacy-partial"
    else:
        classification = "neither"
    current_target = None
    if current_present and (root / "current").is_symlink():
        current_target = os.readlink(root / "current")
    return {
        "classification": classification,
        "app_present": app_present,
        "venv_present": venv_present,
        "current_present": current_present,
        "current_target": current_target,
        "app_identity": _layout_identity(root / "app") if app_present else None,
        "venv_identity": _layout_identity(root / "venv") if venv_present else None,
    }


def plan_legacy_migration(root: Path, *, boot_id: str, execute_cutover: bool = False) -> dict:
    """Plan (never execute) migration from the legacy in-place layout.

    The cutover step — retiring the legacy ``app``/``venv`` directories
    so a managed pointer may flip, which ``release_switch.activate``
    currently refuses outright — is hard-disabled in this prototype:
    ``execute_cutover=True`` always raises. Planning is read-only and
    requires a ``legacy-only`` root.
    """
    if execute_cutover:
        raise InstallTxError(
            "legacy cutover step is disabled in the prototype; an explicit "
            "retirement protocol with approval is required before any "
            "legacy directory may be moved aside"
        )
    info = inspect_legacy_layout(root)
    if info["classification"] != "legacy-only":
        raise InstallTxError(
            f"migration planning requires legacy-only layout, got {info['classification']}"
        )
    return {
        "status": "planned-not-executed",
        "boot_id": boot_id,
        "legacy": info,
        "cutover": "disabled",
        "steps": [
            "snapshot legacy app source and data (WAL-safe, signed set optional)",
            "prepare managed generation with a freshly built venv "
            "(legacy venv is never copied across layouts)",
            "stage units and journal the publish transaction",
            "publish under admission exclusion (pointer flip refuses "
            "while legacy app/venv exist — see next step)",
            "DISABLED: retire legacy app/venv aside under an approved "
            "cutover protocol, then flip the pointer",
            "verify managed generation via the launcher, then retire "
            "the legacy trees only under separate approval",
        ],
    }


_RETIRE_FORMAT = "celina.legacy-retire.prototype.v1"


def _check_legacy_root(root: Path) -> Path:
    root = Path(root)
    if not root.is_absolute() or root.is_symlink() or not root.is_dir():
        raise InstallTxError(
            f"install root must be an existing absolute non-symlink directory: {root}"
        )
    return root


def _retire_journal_path(root: Path, txid: str) -> Path:
    return root / "transactions" / f"{txid}.retire.json"


def _write_retire_journal(root: Path, record: dict) -> dict:
    payload = {k: v for k, v in record.items() if k != "checksum"}
    payload["format"] = _RETIRE_FORMAT
    payload["updated_at"] = time.time()
    payload["checksum"] = _checksum(payload)
    tx_dir = root / "transactions"
    tx_dir.mkdir(parents=True, exist_ok=True)
    target = _retire_journal_path(root, record["txid"])
    fd, tmp_name = tempfile.mkstemp(prefix=f".{record['txid']}.retire.", suffix=".tmp", dir=tx_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp_name, target)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
    _sync_dir(tx_dir)
    return payload


def _read_retire_journal(root: Path, txid: str) -> dict | None:
    path = _retire_journal_path(root, txid)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InstallTxError(f"unreadable retirement journal {path.name}: {exc}") from exc
    if not isinstance(payload, dict) or payload.get("format") != _RETIRE_FORMAT:
        raise InstallTxError("retirement journal has wrong format")
    checksum = payload.get("checksum")
    body = {k: v for k, v in payload.items() if k != "checksum"}
    if not isinstance(checksum, str) or _checksum(body) != checksum:
        raise InstallTxError("retirement journal checksum mismatch (torn or tampered)")
    if payload.get("txid") != txid or payload.get("phase") not in (
        "prepared",
        "retired",
        "restored",
    ):
        raise InstallTxError("retirement journal fields invalid")
    for key in ("app_identity", "venv_identity"):
        value = payload.get(key)
        if not (
            isinstance(value, list)
            and len(value) == 2
            and all(type(v) is int and v >= 0 for v in value)
        ):
            raise InstallTxError(f"retirement journal {key} malformed")
    if not isinstance(payload.get("boot_id"), str) or not payload.get("boot_id"):
        raise InstallTxError("retirement journal boot_id malformed")
    return payload


def _retire_locked(
    root: Path, txid: str, boot_id: str, app_identity: list[int], venv_identity: list[int]
) -> dict:
    """Move legacy app/venv aside under .retired-legacy/<txid>/.

    Caller must hold the install lock (gate exclusion or the public
    wrapper's install lock). Identities are re-verified immediately
    before moving; a crash mid-move leaves phase=prepared with one
    directory moved, which recover_legacy_retirement classifies and
    restore_legacy_layout can undo per-directory.
    """
    info = inspect_legacy_layout(root)
    if info["classification"] != "legacy-only":
        raise InstallTxError(
            f"retirement requires legacy-only layout, got {info['classification']}"
        )
    if info["app_identity"] != app_identity or info["venv_identity"] != venv_identity:
        raise InstallTxError("legacy identity mismatch: layout changed since inspection")
    dest_root = root / ".retired-legacy" / txid
    if os.path.lexists(dest_root):
        raise InstallTxError(f"retirement destination already exists: {dest_root}")
    if _retire_journal_path(root, txid).exists():
        raise InstallTxError(f"retirement transaction {txid!r} already exists")
    record = {
        "txid": txid,
        "phase": "prepared",
        "boot_id": boot_id,
        "app_identity": app_identity,
        "venv_identity": venv_identity,
        "created_at": time.time(),
    }
    _write_retire_journal(root, record)
    dest_root.mkdir(parents=True, mode=0o700)
    os.rename(root / "app", dest_root / "app")
    _sync_dir(root)
    _sync_dir(dest_root)
    os.rename(root / "venv", dest_root / "venv")
    _sync_dir(root)
    _sync_dir(dest_root)
    record["phase"] = "retired"
    return _write_retire_journal(root, record)


def _restore_locked(root: Path, txid: str, boot_id: str) -> dict:
    """Move retired legacy dirs back; caller holds the install lock."""
    record = _read_retire_journal(root, txid)
    if record is None:
        raise InstallTxError(f"no retirement journal for {txid!r}")
    if record["boot_id"] != boot_id:
        raise InstallTxError("retirement journal is from a different boot; refusing")
    if record["phase"] == "restored":
        raise InstallTxError("legacy layout already restored")
    dest_root = root / ".retired-legacy" / txid
    moved = False
    for kind, key in (("app", "app_identity"), ("venv", "venv_identity")):
        live = root / kind
        retired = dest_root / kind
        if os.path.lexists(live):
            if os.path.lexists(retired):
                raise InstallTxError(f"both live and retired {kind} exist; refusing")
            continue
        if not os.path.lexists(retired):
            continue
        if _layout_identity(retired) != record[key]:
            raise InstallTxError(f"retired {kind} identity mismatch; refusing restore")
        os.rename(retired, live)
        _sync_dir(root)
        _sync_dir(dest_root)
        moved = True
    if not moved and record["phase"] == "prepared":
        raise InstallTxError("nothing was retired; nothing to restore")
    record["phase"] = "restored"
    return _write_retire_journal(root, record)


def retire_legacy_layout(
    root: Path,
    txid: str,
    *,
    boot_id: str,
    expected_app_identity: list[int],
    expected_venv_identity: list[int],
    gate=None,
    controller_id: str | None = None,
) -> dict:
    """Move the legacy app/venv aside under .retired-legacy/<txid>/.

    Identities must match the caller's inspected values exactly.
    With a gate, runs inside ``maintenance_exclusion``; without one,
    holds the install lock (single-controller assumption documented
    in the module docstring).
    """
    root = _check_legacy_root(root)
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError(f"invalid transaction id: {txid!r}")
    if gate is not None:
        with _gate_context(root, gate, controller_id):
            return _retire_locked(
                root, txid, boot_id, expected_app_identity, expected_venv_identity
            )
    with release_switch._install_lock(root):
        return _retire_locked(root, txid, boot_id, expected_app_identity, expected_venv_identity)


def restore_legacy_layout(
    root: Path, txid: str, *, boot_id: str, gate=None, controller_id: str | None = None
) -> dict:
    """Move retired legacy app/venv back to their live paths."""
    root = _check_legacy_root(root)
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError(f"invalid transaction id: {txid!r}")
    if gate is not None:
        with _gate_context(root, gate, controller_id):
            return _restore_locked(root, txid, boot_id)
    with release_switch._install_lock(root):
        return _restore_locked(root, txid, boot_id)


def recover_legacy_retirement(root: Path, txid: str) -> dict:
    """Classify a retirement transaction. Read-only."""
    root = _check_legacy_root(root)
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError(f"invalid transaction id: {txid!r}")
    record = _read_retire_journal(root, txid)
    dest_root = root / ".retired-legacy" / txid
    base = {
        "txid": txid,
        "phase": record["phase"] if record else None,
        "boot_id": record["boot_id"] if record else None,
        "retired_app_present": os.path.lexists(dest_root / "app"),
        "retired_venv_present": os.path.lexists(dest_root / "venv"),
        "live_app_present": os.path.lexists(root / "app"),
        "live_venv_present": os.path.lexists(root / "venv"),
    }
    if record is None:
        return {"status": "no-retirement", **base}
    if record["phase"] == "restored":
        back_ok = (
            _layout_identity(root / "app") == record["app_identity"]
            and _layout_identity(root / "venv") == record["venv_identity"]
        )
        return {"status": "restored" if back_ok else "identity-mismatch", **base}
    if record["phase"] == "prepared":
        any_retired = base["retired_app_present"] or base["retired_venv_present"]
        return {"status": "partially-retired" if any_retired else "prepared-not-retired", **base}
    # phase == retired
    both_match = (
        _layout_identity(dest_root / "app") == record["app_identity"]
        and _layout_identity(dest_root / "venv") == record["venv_identity"]
    )
    any_present = base["retired_app_present"] or base["retired_venv_present"]
    if both_match:
        status = "retired-awaiting-publish-or-restore"
    elif any_present:
        status = "identity-mismatch"
    else:
        status = "retired-missing"
    return {"status": status, **base}


def execute_legacy_migration(
    root: Path,
    name: str,
    *,
    txid: str,
    boot_id: str,
    gate,
    controller_id: str,
    enable_cutover: bool = False,
    crash_hook=None,
    units_source: Path | None = None,
    units_dir: Path | None = None,
    data_dir: Path | None = None,
    data_databases: list[str] | None = None,
) -> dict:
    """Retire the legacy layout and publish the managed generation.

    Requires explicit ``enable_cutover=True`` (default disabled) and an
    admission gate in EXCLUSION state. Sequence inside one
    ``maintenance_exclusion``: verify legacy-only + identities ->
    journaled retire (move aside) -> journaled publish (pointer flip
    via the locked path) -> committed. On publish failure the pointer
    is rolled back (if flipped) and the legacy layout restored before
    the original exception propagates; cleanup failures are chained
    into an InstallTxError rather than hidden. A hard kill mid-flow
    leaves the retire journal for ``recover_legacy_retirement`` +
    ``restore_legacy_layout`` to undo manually. ``crash_hook`` points:
    ``after_retire`` plus all publish points.
    """
    if not enable_cutover:
        raise InstallTxError(
            "legacy cutover execution is disabled in the prototype; an "
            "explicit opt-in with approved retirement protocol is required"
        )
    if gate is None or controller_id is None:
        raise InstallTxError("migration requires an admission gate + controller_id")
    root = release_switch._check_root(root)
    if not (isinstance(txid, str) and _TXID.fullmatch(txid)):
        raise InstallTxError(f"invalid transaction id: {txid!r}")
    with gate.maintenance_exclusion(controller_id):
        info = inspect_legacy_layout(root)
        if info["classification"] != "legacy-only":
            raise InstallTxError(
                f"migration requires legacy-only layout, got {info['classification']}"
            )
        retire_record = _retire_locked(
            root, txid, boot_id, info["app_identity"], info["venv_identity"]
        )
        _hook(crash_hook, "after_retire")
        failure: Exception | None = None
        publish_record = None
        try:
            publish_record = _publish_inner(
                root,
                name,
                txid=txid,
                boot_id=boot_id,
                crash_hook=crash_hook,
                activate_locked=True,
                units_source=units_source,
                units_dir=units_dir,
                data_dir=data_dir,
                data_databases=data_databases,
            )
        except Exception as exc:
            failure = exc
        if failure is not None:
            cleanup_errors: list[str] = []
            try:
                _rollback_locked(root, name, boot_id=boot_id)
            except Exception as rb_exc:  # includes nothing-to-roll-back cases
                cleanup_errors.append(f"pointer rollback: {rb_exc}")
            try:
                _restore_locked(root, txid, boot_id)
            except Exception as rs_exc:
                cleanup_errors.append(f"legacy restore: {rs_exc}")
            if cleanup_errors:
                raise InstallTxError(
                    f"migration failed ({failure}); cleanup incomplete: {cleanup_errors}"
                ) from failure
            raise failure
        return {"retirement": retire_record, "publish": publish_record}


__all__ = [
    "InstallTxError",
    "commit_verify",
    "execute_legacy_migration",
    "inspect_legacy_layout",
    "plan_legacy_migration",
    "publish",
    "recover",
    "recover_legacy_retirement",
    "restore_legacy_layout",
    "retire_legacy_layout",
    "rollback",
]
