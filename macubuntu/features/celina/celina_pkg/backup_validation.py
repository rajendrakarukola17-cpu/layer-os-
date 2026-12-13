"""WAL-safe snapshot + validation harness (evidence only, never restores).

``snapshot_database`` copies a live SQLite database through the online
backup API (read-only source connection, bounded busy progress — the
same pattern as ``gear0_storage._snapshot_db``) and returns the
snapshot's SHA-256. ``validate_snapshot`` re-checks a snapshot's hash,
``PRAGMA integrity_check`` result, and probe-table row count.

This module deliberately has no in-place restore path: applying a
validated snapshot back over a live store requires the separate,
still-disabled restore protocol (see
docs/PHASE1_STORAGE_OWNERSHIP.md). The one restore-shaped operation
here, ``restore_snapshot_to_sandbox``, copies a *verified* snapshot
into a separate caller-chosen sandbox directory (refusing existing
destinations) so restorability can be rehearsed without ever writing
to a live store. Corrupt or mismatched snapshots fail closed
(``ok=False``); nothing here writes to any source database.

Signed manifests bind identity to that evidence: ``build_signed_manifest``
requires a currently-valid snapshot and HMAC-signs its store/hash/
integrity/probe record with a caller-held key file (16-1024 bytes,
never stored with the snapshot; group/world-readable keys refused on
POSIX). ``verify_signed_manifest`` recomputes the signature and
re-validates the snapshot, failing closed on tampering with either.
A valid signature proves *who signed*, not that the snapshot contents
are safe to restore — restore remains a separate disabled protocol.

Snapshot *sets* extend identity across stores: ``build_snapshot_set``
signs per-store manifests plus declared cross-store references
(``links``: every probe value in the from-store must exist in the
to-store), refusing inconsistent sets at build time;
``verify_snapshot_set`` re-checks the set signature, every member, and
every link against current snapshot files — catching a validly-signed
but referentially drifted combination (e.g. traces snapshotted after
newer tasks than the tasks snapshot contains).
``restore_snapshot_set_to_sandbox`` rehearses restoring a verified
set into a separate sandbox (all-or-nothing destination pre-check,
per-file re-validation, links re-checked on restored copies); it
never writes to originals or live stores.
``capture_snapshot_set`` ties capture to the admission gate: live
databases are snapshotted and signed only inside
``maintenance_exclusion`` (real install+writer flocks held), so
cooperating writers are refused for the whole capture window.
Non-cooperating writers are unaffected by the gate — capture does not
make snapshots point-in-time across stores unless every writer is
enrolled and drained.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path

from .sqlite_utils import init_production_db


class BackupValidationError(RuntimeError):
    """Snapshot/validation refusal (fail closed)."""


def _quoted_table(conn: sqlite3.Connection, table: str) -> str:
    """Quote a table identifier only after validating it against sqlite_master.

    SQLite cannot bind identifiers as parameters. Any name that exists in the
    schema is legitimate (including spaces, dashes, Unicode or quotes) and is
    quoted with embedded quotes doubled; anything else is rejected.
    """
    if not isinstance(table, str) or not table or len(table) > 1024:
        raise BackupValidationError(f"unsafe table identifier: {table!r}")
    existing = {
        str(row[0])
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if table not in existing:
        raise BackupValidationError(f"unknown table identifier: {table!r}")
    return '"' + table.replace('"', '""') + '"'


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_database(src: Path, dest: Path) -> str:
    """WAL-safe snapshot of one live DB; returns dest SHA-256.

    Refuses symlinked/non-regular sources and existing destinations.
    The source is opened read-only; snapshotting does not modify it.
    """
    src = Path(src)
    dest = Path(dest)
    if src.is_symlink() or not src.is_file():
        raise BackupValidationError(f"snapshot source is not a regular file: {src}")
    if dest.exists() or dest.is_symlink():
        raise BackupValidationError(f"snapshot destination already exists: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + 10.0

    def progress(_status: int, _remaining: int, _total: int) -> None:
        if time.monotonic() > deadline:
            raise TimeoutError(f"SQLite snapshot timed out for {src.name}")

    try:
        with closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.05)) as src_conn:
            # Destination goes through the shared helper (no raw writable
            # connects); journal mode is converted back to DELETE below so
            # the snapshot stays a single rollback-journal evidence file
            # with no -wal/-shm sidecars outliving the hashed artifact.
            with closing(init_production_db(dest, timeout=0.05)) as dst_conn:
                src_conn.backup(dst_conn, pages=128, progress=progress, sleep=0.05)
                dst_conn.execute("PRAGMA journal_mode=DELETE;")
    except (OSError, sqlite3.Error, TimeoutError) as exc:
        raise BackupValidationError(f"snapshot failed for {src.name}: {exc}") from exc
    return _sha256_file(dest)


def validate_snapshot(path: Path, *, expected_sha256: str | None = None,
                      probe_table: str = "probe") -> dict:
    """Fail-closed validation report for one snapshot file.

    ``ok`` requires: regular non-symlink file, hash match (when an
    expected hash is given), ``integrity_check`` returning exactly
    ``ok``, and a countable probe table. Diagnostics are returned,
    never raised, except for programmer errors in arguments.
    """
    path = Path(path)
    report: dict = {
        "path": str(path),
        "sha256": None,
        "hash_match": None,
        "integrity": None,
        "probe_rows": None,
        "ok": False,
    }
    if path.is_symlink() or not path.is_file():
        report["integrity"] = "missing-or-unsafe"
        return report
    report["sha256"] = _sha256_file(path)
    if expected_sha256 is not None:
        report["hash_match"] = report["sha256"] == expected_sha256
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            rows = conn.execute("PRAGMA integrity_check").fetchall()
            report["integrity"] = rows[0][0] if len(rows) == 1 else f"unexpected:{rows!r}"
            if report["integrity"] == "ok":
                try:
                    count = conn.execute(
                        "SELECT COUNT(*) FROM "  # nosec B608 - identifier validated against sqlite_master
                        + _quoted_table(conn, probe_table)
                    ).fetchone()
                    report["probe_rows"] = int(count[0]) if count else None
                except sqlite3.Error:
                    report["probe_rows"] = None
    except sqlite3.Error as exc:
        report["integrity"] = f"error:{exc}"
    report["ok"] = (
        report["integrity"] == "ok"
        and report["probe_rows"] is not None
        and (expected_sha256 is None or report["hash_match"] is True)
    )
    return report


_MANIFEST_FORMAT = "celina.backup-manifest.prototype.v1"


def _load_key(key_path: Path) -> bytes:
    path = Path(key_path)
    if path.is_symlink() or not path.is_file():
        raise BackupValidationError(f"signing key file missing or unsafe: {path}")
    if os.name == "posix" and (stat.S_IMODE(path.stat().st_mode) & 0o077):
        raise BackupValidationError(
            "signing key file must not be group/world-readable (mode & 077 == 0)")
    key = path.read_bytes()
    if not (16 <= len(key) <= 1024):
        raise BackupValidationError("signing key must be 16..1024 bytes")
    return key


def key_fingerprint(key: bytes) -> str:
    """Stable public identifier for a signing key (SHA-256 of the key bytes).

    Recorded as ``key_id`` (first 16 hex chars) in signed manifests so
    operators can tell which key signed what — the prerequisite for
    rotation/revocation (see PHASE1_KEY_CUSTODY.md). The fingerprint
    reveals nothing usable about the key itself."""
    return hashlib.sha256(key).hexdigest()


def generate_key_file(key_path: Path, *, size: int = 32) -> Path:
    """Generate a fresh random signing key file (create-exclusive).

    Refuses to overwrite anything (rotation means a NEW path), refuses
    symlinked targets, creates parents as needed, and on POSIX creates
    the file 0600. Never derive keys via `echo` (trailing newline
    silently becomes part of the key)."""
    if not isinstance(size, int) or isinstance(size, bool) or not (16 <= size <= 1024):
        raise BackupValidationError("signing key size must be an int in 16..1024 bytes")
    path = Path(key_path)
    if path.is_symlink() or path.exists():
        raise BackupValidationError(f"refusing to overwrite key file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    key = secrets.token_bytes(size)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    published = False
    try:
        with os.fdopen(fd, "wb") as handle:
            fd = -1  # the file object owns the descriptor now
            handle.write(key)
            handle.flush()
            os.fsync(handle.fileno())
        published = True
    finally:
        if not published:
            if fd >= 0:
                os.close(fd)
            path.unlink(missing_ok=True)
    return path


def _signature(key: bytes, payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hmac.new(key, canonical, hashlib.sha256).hexdigest()


def build_signed_manifest(snapshot_path: Path, key_path: Path, *, store_name: str,
                          probe_table: str = "probe") -> dict:
    """Sign a currently-valid snapshot's validation record.

    Refuses to sign snapshots that do not validate (hash is computed
    here, integrity must pass, probe table must be countable).
    Returns the manifest dict including ``signature``; persist it
    separately from the key. The key itself is never included.
    """
    if not isinstance(store_name, str) or not store_name:
        raise BackupValidationError("store_name must be a non-empty string")
    key = _load_key(Path(key_path))
    snapshot_path = Path(snapshot_path)
    report = validate_snapshot(snapshot_path, expected_sha256=None, probe_table=probe_table)
    if not report["ok"]:
        raise BackupValidationError(f"refusing to sign invalid snapshot: {report}")
    manifest = {
        "format": _MANIFEST_FORMAT,
        "key_id": key_fingerprint(key)[:16],
        "store": store_name,
        "snapshot_path": str(snapshot_path),
        "sha256": report["sha256"],
        "size_bytes": snapshot_path.stat().st_size,
        "integrity": report["integrity"],
        "probe_rows": report["probe_rows"],
        "probe_table": probe_table,
        "created_at": time.time(),
    }
    manifest["signature"] = _signature(key, manifest)
    return manifest


def verify_signed_manifest(manifest: dict, key_path: Path, *,
                           probe_table: str | None = None) -> dict:
    """Fail-closed verification: signature + fresh snapshot validation."""
    result: dict = {
        "ok": False,
        "signature_valid": False,
        "hash_match": None,
        "integrity": None,
        "probe_rows": None,
        "errors": [],
    }
    if not isinstance(manifest, dict) or manifest.get("format") != _MANIFEST_FORMAT:
        result["errors"].append("wrong manifest format")
        return result
    try:
        key = _load_key(Path(key_path))
    except BackupValidationError as exc:
        result["errors"].append(str(exc))
        return result
    body = {k: v for k, v in manifest.items() if k != "signature"}
    signature = manifest.get("signature")
    result["signature_valid"] = isinstance(signature, str) and hmac.compare_digest(
        signature, _signature(key, body))
    if not result["signature_valid"]:
        result["errors"].append("signature invalid")
    snapshot_path = manifest.get("snapshot_path")
    if not isinstance(snapshot_path, str) or not snapshot_path:
        result["errors"].append("manifest missing snapshot_path")
        return result
    probe = probe_table or manifest.get("probe_table") or "probe"
    report = validate_snapshot(Path(snapshot_path),
                                expected_sha256=manifest.get("sha256"),
                                probe_table=probe if isinstance(probe, str) else "probe")
    result["hash_match"] = report["hash_match"]
    result["integrity"] = report["integrity"]
    result["probe_rows"] = report["probe_rows"]
    if not report["ok"]:
        result["errors"].append("snapshot validation failed")
    result["ok"] = result["signature_valid"] and report["ok"]
    return result


def restore_snapshot_to_sandbox(manifest: dict, key_path: Path, dest_dir: Path, *,
                                probe_table: str | None = None) -> dict:
    """Restore a verified snapshot into a separate sandbox directory.

    Verification (signature + snapshot hash/integrity/probe) runs
    first and fails closed. The destination file must not exist, is
    created exclusively, and is re-validated after copying (hash,
    integrity, probe rows must match the manifest). The source
    snapshot and any live store are never modified. This is a
    rehearsal/audit copy only — it is not an in-place restore.
    """
    verdict = verify_signed_manifest(manifest, key_path, probe_table=probe_table)
    if not verdict["ok"]:
        raise BackupValidationError(
            f"manifest verification failed: {verdict['errors']}")
    snapshot_path = Path(manifest["snapshot_path"])
    dest_name = snapshot_path.name
    if dest_name in ("", ".", "..") or not (
            dest_name.endswith(".db") or dest_name.endswith(".sqlite3")):
        raise BackupValidationError(f"unsafe snapshot filename in manifest: {dest_name!r}")
    dest_dir = Path(dest_dir)
    dest = dest_dir / dest_name
    if dest.exists() or dest.is_symlink():
        raise BackupValidationError(f"sandbox destination already exists: {dest}")
    if dest.resolve() == snapshot_path.resolve():
        raise BackupValidationError("sandbox destination must differ from the snapshot")
    data = snapshot_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != manifest["sha256"]:
        raise BackupValidationError("snapshot changed during verification")
    dest_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    probe = probe_table or manifest.get("probe_table") or "probe"
    report = validate_snapshot(dest, expected_sha256=manifest["sha256"], probe_table=probe)
    if not report["ok"] or report["probe_rows"] != manifest.get("probe_rows"):
        raise BackupValidationError(f"restored copy failed validation: {report}")
    return {
        "ok": True,
        "dest_path": str(dest),
        "sha256": report["sha256"],
        "integrity": report["integrity"],
        "probe_rows": report["probe_rows"],
    }


_SET_FORMAT = "celina.backup-set.prototype.v1"


def _probe_values(path: Path, probe_table: str) -> set[str]:
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            rows = conn.execute(
                "SELECT * FROM "  # nosec B608 - identifier validated against sqlite_master
                + _quoted_table(conn, probe_table)
            ).fetchall()
    except sqlite3.Error as exc:
        raise BackupValidationError(f"cannot read probe values from {path}: {exc}") from exc
    return {str(row[0]) for row in rows}


def _check_links(snapshots: dict[str, Path], links, probe_table: str) -> list[str]:
    errors: list[str] = []
    for frm, to in links:
        missing = _probe_values(snapshots[frm], probe_table) - _probe_values(snapshots[to], probe_table)
        if missing:
            errors.append(
                f"cross-store reference missing: {frm}->{to}: {sorted(missing)}")
    return errors


def build_snapshot_set(snapshots: dict[str, Path], key_path: Path, *,
                       set_name: str, links=(), probe_table: str = "probe") -> dict:
    """Build a signed multi-store snapshot set, refusing inconsistency.

    Each member snapshot is individually validated and signed first;
    declared ``links`` (from_store, to_store) pairs must then hold
    referentially across the snapshot files, or signing is refused.
    """
    if not isinstance(set_name, str) or not set_name:
        raise BackupValidationError("set_name must be a non-empty string")
    if not snapshots:
        raise BackupValidationError("snapshot set must not be empty")
    key = _load_key(Path(key_path))
    link_list = []
    for link in links:
        if not (isinstance(link, (list, tuple)) and len(link) == 2
                and all(isinstance(x, str) for x in link)):
            raise BackupValidationError(f"malformed link: {link!r}")
        frm, to = link
        if frm not in snapshots or to not in snapshots:
            raise BackupValidationError(f"link references unknown store: {link!r}")
        link_list.append([frm, to])
    members = {
        store: build_signed_manifest(Path(path), key_path, store_name=store,
                                      probe_table=probe_table)
        for store, path in snapshots.items()
    }
    errors = _check_links({s: Path(p) for s, p in snapshots.items()}, link_list, probe_table)
    if errors:
        raise BackupValidationError(f"inconsistent snapshot set: {errors[0]}")
    payload = {
        "format": _SET_FORMAT,
        "key_id": key_fingerprint(key)[:16],
        "set": set_name,
        "created_at": time.time(),
        "links": link_list,
        "members": members,
    }
    payload["signature"] = _signature(key, payload)
    return payload


def verify_snapshot_set(manifest: dict, key_path: Path, *,
                        probe_table: str | None = None) -> dict:
    """Fail-closed set verification: set signature + every member + links."""
    result: dict = {"ok": False, "signature_valid": False, "members": {}, "errors": []}
    if not isinstance(manifest, dict) or manifest.get("format") != _SET_FORMAT:
        result["errors"].append("wrong set manifest format")
        return result
    try:
        key = _load_key(Path(key_path))
    except BackupValidationError as exc:
        result["errors"].append(str(exc))
        return result
    body = {k: v for k, v in manifest.items() if k != "signature"}
    signature = manifest.get("signature")
    result["signature_valid"] = isinstance(signature, str) and hmac.compare_digest(
        signature, _signature(key, body))
    if not result["signature_valid"]:
        result["errors"].append("set signature invalid")
    members = manifest.get("members")
    if not isinstance(members, dict) or not members:
        result["errors"].append("set manifest members malformed")
        return result
    snapshots: dict[str, Path] = {}
    for store, member in sorted(members.items()):
        member_result = verify_signed_manifest(member, key_path, probe_table=probe_table)
        result["members"][store] = {
            "ok": member_result["ok"],
            "signature_valid": member_result["signature_valid"],
            "hash_match": member_result["hash_match"],
        }
        if not member_result["ok"]:
            result["errors"].append(f"member {store} failed verification")
        if isinstance(member, dict) and isinstance(member.get("snapshot_path"), str):
            snapshots[store] = Path(member["snapshot_path"])
    links = manifest.get("links") or []
    if isinstance(links, list):
        usable = [(f, t) for f, t in links
                  if isinstance(f, str) and isinstance(t, str) and f in snapshots and t in snapshots]
        try:
            probe = probe_table or "probe"
            result["errors"].extend(_check_links(snapshots, usable, probe))
        except BackupValidationError as exc:
            result["errors"].append(str(exc))
    result["ok"] = (
        result["signature_valid"]
        and all(m["ok"] for m in result["members"].values())
        and not any("cross-store" in e for e in result["errors"])
    )
    return result


def capture_snapshot_set(gate, controller_id: str, live_databases: dict[str, Path],
                         snapshot_dir: Path, key_path: Path, *,
                         set_name: str, links=(), probe_table: str = "probe") -> dict:
    """Snapshot live databases and sign the set under admission exclusion.

    ``gate`` is a ``SharedAdmissionGate`` rooted at the install root;
    capture runs inside ``gate.maintenance_exclusion(controller_id)``
    (which enforces EXCLUSION state and controller identity and holds
    the real install+writer flocks), so cooperating writers are
    refused (``WriterGateBusy`` / ``AdmissionClosed``) for the whole
    capture. Each store name must equal its live file's basename;
    snapshots land in ``snapshot_dir/<basename>`` (existing files are
    refused by ``snapshot_database``). Non-cooperating writers can
    still mutate sources between per-store snapshots — the signed
    link check detects resulting drift after the fact; it does not
    make capture atomic point-in-time.
    """
    snapshot_dir = Path(snapshot_dir)
    with gate.maintenance_exclusion(controller_id):
        snapshots: dict[str, Path] = {}
        for store, live_path in live_databases.items():
            live_path = Path(live_path)
            if store != live_path.name:
                raise BackupValidationError(
                    f"store name must equal live database basename: {store!r} != {live_path.name!r}")
            dest = snapshot_dir / live_path.name
            snapshot_database(live_path, dest)
            snapshots[store] = dest
        return build_snapshot_set(snapshots, key_path, set_name=set_name,
                                  links=links, probe_table=probe_table)


def restore_snapshot_set_to_sandbox(set_manifest: dict, key_path: Path, dest_dir: Path, *,
                                    probe_table: str | None = None) -> dict:
    """Restore a verified snapshot *set* into a separate sandbox directory.

    The whole set is verified first (set signature, every member, and
    cross-store links against the original snapshot files); any
    failure refuses before anything is copied. All destination files
    (``dest_dir/<store>``) are pre-checked absent before the first
    copy, each copy is re-validated (hash/integrity/probe rows against
    its member manifest), and links are re-checked across the
    *restored* copies. Originals and live stores are never modified.
    This is a rehearsal/audit copy only — no in-place restore.
    """
    verdict = verify_snapshot_set(set_manifest, key_path, probe_table=probe_table)
    if not verdict["ok"]:
        raise BackupValidationError(
            f"snapshot set verification failed: {verdict['errors']}")
    members = set_manifest["members"]
    dest_dir = Path(dest_dir)
    dests: dict[str, Path] = {}
    for store in members:
        if Path(store).name != store or not (
                store.endswith(".db") or store.endswith(".sqlite3")):
            raise BackupValidationError(f"unsafe store name in set manifest: {store!r}")
        dest = dest_dir / store
        if dest.exists() or dest.is_symlink():
            raise BackupValidationError(f"sandbox destination already exists: {dest}")
        dests[store] = dest
    dest_dir.mkdir(parents=True, exist_ok=True)
    restored: dict[str, dict] = {}
    for store, member in sorted(members.items()):
        src = Path(member["snapshot_path"])
        data = src.read_bytes()
        if hashlib.sha256(data).hexdigest() != member["sha256"]:
            raise BackupValidationError(f"snapshot changed during restore: {store}")
        dest = dests[store]
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        probe = probe_table or member.get("probe_table") or "probe"
        report = validate_snapshot(dest, expected_sha256=member["sha256"], probe_table=probe)
        if not report["ok"] or report["probe_rows"] != member.get("probe_rows"):
            raise BackupValidationError(f"restored copy failed validation for {store}: {report}")
        restored[store] = {
            "dest_path": str(dest),
            "sha256": report["sha256"],
            "probe_rows": report["probe_rows"],
        }
    links = set_manifest.get("links") or []
    if isinstance(links, list) and links:
        usable = [(f, t) for f, t in links
                  if isinstance(f, str) and isinstance(t, str) and f in dests and t in dests]
        probe = probe_table or "probe"
        errors = _check_links(dests, usable, probe)
        if errors:
            raise BackupValidationError(f"restored set inconsistent: {errors[0]}")
    return {"ok": True, "dest_dir": str(dest_dir), "stores": restored}


__all__ = [
    "BackupValidationError",
    "build_signed_manifest",
    "build_snapshot_set",
    "capture_snapshot_set",
    "generate_key_file",
    "key_fingerprint",
    "restore_snapshot_set_to_sandbox",
    "restore_snapshot_to_sandbox",
    "snapshot_database",
    "validate_snapshot",
    "verify_signed_manifest",
    "verify_snapshot_set",
]
