"""Experimental atomic release-pointer primitive; not wired to the installer.

A caller can select one already-prepared app/venv pair through one symlink.
This does NOT stop services or writers, build or verify a virtual environment,
coordinate wrappers, migrate a legacy install, authorize database downgrade,
authenticate files, or make a release tree crash durable. Do not use it for a
real upgrade until those missing protocols are implemented and validated.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
from typing import Iterator


_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}\Z")
_MARKER_FORMAT = "celina.release.v1"


class ReleaseLayoutError(ValueError):
    """A candidate or current release does not have the expected layout."""


class SwitchDurabilityUncertain(RuntimeError):
    """The pointer was replaced but the subsequent directory sync failed."""


@dataclass(frozen=True)
class Release:
    name: str
    path: Path
    app: Path
    venv: Path


@dataclass(frozen=True)
class ActivationResult:
    previous: Release | None
    current: Release


def _check_id(name: str) -> None:
    if not isinstance(name, str) or _ID.fullmatch(name) is None:
        raise ReleaseLayoutError(f"Invalid release id: {name!r}")


def _check_root(root: Path) -> Path:
    root = Path(root)
    if not root.is_absolute() or ".." in root.parts:
        raise ReleaseLayoutError("Release root must be an absolute path without '..'")
    if root.is_symlink() or not root.is_dir():
        raise ReleaseLayoutError("Release root must be an existing non-symlink directory")
    releases = root / "releases"
    if releases.is_symlink() or not releases.is_dir():
        raise ReleaseLayoutError("Release directory must be an existing non-symlink directory")
    return root


def _release(root: Path, name: str) -> Release:
    _check_id(name)
    path = root / "releases" / name
    if os.path.lexists(path / ".PREPARING"):
        raise ReleaseLayoutError(f"Release preparation is incomplete: {name!r}")
    app = path / "app"
    pkg = app / "celina_pkg"
    venv = path / "venv"
    bin_dir = venv / "bin"
    for directory in (path, app, pkg, venv, bin_dir):
        if directory.is_symlink() or not directory.is_dir():
            raise ReleaseLayoutError(f"Missing or symlinked release directory: {directory}")
    main = pkg / "__main__.py"
    python = bin_dir / "python"
    venv_config = venv / "pyvenv.cfg"
    if venv_config.is_symlink() or not venv_config.is_file():
        raise ReleaseLayoutError(f"Missing venv configuration: {venv_config}")
    if main.is_symlink() or not main.is_file():
        raise ReleaseLayoutError(f"Missing release entry point: {main}")
    # Venv interpreters normally use symlinks, sometimes to the system Python.
    if not python.is_file() or not os.access(python, os.X_OK):
        raise ReleaseLayoutError(f"Missing executable release interpreter: {python}")
    marker = path / "READY.json"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(marker, flags)
        with os.fdopen(fd, "rb") as stream:
            meta = os.fstat(stream.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_size > 4096:
                raise ReleaseLayoutError("Release marker is not a small regular file")
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ReleaseLayoutError("Release marker is too large")
        info = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReleaseLayoutError(f"Release marker is missing or invalid: {marker}") from exc
    if not isinstance(info, dict) or info.get("format") != _MARKER_FORMAT or info.get("id") != name:
        raise ReleaseLayoutError(f"Release marker does not match {name!r}")
    return Release(name=name, path=path, app=app, venv=venv)


def _read_current(root: Path) -> Release | None:
    current = root / "current"
    if not os.path.lexists(current):
        return None
    if not current.is_symlink():
        raise ReleaseLayoutError("Existing current path is not a symlink; refusing replacement")
    target = os.readlink(current)
    parts = target.split("/")
    if len(parts) != 2 or parts[0] != "releases":
        raise ReleaseLayoutError("Current pointer is not a managed relative release path")
    return _release(root, parts[1])


def resolve_active(root: Path) -> Release | None:
    """Read the pointer once and return a paired app/venv release path.

    Pin the returned release path for the lifetime of a launched process. This
    assumes prepared release trees remain unchanged and are not deleted.
    """
    return _read_current(_check_root(root))


@contextmanager
def _install_lock(root: Path) -> Iterator[None]:
    # Same stable lock as the existing standalone Celina installer.
    flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(root / ".install.lock", flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ReleaseLayoutError("Install lock is not a regular file")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def _sync_directory(fd: int) -> None:
    os.fsync(fd)


def _replace_current(root_fd: int, temporary: str) -> None:
    os.replace(temporary, "current", src_dir_fd=root_fd, dst_dir_fd=root_fd)


def activate(root: Path, name: str) -> ActivationResult:
    """Atomically select an already-prepared pair; retain all release trees.

    This primitive alone is not an upgrade or safe rollback. If directory sync
    fails after replacement, report an uncertain durability state without trying
    to roll back or deleting either generation. The caller must inspect current.
    """
    _check_id(name)
    root = _check_root(root)
    with _install_lock(root):
        return _activate_locked(root, name)


def _activate_locked(root: Path, name: str) -> ActivationResult:
    """activate() body; caller must hold ``_install_lock(root)``.

    ``root`` must already have passed ``_check_root``. Splitting this
    out lets a caller that already holds the install lock for a wider
    transaction (e.g. admission maintenance exclusion) flip the
    pointer without re-acquiring it — flock on a second descriptor
    would conflict even within one process.
    """
    # The old installer publishes directly into these paths. Creating a
    # pointer beside them does not migrate their consumers, and must not
    # look like a successful upgrade. An eventual migration needs its own
    # stopped-service and crash-recovery protocol.
    for legacy in (root / "app", root / "venv"):
        if os.path.lexists(legacy):
            raise ReleaseLayoutError(f"Refusing implicit legacy layout adoption: {legacy}")
    candidate = _release(root, name)
    previous = _read_current(root)
    if previous is not None and previous.name == name:
        return ActivationResult(previous=previous, current=candidate)
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    root_fd = os.open(root, flags)
    temporary = f".current.{secrets.token_hex(16)}.tmp"
    created = False
    try:
        os.symlink(f"releases/{name}", temporary, dir_fd=root_fd)
        created = True
        _sync_directory(root_fd)
        _replace_current(root_fd, temporary)
        try:
            _sync_directory(root_fd)
        except OSError as exc:
            raise SwitchDurabilityUncertain(
                "Current pointer was replaced but directory sync failed; inspect current before retry"
            ) from exc
    finally:
        if created:
            try:
                os.unlink(temporary, dir_fd=root_fd)
            except FileNotFoundError:
                pass
        os.close(root_fd)
    return ActivationResult(previous=previous, current=candidate)
