"""WAL-safe snapshot + validation harness (evidence only, never restores).

``snapshot_database`` copies a live SQLite database through the online
backup API (read-only source connection, bounded busy progress — the
same pattern as ``gear0_storage._snapshot_db``) and returns the
snapshot's SHA-256. ``validate_snapshot`` re-checks a snapshot's hash,
``PRAGMA integrity_check`` result, and probe-table row count.

This module deliberately has no restore path: applying a validated
snapshot back over a live store requires the separate, still-disabled
restore protocol (see docs/PHASE1_STORAGE_OWNERSHIP.md). Corrupt or
mismatched snapshots fail closed (``ok=False``); nothing here writes
to any source database.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from contextlib import closing
from pathlib import Path


class BackupValidationError(RuntimeError):
    """Snapshot/validation refusal (fail closed)."""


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
            with closing(sqlite3.connect(str(dest), timeout=0.05)) as dst_conn:
                src_conn.backup(dst_conn, pages=128, progress=progress, sleep=0.05)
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
                        f'SELECT COUNT(*) FROM "{probe_table}"').fetchone()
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


__all__ = [
    "BackupValidationError",
    "snapshot_database",
    "validate_snapshot",
]
