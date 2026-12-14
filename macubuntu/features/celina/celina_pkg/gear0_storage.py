"""Celina AI (Celly) - Gear 0 Common Storage (Update 19)

Shared storage backend for Ollama and Edge0-35B-A3B.
The checkpoint functions cover a defined list of files, not every Celina data
store; they are not a coordinated cross-database backup or safe live restore.

Layout:
  ~/.celina/storage/
    backends/ollama/    -> Ollama-specific models, contexts, checkpoints
    backends/edge0/     -> Edge0-35B-A3B-specific models, contexts, checkpoints
    shared/             -> Cross-backend shared data (conversations, facts, goals)
    migration/          -> Backend-switch migration resources
    checkpoints/        -> Selected-file snapshots (not a complete backup)
"""

from __future__ import annotations

import fcntl
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Directory layout
# ---------------------------------------------------------------------------

STORAGE_ROOT = Path(os.environ.get("CELINA_STORAGE_DIR", Path.home() / ".celina" / "storage"))
BACKENDS_DIR = STORAGE_ROOT / "backends"
OLLAMA_DIR = BACKENDS_DIR / "ollama"
EDGE0_DIR = BACKENDS_DIR / "edge0"
SHARED_DIR = STORAGE_ROOT / "shared"
MIGRATION_DIR = STORAGE_ROOT / "migration"
CHECKPOINTS_DIR = STORAGE_ROOT / "checkpoints"

# Shared SQLite database (cross-backend, never wiped on switch)
SHARED_DB = SHARED_DIR / "celina_shared.db"

# Backend state file (tracks which backend is active, last switch time, etc.)
BACKEND_STATE_FILE = SHARED_DIR / "backend_state.json"

# File lock to prevent startup races when multiple processes initialize storage
_STORAGE_LOCK_FILE = STORAGE_ROOT / ".storage_lock"


def _acquire_storage_lock():
    """Acquire an exclusive file lock on the storage root.

    Prevents multiple processes from running initialize_storage() simultaneously
    which could corrupt databases or create inconsistent state.
    """
    STORAGE_ROOT.mkdir(parents=True, exist_ok=True)
    # This is an advisory lock for cooperating initializers, not a lock on
    # database writers or a service-stop mechanism. Keep the handle open until
    # initialization ends, and do not continue if flock itself fails.
    lock_fd = open(_STORAGE_LOCK_FILE, "a")
    locked = False
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        locked = True
    finally:
        if not locked:
            lock_fd.close()
    return lock_fd


def ensure_storage_layout() -> None:
    """Create the full storage directory tree if missing."""
    for d in [
        STORAGE_ROOT,
        BACKENDS_DIR,
        OLLAMA_DIR,
        EDGE0_DIR,
        SHARED_DIR,
        MIGRATION_DIR,
        CHECKPOINTS_DIR,
    ]:
        d.mkdir(parents=True, exist_ok=True)


def _shared_conn() -> sqlite3.Connection:
    """Get connection to the shared cross-backend SQLite database.

    Routes through sqlite_utils.init_production_db (the single production
    connection policy: WAL + synchronous=NORMAL + foreign_keys + one 30s
    busy-timeout knob). The previous inline pragmas duplicated the timeout
    knob sqlite_utils explicitly forbids and omitted foreign_keys.
    """
    ensure_storage_layout()
    from .sqlite_utils import init_production_db

    conn = init_production_db(SHARED_DB)

    # Schema comes from the migration registry (PRAGMA user_version), not four
    # inline CREATEs: an existing database keeps its rows and is stamped.
    from .schema_migrations import migrate

    migrate(conn, "gear0_storage")
    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Backend state management
# ---------------------------------------------------------------------------


def get_backend_state() -> dict[str, Any]:
    """Read state, returning defaults only when the file is absent.

    Invalid data or a read error must not silently masquerade as a valid
    default. Callers can inspect/preserve the existing file before recovery.
    """
    try:
        text = BACKEND_STATE_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {
            "active_backend": "ollama",
            "last_switch": None,
            "switch_count": 0,
            "data_preserved": True,
        }
    state = json.loads(text)
    if not isinstance(state, dict):
        raise ValueError("backend state must be a JSON object")
    return state


