"""Linux directory-name exchanges for Celina app and early venv recovery.

These are NOT a transactional install: wrappers, units, data and running
processes are not completely coordinated, and copied venvs may be inconsistent.
The caller must serialize cooperating installers and retain both paths on every
outcome, including errors and process death. No non-atomic fallback is used
when renameat2 or filesystem support is unavailable.
"""
from __future__ import annotations

import ctypes
import errno
import os
from pathlib import Path
import stat
import sys

_RENAME_NOREPLACE = 1
_RENAME_EXCHANGE = 2


def _renameat2(dir_fd: int, old: str, new: str, flags: int) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    try:
        rename = libc.renameat2
    except AttributeError as exc:
        raise OSError(errno.ENOSYS, "renameat2 is not available") from exc
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(dir_fd, os.fsencode(old), dir_fd, os.fsencode(new), flags) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))


def publish(stage: Path, app: Path) -> None:
    """Atomically publish stage beside app; an old app remains at stage.

    Directory fsync is attempted after the exchange. If it fails, publication
    may already have happened; the caller must inspect both paths and never
    delete either. Full release-tree durability is not established.
    """
    stage, app = Path(stage), Path(app)
    if (
        not stage.is_absolute()
        or not app.is_absolute()
        or ".." in stage.parts
        or ".." in app.parts
        or stage.parent != app.parent
        or not stage.name.startswith(".app-publication.")
        or app.name != "app"
    ):
        raise ValueError("App and publication stage must be sibling managed paths")
    fd = os.open(stage.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        stage_stat = os.stat(stage.name, dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISDIR(stage_stat.st_mode):
            raise ValueError("Publication stage must be a non-symlink directory")
        try:
            app_stat = os.stat(app.name, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            flags = _RENAME_NOREPLACE
        else:
            if not stat.S_ISDIR(app_stat.st_mode):
                raise ValueError("Existing app must be a non-symlink directory")
            flags = _RENAME_EXCHANGE
        _renameat2(fd, stage.name, app.name, flags)
        try:
            os.fsync(fd)
        except OSError as exc:
            raise RuntimeError("App name changed but directory sync failed; inspect both paths") from exc
    finally:
        os.close(fd)


def restore_venv(snapshot: Path, venv: Path) -> None:
    """Exchange a copied snapshot with the live venv, retaining the changed tree.

    This is a best-effort early-failure recovery primitive. It does not establish
    that the copy was consistent, stop other processes, roll back external links
    or data, or restore an app after publication. An fsync error after the rename
    leaves the outcome uncertain; callers must retain and inspect both paths.
    """
    snapshot, venv = Path(snapshot), Path(venv)
    holder = snapshot.parent
    if (
        not snapshot.is_absolute()
        or not venv.is_absolute()
        or ".." in snapshot.parts
        or ".." in venv.parts
        or snapshot.name != "venv"
        or not holder.name.startswith(".venv-backup.")
        or holder.parent != venv.parent
        or venv.name != "venv"
    ):
        raise ValueError("Venv snapshot must be under a sibling managed backup directory")
    root_fd = os.open(venv.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    holder_fd = -1
    try:
        holder_fd = os.open(holder.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=root_fd)
        for parent_fd in (root_fd, holder_fd):
            info = os.stat("venv", dir_fd=parent_fd, follow_symlinks=False)
            if not stat.S_ISDIR(info.st_mode):
                raise ValueError("Both venv paths must be non-symlink directories")
        _renameat2(root_fd, f"{holder.name}/venv", "venv", _RENAME_EXCHANGE)
        try:
            os.fsync(holder_fd)
            os.fsync(root_fd)
        except OSError as exc:
            raise RuntimeError("Venv names changed but directory sync failed; inspect both paths") from exc
    finally:
        if holder_fd >= 0:
            os.close(holder_fd)
        os.close(root_fd)


def main(argv: list[str]) -> int:
    try:
        if len(argv) != 2:
            print("usage: atomic_app_publish.py STAGED_APP APP", file=sys.stderr)
            return 2
        publish(Path(argv[0]), Path(argv[1]))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Publication or venv restoration failed or durability uncertain: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
