"""Incomplete cooperating-writer gate; only selected runtime paths participate.

A shared lease allows cooperating writers to coexist; an exclusive lease lets a
future coordinator detect and exclude those writers. Non-cooperating processes,
legacy services, open SQLite connections and arbitrary filesystem writers are
invisible to this lock. No current production operation is authorized by it.
"""

from __future__ import annotations

from contextlib import contextmanager
import errno
import fcntl
import os
from pathlib import Path
import stat
from typing import Iterator


class WriterGateBusy(RuntimeError):
    """A cooperating writer or maintenance operation currently holds the gate."""


def _checked_root(root: Path) -> Path:
    path = Path(root)
    if not path.is_absolute() or ".." in path.parts or path.is_symlink() or not path.is_dir():
        raise ValueError("Writer gate root must be an existing absolute non-symlink directory")
    return path


@contextmanager
def _lease(root: Path, mode: int) -> Iterator[None]:
    root = _checked_root(root)
    lock_path = root / ".writers.lock"
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd = os.open(lock_path, flags, 0o600)
    try:
        lock_stat = os.fstat(fd)
        if (
            not stat.S_ISREG(lock_stat.st_mode)
            or lock_stat.st_uid != os.geteuid()
            or lock_stat.st_nlink != 1
            or lock_stat.st_mode & 0o077
        ):
            raise ValueError(
                "Writer gate must be a private, single-link regular file owned by this user"
            )
        try:
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EACCES):
                raise WriterGateBusy("Cooperating writer gate is already held") from exc
            raise
        current = os.stat(lock_path, follow_symlinks=False)
        if (current.st_dev, current.st_ino) != (lock_stat.st_dev, lock_stat.st_ino):
            raise ValueError("Writer gate lock path changed while acquiring the lock")
        yield
    finally:
        # Closing releases this descriptor's flock. Forked children may retain a
        # duplicate until they close/exec/exit. Never unlink the stable lockfile.
        os.close(fd)


def writer_lease(root: Path):
    """Acquire a nonblocking shared lease for a cooperating writer's lifetime."""
    return _lease(root, fcntl.LOCK_SH)


def maintenance_lease(root: Path):
    """Acquire an exclusive lease only if no cooperating writer holds one."""
    return _lease(root, fcntl.LOCK_EX)