def set_backend_state(state: dict[str, Any]) -> None:
    """Replace backend state atomically per file; propagate write failures.

    The temporary file is private and on the same filesystem. This does not
    coordinate state updates across all writers or guarantee power-loss recovery.
    """
    if not isinstance(state, dict):
        raise ValueError("backend state must be a JSON object")
    payload = json.dumps(state, indent=2)
    SHARED_DIR.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(
        prefix=f".{BACKEND_STATE_FILE.name}.", suffix=".tmp", dir=BACKEND_STATE_FILE.parent
    )
    temp_path = Path(name)
    published = False
    try:
        handle = os.fdopen(fd, "w", encoding="utf-8")
        fd = -1  # The file object owns the descriptor after fdopen succeeds.
        with handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, BACKEND_STATE_FILE)
        published = True
    finally:
        if not published:
            if fd >= 0:
                os.close(fd)
            temp_path.unlink(missing_ok=True)


def initialize_storage() -> None:
    """Call once at Celina startup. Creates layout + writes initial backend state.

    Uses an exclusive file lock to prevent startup races when multiple processes
    initialize storage simultaneously.
    """
    with _acquire_storage_lock():
        ensure_storage_layout()
        if not BACKEND_STATE_FILE.exists():
            set_backend_state(get_backend_state())


def record_backend_switch(
    from_backend: str, to_backend: str, success: bool = True, notes: str = ""
) -> None:
    """Record a backend switch in the shared audit trail.

    Failures are logged and propagated: a silently dropped audit row reads
    exactly like a successful switch, which is how storage loss stays
    invisible. Callers that must continue despite this failure should catch
    at their own boundary.
    """
    try:
        with closing(_shared_conn()) as conn:
            conn.execute(
                "INSERT INTO backend_switches (from_backend, to_backend, success, notes) VALUES (?, ?, ?, ?)",
                (from_backend, to_backend, 1 if success else 0, notes),
            )
            conn.commit()
    except Exception:
        logging.getLogger(__name__).exception(
            "record_backend_switch failed (%s -> %s)", from_backend, to_backend
        )
        raise


# ---------------------------------------------------------------------------
# Limited checkpoint: per-database snapshots plus selected files
# ---------------------------------------------------------------------------

# Explicit shared-root file list; this does not cover every data owner or the
# separate legacy roots. Snapshots are not coordinated across writers/files.
_CHECKPOINT_DB_FILES = [
    (SHARED_DIR / "celina_shared.db", "celina_shared.db"),
    (SHARED_DIR / "habits.db", "habits.db"),
    (SHARED_DIR / "self_heal.db", "self_heal.db"),
    (SHARED_DIR / "gear0_ledger.db", "gear0_ledger.db"),
    (SHARED_DIR / "memory.db", "memory.db"),
    (SHARED_DIR / "contacts.db", "contacts.db"),
    (SHARED_DIR / "graph.db", "graph.db"),
    (SHARED_DIR / "lists.db", "lists.db"),
    (SHARED_DIR / "routines.db", "routines.db"),
    (SHARED_DIR / "iot.db", "iot.db"),
    (SHARED_DIR / "assistant.db", "assistant.db"),
]

_CHECKPOINT_JSON_FILES = [
    (SHARED_DIR / "gear0_macros.json", "gear0_macros.json"),
    (BACKEND_STATE_FILE, "backend_state.json"),
]

_CHECKPOINT_LOG_FILES = [
    (SHARED_DIR / "gear0_misses.log", "gear0_misses.log"),
]

# Limit busy/retry loops; filesystem stalls or a stuck OS cannot be bounded here.
_CHECKPOINT_BACKUP_TIMEOUT_SEC = 10.0

# Every SQLite connection in this module sets an explicit busy timeout, matching
# the rest of the gear0_* storage layer (test_critical_a_b A5). The value is the
# 50 ms SQLite default and is deliberately short: a checkpoint must stay inside
# _CHECKPOINT_BACKUP_TIMEOUT_SEC, so waiting 3 s per lock (the usual 3000 ms
# house value) would let a handful of busy cycles exhaust the deadline and turn
# a bounded failure into an unbounded one. Explicit-and-short beats implicit.
_CHECKPOINT_BUSY_TIMEOUT_MS = 50


