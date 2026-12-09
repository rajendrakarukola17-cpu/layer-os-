"""Standalone Celina bootstrap for installed wrappers.

Legacy app/venv layout remains supported. For a managed layout, resolve one
validated release name and pass its paired paths to exec. This is not release
installation, complete service coordination, data migration, rollback, or
protection against another writer replacing a release. Keep every release in use.
The inherited shared install lock coordinates only cooperating participants.
"""
from __future__ import annotations

import fcntl
import json
import os
from pathlib import Path
import re
import stat
import sys


_MODULES = frozenset(
    {
        "celina_pkg",
        "celina_pkg.autonomy.engine",
        "celina_pkg.dbus_service",
        "celina_pkg.everyday_trainer",
        "celina_pkg.island_ui",
        "celina_pkg.keychain_login",
        "celina_pkg.kg_promoter",
        "celina_pkg.learning.self_improve",
        "celina_pkg.mcp_server",
        "celina_pkg.memory",
        "celina_pkg.memory_mcp_server",
        "celina_pkg.neural.npu_worker",
        "celina_pkg.os_events",
        "celina_pkg.proactive.daemon",
        "celina_pkg.router",
        "celina_pkg.spotlight_index",
        "celina_pkg.tools.web_watch",
        "celina_pkg.turbo_mode",
        "celina_pkg.voice",
    }
)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")


def _directory(path: Path) -> None:
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Missing or symlinked directory: {path}")


def _managed(root: Path) -> tuple[Path, Path]:
    pointer = root / "current"
    if not pointer.is_symlink():
        raise ValueError("Current release pointer is not a symlink")
    parts = os.readlink(pointer).split("/")
    if len(parts) != 2 or parts[0] != "releases" or not _ID.fullmatch(parts[1]):
        raise ValueError("Current release pointer is not a managed relative path")
    if any(os.path.lexists(root / name) for name in ("app", "venv")):
        raise ValueError("Legacy app/venv coexist with current; review migration")
    releases = root / "releases"
    _directory(releases)
    generation = releases / parts[1]
    for directory in (
        generation,
        generation / "app",
        generation / "app/celina_pkg",
        generation / "venv",
        generation / "venv/bin",
    ):
        _directory(directory)
    if os.path.lexists(generation / ".PREPARING"):
        raise ValueError("Release is incomplete")
    marker = generation / "READY.json"
    fd = os.open(marker, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
            raise ValueError("Release marker is not a small regular file")
        with os.fdopen(fd, "rb") as fh:
            fd = -1
            content = fh.read(4097)
        if len(content) > 4096:
            raise ValueError("Release marker is too large")
        meta = json.loads(content)
    finally:
        if fd >= 0:
            os.close(fd)
    if (
        not isinstance(meta, dict)
        or meta.get("format") != "celina.release.v1"
        or meta.get("id") != parts[1]
    ):
        raise ValueError("Release marker does not match current")
    config = generation / "venv/pyvenv.cfg"
    if config.is_symlink() or not config.is_file():
        raise ValueError("Release venv configuration missing")
    return generation / "app", generation / "venv"


def _root(root: Path) -> Path:
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts or os.pathsep in str(root):
        raise ValueError("Invalid Celina root path")
    _directory(root)
    return root


def resolve(root: Path) -> tuple[Path, Path]:
    root = _root(root)
    if os.path.lexists(root / "current"):
        app, venv = _managed(root)
    else:
        app, venv = root / "app", root / "venv"
        for directory in (app, app / "celina_pkg", venv, venv / "bin"):
            _directory(directory)
    main, python = app / "celina_pkg/__main__.py", venv / "bin/python"
    if main.is_symlink() or not main.is_file():
        raise ValueError("Celina app entry point is missing or symlinked")
    if not python.is_file() or not os.access(python, os.X_OK):
        raise ValueError("Celina interpreter is missing or not executable")
    return app, venv


def launch(root: Path, module: str, args: list[str]) -> None:
    if module not in _MODULES:
        raise ValueError(f"Unsupported launch module: {module!r}")
    root = _root(root)
    if os.path.lexists(root / ".install-transaction.json"):
        raise ValueError("Active or interrupted installation requires review before launch")
    # Avoid creating a lock for an obviously invalid installation. Resolve
    # again after locking because this preliminary read can race an installer.
    resolve(root)
    lock_path = root / ".install.lock"
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
    fd = os.open(lock_path, flags, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Installer lock is not a regular file")
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(f"Installer lock is busy or unavailable: {exc}") from exc
        current = os.stat(lock_path, follow_symlinks=False)
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError("Installer lock changed during acquisition")
        if os.path.lexists(root / ".install-transaction.json"):
            raise ValueError("Active or interrupted installation requires review before launch")
        app, venv = resolve(root)
        python = str(venv / "bin/python")
        env = os.environ.copy()
        env.pop("PYTHONHOME", None)
        env.pop("PYTHONUSERBASE", None)
        env["PYTHONPATH"] = str(app)
        env["PYTHONNOUSERSITE"] = "1"
        # The interpreter inherits this descriptor and holds the shared lock
        # until it closes the fd or exits. This is cooperative, not quiescence.
        os.set_inheritable(fd, True)
        os.execve(python, [python, "-P", "-m", module, *args], env)
    finally:
        os.close(fd)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: runtime_launcher.py ROOT MODULE [ARGS ...]", file=sys.stderr)
        return 2
    try:
        launch(Path(argv[0]), argv[1], argv[2:])
    except (OSError, ValueError, UnicodeError) as exc:
        print(f"Celina launch refused: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
