"""EXPERIMENTAL opt-in legacy L1 table retirement — not wired in.

Implements step 3 of PHASE1_GEAR0_VECTOR_REBUILD_PLAN.md option A: after
the versioned `l1_cache_v2` has been repopulating, the legacy unversioned
`l1_cache` table (ONNX-era randomized-ID vectors, never read by current
code) may be archived and dropped — but only with an explicit operator
confirmation, only after a WAL-safe hashed snapshot of the whole DB is
quarantined, and only inside a transaction whose verification runs
before COMMIT (a mismatch rolls the DROP back untouched).

Restore is deliberately narrow: it refuses if v2 rows changed since
retirement (post-retirement writes would be lost by a file replace) or
if WAL/SHM sidecars are present, requires its own explicit confirmation,
and replaces the DB file via a verified temp copy. Callers are
responsible for the admission/stopped-writer window (rebuild plan
prerequisite 1): this prototype acquires no gate and signals nothing.
Nothing in production imports this module.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path

from . import backup_validation as _bv
from .sqlite_utils import init_production_db

LEGACY_TABLE = "l1_cache"
V2_TABLE = "l1_cache_v2"
_SCHEMA = "celina.l1-retirement.prototype.v1"


class L1RetirementError(RuntimeError):
    """Refusal (fail closed): nothing was changed."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, indent=2, sort_keys=True))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)