def _snapshot_db(src: Path, dst: Path) -> None:
    """Create a consistent snapshot of a live SQLite database using the
    sqlite3.backup() API. This avoids corrupt snapshots from copying a
    live WAL-mode database file directly.
    """
    # Open read-only so a source deleted after enumeration cannot silently be
    # recreated as an empty database. Path.as_uri quotes spaces and special chars.
    # SQLite can retry indefinitely when another connection holds an exclusive
    # lock. A progress callback bounds those ordinary busy/retry cycles.
    deadline = time.monotonic() + _CHECKPOINT_BACKUP_TIMEOUT_SEC

    def progress(_status: int, _remaining: int, _total: int) -> None:
        if time.monotonic() >= deadline:
            raise TimeoutError(f"SQLite checkpoint timed out for {src.name}")

    with closing(
        sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.05)
    ) as src_conn:
        with closing(sqlite3.connect(str(dst), timeout=0.05)) as dst_conn:
            # busy_timeout is per connection, so it is set on both. journal_mode
            # is a property of the database *file*, not the connection: setting
            # WAL on the read-only source handle would fail with "attempt to
            # write a readonly database", so it is set only on the destination,
            # which is a fresh writable checkpoint file. The source keeps the
            # mode of the live database it is reading.
            src_conn.execute(f"PRAGMA busy_timeout={_CHECKPOINT_BUSY_TIMEOUT_MS}")
            dst_conn.execute("PRAGMA journal_mode=WAL")
            dst_conn.execute(f"PRAGMA busy_timeout={_CHECKPOINT_BUSY_TIMEOUT_MS}")
            src_conn.backup(dst_conn, pages=128, progress=progress, sleep=0.05)


def create_checkpoint(label: str = "pre_switch") -> str:
    """Snapshot selected files and return the new checkpoint directory.

    SQLite backup produces a consistent snapshot per database, not a single
    point-in-time snapshot across files. Missing sources are omitted. A manifest
    is published only after all selected copies succeed; an interrupted process
    can leave an unlisted, incomplete directory requiring manual cleanup.
    """
    if not isinstance(label, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", label):
        raise ValueError(
            "checkpoint label must be 1-64 ASCII letters, digits, underscores or hyphens"
        )
    ensure_storage_layout()
    ts = int(time.time())
    cp_dir = Path(tempfile.mkdtemp(prefix=f"{label}_{ts}_", dir=CHECKPOINTS_DIR))
    published = False
    try:
        copied: list[str] = []
        for src_path, name in _CHECKPOINT_DB_FILES:
            if src_path.exists():
                _snapshot_db(src_path, cp_dir / name)
                copied.append(name)

        for src_path, name in _CHECKPOINT_JSON_FILES + _CHECKPOINT_LOG_FILES:
            if src_path.exists():
                shutil.copy2(str(src_path), str(cp_dir / name))
                copied.append(name)

        manifest = {
            "label": label,
            "timestamp": ts,
            "iso_ts": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts)),
            "files": copied,
            "storage_root": str(STORAGE_ROOT),
        }
        manifest_tmp = cp_dir / ".manifest.tmp"
        manifest_tmp.write_text(json.dumps(manifest, indent=2))
        os.replace(manifest_tmp, cp_dir / "manifest.json")
        published = True
    finally:
        # On ordinary failures, discard this newly created directory only.
        # If cleanup itself fails, the directory has no published manifest.
        if not published:
            shutil.rmtree(cp_dir, ignore_errors=True)
    return str(cp_dir)


def list_checkpoints() -> list[dict[str, Any]]:
    """List all available checkpoints."""
    checkpoints = []
    if not CHECKPOINTS_DIR.exists():
        return checkpoints
    for cp_dir in sorted(CHECKPOINTS_DIR.iterdir(), reverse=True):
        manifest_file = cp_dir / "manifest.json"
        if manifest_file.exists():
            try:
                manifest = json.loads(manifest_file.read_text())
                manifest["path"] = str(cp_dir)
                checkpoints.append(manifest)
            except Exception:
                continue
    return checkpoints


