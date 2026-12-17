"""Validate and copy a plugin directory. No plugin code is ever executed."""

from __future__ import annotations

import os
import shutil
import stat
import tempfile
from pathlib import Path

from .manifest import ManifestError, PluginManifest

ALLOWED_SUFFIXES = frozenset({".json", ".py", ".md", ".txt"})

_NOFOLLOW = getattr(os, "O_NOFOLLOW", None)
_DIR_FLAGS = (
    os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | (_NOFOLLOW or 0) | getattr(os, "O_CLOEXEC", 0)
)
_FILE_FLAGS = (
    os.O_RDONLY | (_NOFOLLOW or 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
)


def _metadata(info: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return (
        info.st_mode,
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _validate_source(src: Path) -> PluginManifest:
    manifest_path = src / "plugin.json"
    if not manifest_path.is_file():
        raise ManifestError(f"missing plugin.json in {src}")
    manifest = PluginManifest.load(manifest_path)
    for entry in src.rglob("*"):
        rel = entry.relative_to(src)
        if ".." in rel.parts:
            raise ManifestError(f"path traversal in plugin: {rel}")
        if entry.is_symlink():
            raise ManifestError(f"symlink not allowed in plugin: {rel}")
        if entry.is_file() and entry.suffix not in ALLOWED_SUFFIXES:
            raise ManifestError(f"file type not allowed in plugin: {rel}")
    return manifest


def _copy_file_at(source_fd: int, name: str, info: os.stat_result, destination: Path) -> None:
    """Copy one regular file without following a replacement symlink."""
    if Path(name).suffix not in ALLOWED_SUFFIXES:
        raise ManifestError(f"file type not allowed in plugin: {name}")
    if not stat.S_ISREG(info.st_mode):
        raise ManifestError(f"plugin entry is not a regular file: {name}")

    try:
        input_fd = os.open(name, _FILE_FLAGS, dir_fd=source_fd)
    except OSError as exc:
        raise ManifestError(f"cannot safely open plugin file {name}: {exc}") from exc

    try:
        opened = os.fstat(input_fd)
        if not stat.S_ISREG(opened.st_mode) or _metadata(opened) != _metadata(info):
            raise ManifestError(f"plugin file changed before copying: {name}")
        if opened.st_nlink != 1:
            raise ManifestError(f"hard-linked plugin files are not allowed: {name}")

        output_fd = os.open(
            destination,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
            0o600,
        )
        try:
            remaining = opened.st_size
            while remaining:
                chunk = os.read(input_fd, min(1024 * 1024, remaining))
                if not chunk:
                    raise ManifestError(f"plugin file became shorter while copying: {name}")
                remaining -= len(chunk)
                view = memoryview(chunk)
                while view:
                    written = os.write(output_fd, view)
                    if written <= 0:
                        raise OSError("short write while installing plugin")
                    view = view[written:]
            if os.read(input_fd, 1):
                raise ManifestError(f"plugin file grew while copying: {name}")
            os.fchmod(output_fd, stat.S_IMODE(opened.st_mode) & 0o777)
        finally:
            os.close(output_fd)

        after_fd = os.fstat(input_fd)
        after_name = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
        if _metadata(after_fd) != _metadata(opened) or _metadata(after_name) != _metadata(opened):
            raise ManifestError(f"plugin file changed while copying: {name}")
    finally:
        os.close(input_fd)


def _copy_directory_at(source_fd: int, destination: Path) -> None:
    """Copy a directory tree using no-follow descriptors and reject mutation."""
    before = os.fstat(source_fd)
    if not stat.S_ISDIR(before.st_mode):
        raise ManifestError("plugin source entry is not a directory")
    names = sorted(os.listdir(source_fd))

    for name in names:
        try:
            info = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
        except OSError as exc:
            raise ManifestError(f"plugin entry changed before copying: {name}") from exc
        target = destination / name

        if stat.S_ISREG(info.st_mode):
            _copy_file_at(source_fd, name, info, target)
            continue
        if stat.S_ISDIR(info.st_mode):
            try:
                child_fd = os.open(name, _DIR_FLAGS, dir_fd=source_fd)
            except OSError as exc:
                raise ManifestError(f"cannot safely open plugin directory {name}: {exc}") from exc
            try:
                opened = os.fstat(child_fd)
                if _metadata(opened) != _metadata(info):
                    raise ManifestError(f"plugin directory changed before copying: {name}")
                target.mkdir(mode=0o700)
                _copy_directory_at(child_fd, target)
                after = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
                if _metadata(after) != _metadata(opened):
                    raise ManifestError(f"plugin directory changed while copying: {name}")
            finally:
                os.close(child_fd)
            continue
        raise ManifestError(f"symlinks and special files are not allowed in plugins: {name}")

    if sorted(os.listdir(source_fd)) != names or _metadata(os.fstat(source_fd)) != _metadata(
        before
    ):
        raise ManifestError("plugin directory changed while copying")


def _copy_source(src: Path, staging: Path) -> None:
    """Copy the validated source tree without following links or special files."""
    if _NOFOLLOW is None:
        raise ManifestError("safe plugin installation requires OS no-follow file opens")
    try:
        source_fd = os.open(src, _DIR_FLAGS)
    except OSError as exc:
        raise ManifestError(f"cannot safely open plugin source {src}: {exc}") from exc
    try:
        _copy_directory_at(source_fd, staging)
    finally:
        os.close(source_fd)


def install_plugin(src: Path, dest_root: Path) -> Path:
    """Copy a validated plugin into ``dest_root/<id>`` atomically."""
    src = Path(src)
    manifest = _validate_source(src)
    dest_root = Path(dest_root)
    dest_root.mkdir(parents=True, exist_ok=True)
    target = dest_root / manifest.id
    if target.exists():
        raise FileExistsError(f"plugin already installed: {target}")
    staging = Path(tempfile.mkdtemp(dir=dest_root, prefix=".plugin-"))
    try:
        _copy_source(src, staging)
        copied_manifest = PluginManifest.load(staging / "plugin.json")
        if copied_manifest != manifest:
            raise ManifestError("plugin manifest changed during installation")
        staging.replace(target)
    except BaseException:
        # `staging` is the private directory created above under dest_root;
        # cleanup is scoped to that generated path, never to plugin input.
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return target