def _ro_connect(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {str(r[0]) for r in rows}


def _quoted_table(conn: sqlite3.Connection, table: str) -> str:
    """Quote a table identifier after schema validation.

    Names that exist in the schema are legitimate; embedded quotes are
    doubled. Anything else is rejected before it can reach SQL.
    """
    if not isinstance(table, str) or not table or len(table) > 1024:
        raise ValueError(f"unsafe table identifier: {table!r}")
    if table not in _table_names(conn):
        raise ValueError(f"unknown table identifier: {table!r}")
    return '"' + table.replace('"', '""') + '"'


def _count(conn: sqlite3.Connection, table: str) -> int:
    return int(
        conn.execute(
            "SELECT COUNT(*) FROM "  # nosec B608 - identifier validated against sqlite_master
            + _quoted_table(conn, table)
        ).fetchone()[0]
    )


def classify(db_path: str | Path) -> dict:
    """Read-only classification of a candidate DB (fail-closed on unsafe input)."""
    path = Path(db_path)
    if path.is_symlink():
        raise L1RetirementError(f"refusing symlinked database: {path}")
    if not path.exists():
        return {"status": "absent", "db_path": str(path)}
    if not path.is_file():
        raise L1RetirementError(f"database is not a regular file: {path}")
    try:
        with closing(_ro_connect(path)) as conn:
            integrity = conn.execute("PRAGMA integrity_check").fetchall()
            integrity = str(integrity[0][0]) if len(integrity) == 1 else "unexpected"
            tables = _table_names(conn)
            legacy_rows = _count(conn, LEGACY_TABLE) if LEGACY_TABLE in tables else 0
            v2_rows = _count(conn, V2_TABLE) if V2_TABLE in tables else 0
            embedders: list[str] = []
            if V2_TABLE in tables:
                embedders = [
                    str(r[0])
                    for r in conn.execute(
                        "SELECT DISTINCT embedder_id FROM "  # nosec B608 - identifier validated against sqlite_master
                        + _quoted_table(conn, V2_TABLE)
                        + " ORDER BY embedder_id"
                    ).fetchall()
                ]
    except sqlite3.Error:
        return {"status": "corrupt", "db_path": str(path)}
    return {
        "status": "present",
        "db_path": str(path),
        "integrity": integrity,
        "legacy_present": LEGACY_TABLE in tables,
        "legacy_rows": legacy_rows,
        "v2_present": V2_TABLE in tables,
        "v2_rows": v2_rows,
        "v2_embedder_ids": embedders,
        "size_bytes": path.stat().st_size,
    }


def _load_manifest(manifest_path: Path) -> dict:
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise L1RetirementError(f"manifest unreadable: {manifest_path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != _SCHEMA:
        raise L1RetirementError(f"manifest schema mismatch: {manifest_path}")
    return data


def retire(
    db_path: str | Path, *, quarantine_dir: str | Path, confirm_retire: bool = False
) -> dict:
    """Archive then drop the legacy table. Requires explicit confirmation."""
    if not confirm_retire:
        raise L1RetirementError(
            "retire requires confirm_retire=True (operator approval after review)"
        )
    path = Path(db_path)
    info = classify(path)
    if info["status"] == "absent":
        return {"status": "absent", "changed": False}
    if info["status"] != "present" or info["integrity"] != "ok":
        raise L1RetirementError(f"refusing to retire from unclassifiable DB: {info['status']}")
    if not info["legacy_present"]:
        return {**info, "status": "already_retired", "changed": False}

    qdir = Path(quarantine_dir)
    if qdir.is_symlink():
        raise L1RetirementError(f"refusing symlinked quarantine dir: {qdir}")
    txid = f"l1retire-{uuid.uuid4().hex[:16]}"
    tx_dir = qdir / txid
    if tx_dir.exists():
        raise L1RetirementError(f"quarantine transaction already exists: {tx_dir}")
    tx_dir.mkdir(parents=True)

    snapshot = tx_dir / "snapshot.db"
    snapshot_sha = _bv.snapshot_database(path, snapshot)
    report = _bv.validate_snapshot(snapshot, expected_sha256=snapshot_sha, probe_table=LEGACY_TABLE)
    if not report["ok"] or report["probe_rows"] != info["legacy_rows"]:
        raise L1RetirementError(
            f"quarantine snapshot failed validation; legacy table untouched: {report}"
        )

    manifest: dict = {
        "schema": _SCHEMA,
        "txid": txid,
        "db_path": str(path),
        "created_at": time.time(),
        "status": "prepared",
        "before": {
            "legacy_rows": info["legacy_rows"],
            "v2_rows": info["v2_rows"],
            "snapshot_sha256": snapshot_sha,
        },
    }
    manifest_path = tx_dir / "manifest.json"
    _atomic_write_json(manifest_path, manifest)

    conn = init_production_db(path, timeout=5.0)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(f"DROP TABLE {LEGACY_TABLE}")
        tables = _table_names(conn)
        v2_after = _count(conn, V2_TABLE) if V2_TABLE in tables else 0
        integrity = conn.execute("PRAGMA integrity_check").fetchall()
        integrity = str(integrity[0][0]) if len(integrity) == 1 else "unexpected"
        if LEGACY_TABLE in tables or v2_after != info["v2_rows"] or integrity != "ok":
            conn.rollback()
            raise L1RetirementError(
                "in-transaction verification failed; DROP rolled back, nothing changed"
            )
        conn.commit()
    finally:
        conn.close()

    vacuum = "ok"
    try:
        with closing(init_production_db(path, timeout=5.0)) as vconn:
            vconn.execute("VACUUM")
    except sqlite3.Error:
        vacuum = "failed (table already dropped; space not reclaimed)"

    after = classify(path)
    manifest["after"] = {
        "legacy_present": after.get("legacy_present"),
        "v2_rows": after.get("v2_rows"),
        "integrity": after.get("integrity"),
        "vacuum": vacuum,
    }
    if (
        after.get("legacy_present")
        or after.get("v2_rows") != info["v2_rows"]
        or after.get("integrity") != "ok"
    ):
        manifest["status"] = "dropped_unverified"
        _atomic_write_json(manifest_path, manifest)
        raise L1RetirementError(
            "DROP committed but post-verification failed; snapshot retained for restore"
        )
    manifest["status"] = "completed"
    _atomic_write_json(manifest_path, manifest)
    return {
        "status": "completed",
        "changed": True,
        "txid": txid,
        "quarantine_dir": str(tx_dir),
        "manifest": manifest,
    }


def _checkpoint_and_clear_sidecars(path: Path) -> None:
    """Checkpoint any WAL content, then clear empty sidecars.

    A cleanly closed WAL database can still leave a 0-byte `-wal`
    behind (observed on Windows); that carries no data and must not
    block restore forever. Non-empty WAL content after a TRUNCATE
    checkpoint means uncheckpointed writes exist: refuse."""
    wal = Path(str(path) + "-wal")
    shm = Path(str(path) + "-shm")
    if not wal.exists() and not shm.exists():
        return
    try:
        with closing(init_production_db(path, timeout=5.0)) as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    except sqlite3.Error:
        pass
    if wal.exists() and wal.stat().st_size > 0:
        raise L1RetirementError(
            "uncheckpointed WAL content remains; stop writers and checkpoint first"
        )
    wal.unlink(missing_ok=True)
    shm.unlink(missing_ok=True)


def restore(
    db_path: str | Path, quarantine_dir: str | Path, txid: str, *, confirm_restore: bool = False
) -> dict:
    """Undo a retirement from its quarantine snapshot (fail-closed, narrow)."""
    if not confirm_restore:
        raise L1RetirementError(
            "restore requires confirm_restore=True (operator approval after review)"
        )
    path = Path(db_path)
    if path.is_symlink():
        raise L1RetirementError(f"refusing symlinked database: {path}")
    _checkpoint_and_clear_sidecars(path)
    tx_dir = Path(quarantine_dir) / txid
    manifest = _load_manifest(tx_dir / "manifest.json")
    if manifest.get("status") not in {"completed", "dropped_unverified"}:
        raise L1RetirementError(f"manifest status is not restorable: {manifest.get('status')}")
    snapshot = tx_dir / "snapshot.db"
    expected_sha = manifest["before"]["snapshot_sha256"]
    report = _bv.validate_snapshot(snapshot, expected_sha256=expected_sha, probe_table=LEGACY_TABLE)
    if not report["ok"] or report["probe_rows"] != manifest["before"]["legacy_rows"]:
        raise L1RetirementError(f"quarantine snapshot failed validation: {report}")

    current = classify(path)
    if current["status"] != "present":
        raise L1RetirementError(f"current DB unclassifiable: {current['status']}")
    if current["legacy_present"]:
        raise L1RetirementError("legacy table already present; refusing to overwrite")
    if current["v2_rows"] != manifest["after"]["v2_rows"]:
        raise L1RetirementError(
            "v2 row count changed since retirement (post-retirement writes exist); "
            "refusing file-replace restore — operator must merge manually"
        )

    tmp = path.with_name(f".{path.name}.restore-{txid}.tmp")
    _bv.snapshot_database(snapshot, tmp)
    rebuilt = classify(tmp)
    if (
        not rebuilt.get("legacy_present")
        or rebuilt.get("legacy_rows") != manifest["before"]["legacy_rows"]
        or rebuilt.get("v2_rows") != manifest["before"]["v2_rows"]
        or rebuilt.get("integrity") != "ok"
    ):
        tmp.unlink(missing_ok=True)
        raise L1RetirementError(f"rebuilt DB failed verification; original untouched: {rebuilt}")
    os.replace(tmp, path)
    try:
        dir_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    except OSError:
        pass  # best-effort dir fsync (matches coordinator limitations)
    manifest["status"] = "restored"
    manifest["restored_at"] = time.time()
    _atomic_write_json(tx_dir / "manifest.json", manifest)
    return {"status": "restored", "txid": txid, "manifest": manifest}
