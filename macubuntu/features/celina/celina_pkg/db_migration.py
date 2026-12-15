"""Explicit, non-destructive SQLite snapshot copying for storage migration.

A snapshot is not a live synchronization mechanism. The cutover API is
currently disabled: an operator assertion does not prove writers stopped.
The lower-level copy helper remains available and is not a safe cutover or
coordinated backup. Merely importing this module does not migrate files.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import stat
import tempfile
import time
from pathlib import Path
from .sqlite_utils import init_production_db


def _has_destination_sidecars(destination: Path) -> bool:
    return any(
        os.path.lexists(destination.with_name(destination.name + suffix))
        for suffix in ("-wal", "-shm", "-journal")
    )


def _validate_source_sidecars(source: Path) -> None:
    journal = source.with_name(source.name + "-journal")
    if os.path.lexists(journal):
        raise ValueError("Refusing source rollback journal; manual review required")
    for suffix in ("-wal", "-shm"):
        sidecar = source.with_name(source.name + suffix)
        if sidecar.is_symlink():
            raise ValueError("Refusing symlink SQLite source sidecar")
        if os.path.lexists(sidecar) and not sidecar.is_file():
            raise ValueError("SQLite source sidecar is not a regular file")


def copy_sqlite_database(source: Path, destination: Path) -> str:
    """Copy a SQLite snapshot without replacing an existing destination.

    Return ``copied``, ``source-missing`` or ``destination-exists``. The last
    result is a conflict even on repeat calls: the caller must decide whether
    an existing destination is the one it intended to use. The source remains.
    """
    source, destination = Path(source), Path(destination)
    if (
        os.path.lexists(destination)
        or os.path.lexists(_receipt_path(destination))
        or _has_destination_sidecars(destination)
    ):
        return "destination-exists"
    if source.is_symlink():
        raise ValueError("Refusing symlink SQLite source")
    if not source.exists():
        return "source-missing"
    if not source.is_file():
        raise ValueError("SQLite source is not a regular file")
    _validate_source_sidecars(source)

    destination.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    fd, name = tempfile.mkstemp(
        prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent
    )
    os.close(fd)
    temporary = Path(name)
    try:
        deadline = time.monotonic() + 10.0

        def progress(_status: int, _remaining: int, _total: int) -> None:
            if time.monotonic() > deadline:
                raise TimeoutError("SQLite snapshot timed out")

        source_uri = source.absolute().as_uri() + "?mode=ro"
        src = sqlite3.connect(source_uri, uri=True, timeout=5.0)
        try:
            dst = init_production_db(temporary, timeout=5.0)
            try:
                src.backup(dst, pages=128, progress=progress, sleep=0.05)
                dst.commit()
            finally:
                dst.close()
        finally:
            src.close()
        # Detect ordinary conflicts that appeared during the snapshot. This
        # check and publication are not atomic against competing processes.
        if os.path.lexists(_receipt_path(destination)) or _has_destination_sidecars(destination):
            return "destination-exists"
        try:
            os.link(temporary, destination)
        except FileExistsError:
            return "destination-exists"
        return "copied"
    finally:
        temporary.unlink(missing_ok=True)


def _receipt_path(destination: Path) -> Path:
    return destination.with_name(destination.name + ".cutover.json")


# Real v1 receipts are small: two paths and two fixed-size fingerprints.
# This limit may reject unusually large legacy receipts; preserve them for review.
_MAX_RECEIPT_BYTES = 65_536


def _file_metadata(info: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return (
        info.st_mode,
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _opened_regular_file(path: Path) -> int:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    opened = False
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Expected a regular file")
        opened = True
        return fd
    finally:
        if not opened:
            os.close(fd)


def _unchanged_open_file(path: Path, fd: int, initial: os.stat_result) -> None:
    after = os.fstat(fd)
    current = os.stat(path, follow_symlinks=False)
    if (
        not stat.S_ISREG(current.st_mode)
        or _file_metadata(initial) != _file_metadata(after)
        or _file_metadata(initial) != _file_metadata(current)
    ):
        raise ValueError("File changed during inspection")


def _source_state(source: Path) -> list[list[int | str] | None]:
    """Hash a source and WAL with ordinary change detection, not a snapshot.

    Hashing is not resource-bounded for large files or stalled filesystems.
    This does not stop writers or eliminate ancestor/path replacement races.
    """
    _validate_source_sidecars(source)
    state: list[list[int | str] | None] = []
    for path in (source, source.with_name(source.name + "-wal")):
        try:
            fd = _opened_regular_file(path)
        except FileNotFoundError:
            state.append(None)
            continue
        try:
            info = os.fstat(fd)
            with os.fdopen(fd, "rb", closefd=False) as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            _unchanged_open_file(path, fd, info)
            state.append(
                [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, digest]
            )
        finally:
            os.close(fd)
    return state


def _load_receipt(path: Path) -> tuple[object, tuple[int, int, int, int, int, int]]:
    fd = _opened_regular_file(path)
    try:
        info = os.fstat(fd)
        if info.st_size > _MAX_RECEIPT_BYTES:
            raise ValueError("Receipt exceeds the inspection limit")
        data = bytearray()
        while len(data) <= _MAX_RECEIPT_BYTES:
            piece = os.read(fd, _MAX_RECEIPT_BYTES + 1 - len(data))
            if not piece:
                break
            data.extend(piece)
        if len(data) > _MAX_RECEIPT_BYTES:
            raise ValueError("Receipt exceeds the inspection limit")
        _unchanged_open_file(path, fd, info)
    finally:
        os.close(fd)

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate receipt key")
            result[key] = value
        return result

    return json.loads(data.decode("utf-8"), object_pairs_hook=unique), _file_metadata(info)


def _valid_fingerprint(value: object, *, optional: bool) -> bool:
    if value is None:
        return optional
    return (
        isinstance(value, list)
        and len(value) == 6
        and all(type(item) is int for item in value[:5])
        and all(item >= 0 for item in value[:3])
        and isinstance(value[5], str)
        and re.fullmatch(r"[0-9a-f]{64}", value[5]) is not None
    )


def _receipt_matches(source: Path, destination: Path) -> bool:
    try:
        receipt_path = _receipt_path(destination)
        receipt, receipt_metadata = _load_receipt(receipt_path)
        if (
            not isinstance(receipt, dict)
            or set(receipt)
            != {"version", "source", "destination", "device", "inode", "source_state"}
            or type(receipt["version"]) is not int
            or receipt["version"] != 1
            or receipt["source"] != str(source.absolute())
            or receipt["destination"] != str(destination.absolute())
            or type(receipt["device"]) is not int
            or receipt["device"] < 0
            or type(receipt["inode"]) is not int
            or receipt["inode"] < 0
            or not isinstance(receipt["source_state"], list)
            or len(receipt["source_state"]) != 2
            or not _valid_fingerprint(receipt["source_state"][0], optional=False)
            or not _valid_fingerprint(receipt["source_state"][1], optional=True)
        ):
            return False
        info = os.stat(destination, follow_symlinks=False)
        if not stat.S_ISREG(info.st_mode) or (info.st_dev, info.st_ino) != (
            receipt["device"],
            receipt["inode"],
        ):
            return False
        if _source_state(source) != receipt["source_state"]:
            return False
        after = os.stat(destination, follow_symlinks=False)
        receipt_after = os.stat(receipt_path, follow_symlinks=False)
        return (
            stat.S_ISREG(after.st_mode)
            and _file_metadata(after) == _file_metadata(info)
            and stat.S_ISREG(receipt_after.st_mode)
            and _file_metadata(receipt_after) == receipt_metadata
        )
    except (OSError, UnicodeError, ValueError, RecursionError):
        return False


def resolve_database_path(source: Path, destination: Path) -> Path:
    """Refuse a legacy-to-new path switch unless a matching cutover was recorded."""
    source, destination = Path(source), Path(destination)
    if source.is_symlink() or destination.is_symlink():
        raise PermissionError("Database cutover cannot use symlinks")
    if not os.path.lexists(source) and _has_destination_sidecars(source):
        raise PermissionError("Database cutover has orphan legacy sidecar")
    if os.path.lexists(destination) and not destination.is_file():
        raise PermissionError("Database destination is not a regular file")
    if not os.path.lexists(destination):
        if _has_destination_sidecars(destination):
            raise PermissionError("Database cutover has orphan destination sidecar")
        if os.path.lexists(_receipt_path(destination)):
            raise PermissionError("Database cutover has orphan receipt")
    if os.path.lexists(source) and not _receipt_matches(source, destination):
        raise PermissionError(
            "Database cutover required; automatic cutover is disabled pending reviewed migration"
        )
    return destination


def complete_cutover(source: Path, destination: Path, *, writers_stopped: bool) -> str:
    """Refuse cutover until writers, recovery and ownership are coordinated.

    The former boolean was only an operator assertion and did not establish
    quiescence or crash-safe migration. Do not inspect either path or write
    anything, even when the flag is true. Existing receipts are unchanged.
    """
    raise PermissionError("Database cutover is disabled pending coordinated migration and recovery")