def restore_checkpoint(cp_path: str) -> bool:
    """Fail closed until a coordinated, independently reviewed restore exists.

    The former implementation overwrote live SQLite databases without stopping
    writers, handling sidecars, validating snapshots, or rolling back partial
    multi-file restores. It also skipped missing files and returned success.
    This API now returns False without reading or changing the checkpoint or
    destinations. It is an intentional compatibility break for safety; there
    is no flag to bypass it. Checkpoint creation remains available, but its
    selected files do not constitute a complete Celina backup.
    """
    logging.getLogger(__name__).error(
        "Checkpoint restore is disabled: writer coordination, snapshot validation, "
        "and safe recovery are not implemented. No files were changed."
    )
    return False


# Backend-agnostic data access (never lost on switch)
# ---------------------------------------------------------------------------


def shared_save_fact(
    key: str, value: str, backend: str = "shared", confidence: float = 1.0, cloud_safe: bool = True
) -> str:
    """Save a fact to shared storage (survives backend switches)."""
    try:
        conn = _shared_conn()
        conn.execute(
            """INSERT INTO facts (key, value, backend, confidence, cloud_safe, ts)
               VALUES (?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(key) DO UPDATE SET
                   value = excluded.value,
                   backend = excluded.backend,
                   confidence = excluded.confidence,
                   cloud_safe = excluded.cloud_safe,
                   ts = datetime('now')""",
            (key, value, backend, 1 if cloud_safe else 0, confidence),
        )
        conn.commit()
        conn.close()
        return f"✓ Fact saved: {key} = {value}"
    except Exception as exc:
        return f"Failed to save fact: {exc}"


def shared_get_fact(key: str) -> str | None:
    """Retrieve a fact from shared storage."""
    try:
        conn = _shared_conn()
        row = conn.execute("SELECT value FROM facts WHERE key = ?", (key,)).fetchone()
        conn.close()
        return row[0] if row else None
    except Exception:
        return None


def shared_save_conversation(
    role: str, content: str, backend: str = "shared", cloud_safe: bool = True
) -> None:
    """Append a conversation turn to shared storage."""
    try:
        conn = _shared_conn()
        conn.execute(
            "INSERT INTO conversations (role, content, backend, cloud_safe) VALUES (?, ?, ?, ?)",
            (role, content, backend, 1 if cloud_safe else 0),
        )
        conn.commit()
        conn.close()
    except Exception:
        pass


def shared_get_recent_conversations(
    limit: int = 10, backend: str | None = None
) -> list[dict[str, Any]]:
    """Get recent conversation turns from shared storage."""
    try:
        conn = _shared_conn()
        if backend:
            rows = conn.execute(
                "SELECT role, content, backend, ts FROM conversations WHERE backend = ? ORDER BY ts DESC LIMIT ?",
                (backend, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT role, content, backend, ts FROM conversations ORDER BY ts DESC LIMIT ?",
                (limit,),
            ).fetchall()
        conn.close()
        return [{"role": r[0], "content": r[1], "backend": r[2], "ts": r[3]} for r in rows]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Backend-specific data directories
# ---------------------------------------------------------------------------


def backend_dir(backend: str) -> Path:
    """Return the directory for a specific backend."""
    if backend == "ollama":
        return OLLAMA_DIR
    if backend == "edge0":
        return EDGE0_DIR
    return SHARED_DIR


def backend_model_path(backend: str, model_name: str) -> Path:
    """Get the path for a backend-specific model file."""
    return backend_dir(backend) / "models" / model_name


def backend_context_path(backend: str, context_name: str) -> Path:
    """Get the path for a backend-specific context file."""
    return backend_dir(backend) / "contexts" / context_name


def backend_checkpoint_path(backend: str, name: str) -> Path:
    """Get the path for a backend-specific checkpoint."""
    return backend_dir(backend) / "checkpoints" / name


__all__ = [
    "EDGE0_DIR",
    "OLLAMA_DIR",
    "SHARED_DIR",
    "STORAGE_ROOT",
    "backend_checkpoint_path",
    "backend_context_path",
    "backend_dir",
    "backend_model_path",
    "create_checkpoint",
    "ensure_storage_layout",
    "get_backend_state",
    "list_checkpoints",
    "record_backend_switch",
    "restore_checkpoint",
    "set_backend_state",
    "shared_get_fact",
    "shared_get_recent_conversations",
    "shared_save_conversation",
    "shared_save_fact",
]
