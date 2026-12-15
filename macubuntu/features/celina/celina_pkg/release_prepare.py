"""Experimental preparation of a separate release; not used by the installer.

This builds at the final generation path so venv scripts are not relocated.
It does not activate the release, stop services or writers, preserve all legacy
configuration, authenticate source files, verify real runtime behavior, or
provide crash-durable upgrade/rollback. Failed generations are retained for
review and must not be assumed usable. Do not run on an existing installation
until the complete migration and recovery protocol has been reviewed.
"""

from __future__ import annotations

import fnmatch
import json
import os
from pathlib import Path
import stat
import subprocess

from . import release_switch


def _source_tree_has_no_symlinks(root: Path) -> None:
    if root.is_symlink() or not root.is_dir():
        raise ValueError(f"Source tree must be a non-symlink directory: {root}")

    def fail_walk(error: OSError) -> None:
        raise error

    for current, dirs, files in os.walk(root, followlinks=False, onerror=fail_walk):
        for name in dirs + files:
            item = Path(current) / name
            mode = item.lstat().st_mode
            if stat.S_ISLNK(mode):
                raise ValueError(f"Source tree contains a symlink: {item}")
            if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError(f"Source tree contains a special, non-regular entry: {item}")


_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
_FILE_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


def _metadata(info: os.stat_result) -> tuple[int, int, int, int, int, int]:
    return (
        info.st_mode,
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _copy_regular_at(parent_fd: int, name: str, destination: Path) -> None:
    """Copy one no-follow regular source entry with ordinary change detection."""
    before = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode):
        raise ValueError(f"Source entry is not a regular file: {name}")
    source_fd = os.open(name, _FILE_FLAGS, dir_fd=parent_fd)
    try:
        opened = os.fstat(source_fd)
        if not stat.S_ISREG(opened.st_mode) or _metadata(opened) != _metadata(before):
            raise ValueError(f"Source file changed before copying: {name}")
        output_fd = os.open(
            destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
        )
        try:
            remaining = opened.st_size
            while remaining:
                piece = os.read(source_fd, min(1024 * 1024, remaining))
                if not piece:
                    raise ValueError(f"Source file became shorter during copying: {name}")
                remaining -= len(piece)
                view = memoryview(piece)
                while view:
                    written = os.write(output_fd, view)
                    if written <= 0:
                        raise OSError("Short write while staging release")
                    view = view[written:]
            if os.read(source_fd, 1):
                raise ValueError(f"Source file grew or has an unreliable size: {name}")
            os.fchmod(output_fd, stat.S_IMODE(opened.st_mode) & 0o777)
        finally:
            os.close(output_fd)
        after_fd = os.fstat(source_fd)
        after_name = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if _metadata(after_fd) != _metadata(opened) or _metadata(after_name) != _metadata(opened):
            raise ValueError(f"Source file changed during copying: {name}")
    finally:
        os.close(source_fd)


def _copy_visible_names(names: list[str]) -> list[str]:
    return [
        name
        for name in names
        if not (
            name == "__pycache__"
            or fnmatch.fnmatchcase(name, "*.pyc")
            or fnmatch.fnmatchcase(name, "*.pyo")
        )
    ]


def _copy_directory_contents(source_fd: int, destination: Path) -> None:
    before = os.fstat(source_fd)
    if not stat.S_ISDIR(before.st_mode):
        raise ValueError("Source tree entry is not a directory")
    initial_names = sorted(os.listdir(source_fd))
    for name in initial_names:
        if (
            name == "__pycache__"
            or fnmatch.fnmatchcase(name, "*.pyc")
            or fnmatch.fnmatchcase(name, "*.pyo")
        ):
            continue
        info = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
        target = destination / name
        if stat.S_ISREG(info.st_mode):
            _copy_regular_at(source_fd, name, target)
        elif stat.S_ISDIR(info.st_mode):
            child_fd = os.open(name, _DIR_FLAGS, dir_fd=source_fd)
            try:
                opened = os.fstat(child_fd)
                if _metadata(info) != _metadata(opened):
                    raise ValueError(f"Source directory changed before copying: {name}")
                target.mkdir(mode=0o700)
                _copy_directory_contents(child_fd, target)
                after = os.stat(name, dir_fd=source_fd, follow_symlinks=False)
                if _metadata(after) != _metadata(opened):
                    raise ValueError(f"Source directory changed during copying: {name}")
            finally:
                os.close(child_fd)
        else:
            raise ValueError(f"Source entry is not a regular file or directory: {name}")
    # A new entry created during the copy may leave the directory's size and
    # timestamps unchanged (reproduced in fixtures), so metadata alone can
    # miss it and stage an incomplete tree as ready. Re-listing and comparing
    # the visible entry set catches additions/removals during this copy.
    # This narrows, but does not close, the race: an entry added after this
    # final listing is still not detected. That residual is why this remains
    # an unintegrated prototype, not an atomic snapshot.
    if _copy_visible_names(sorted(os.listdir(source_fd))) != _copy_visible_names(initial_names):
        raise ValueError("Source directory changed during copying")
    if _metadata(os.fstat(source_fd)) != _metadata(before):
        raise ValueError("Source directory changed during copying")


def _copy_source_tree(source: Path, destination: Path) -> None:
    source_fd = os.open(source, _DIR_FLAGS)
    try:
        opened = os.fstat(source_fd)
        if _metadata(os.stat(source, follow_symlinks=False)) != _metadata(opened):
            raise ValueError("Source tree changed before copying")
        destination.mkdir(mode=0o700)
        _copy_directory_contents(source_fd, destination)
        if _metadata(os.fstat(source_fd)) != _metadata(opened) or _metadata(
            os.stat(source, follow_symlinks=False)
        ) != _metadata(opened):
            raise ValueError("Source tree changed during copying")
    finally:
        os.close(source_fd)


def _copy_source_file(source: Path, destination: Path) -> None:
    parent_fd = os.open(source.parent, _DIR_FLAGS)
    try:
        opened = os.fstat(parent_fd)
        if _metadata(os.stat(source.parent, follow_symlinks=False)) != _metadata(opened):
            raise ValueError("Source parent changed before copying")
        _copy_regular_at(parent_fd, source.name, destination)
        if _metadata(os.fstat(parent_fd)) != _metadata(opened) or _metadata(
            os.stat(source.parent, follow_symlinks=False)
        ) != _metadata(opened):
            raise ValueError("Source parent changed during copying")
    finally:
        os.close(parent_fd)


def prepare(
    root: Path,
    name: str,
    source: Path,
    *,
    python_executable: Path,
    registry_path: Path | None = None,
) -> release_switch.Release:
    """Create a fresh, unactivated generation using a hash-pinned lockfile.

    The Python executable, source and optional registry are supplied explicitly.
    A real pip invocation may access the network. ``--system-site-packages``
    matches the current installer but means the complete runtime is not pinned.
    Special source entries and some copy-time mutations are refused. Checks
    do not provide an authenticated snapshot or complete race defense. This
    function never deletes a failed generation or switches ``current``.
    """
    release_switch._check_id(name)
    root = release_switch._check_root(root)
    if os.pathsep in str(root):
        raise ValueError("Release app path would contain the PYTHONPATH separator")
    source, python_executable = Path(source), Path(python_executable)
    if not source.is_absolute() or not python_executable.is_absolute():
        raise ValueError("Source and Python executable must be absolute paths")
    if not python_executable.is_file() or not os.access(python_executable, os.X_OK):
        raise ValueError("Python executable is missing or not executable")
    lockfile = source / "requirements.lock"
    if lockfile.is_symlink() or not lockfile.is_file():
        raise ValueError("A regular requirements.lock is required")
    trees = ("celina_pkg", "celina_hardware", "config")
    for tree in trees:
        _source_tree_has_no_symlinks(source / tree)
    registry = Path(registry_path) if registry_path is not None else source / "models/models.yaml"
    if not registry.is_absolute() or registry.is_symlink() or not registry.is_file():
        raise ValueError("Model registry must be an absolute non-symlink regular file")

    with release_switch._install_lock(root):
        generation = root / "releases" / name
        os.mkdir(generation, 0o700)  # exclusive: never overwrite existing state
        preparing = generation / ".PREPARING"
        preparing.touch(mode=0o600, exist_ok=False)
        app = generation / "app"
        app.mkdir(mode=0o700)
        for tree in trees:
            _copy_source_tree(source / tree, app / tree)
        (app / "models").mkdir(mode=0o700)
        _copy_source_file(registry, app / "models/models.yaml")
        locked_requirements = generation / "requirements.lock"
        _copy_source_file(lockfile, locked_requirements)

        venv = generation / "venv"
        clean_env = {key: value for key, value in os.environ.items() if not key.startswith("PIP_")}
        for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONUSERBASE", "VIRTUAL_ENV"):
            clean_env.pop(key, None)
        clean_env["PYTHONDONTWRITEBYTECODE"] = "1"
        clean_env["PYTHONNOUSERSITE"] = "1"
        clean_env["PIP_NO_INPUT"] = "1"
        clean_env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        clean_env["PIP_CONFIG_FILE"] = os.devnull
        subprocess.run(
            [str(python_executable), "-m", "venv", "--system-site-packages", str(venv)],
            env=clean_env,
            check=True,
            timeout=600,
        )
        py = venv / "bin/python"
        venv_config = venv / "pyvenv.cfg"
        if (
            venv_config.is_symlink()
            or not venv_config.is_file()
            or not py.is_file()
            or not os.access(py, os.X_OK)
        ):
            raise ValueError("Created venv is missing its configuration or interpreter")
        # Prevent an ordinary misconfigured venv from sending pip into a
        # different prefix. This self-report is not executable authentication.
        subprocess.run(
            [
                str(py),
                "-P",
                "-c",
                "import os,sys; assert os.path.samefile(sys.prefix, sys.argv[1])",
                str(venv),
            ],
            env=clean_env,
            check=True,
            timeout=60,
        )
        subprocess.run(
            [str(py), "-m", "pip", "install", "--require-hashes", "-r", str(locked_requirements)],
            env=clean_env,
            check=True,
            timeout=3600,
        )
        app_env = dict(clean_env, PYTHONPATH=str(app))
        for statement in (
            "import celina_pkg.router",
            "from celina_pkg.gear0_5_smolLM import gear0_5_smolLM_available",
        ):
            subprocess.run([str(py), "-P", "-c", statement], env=app_env, check=True, timeout=120)

        marker = generation / "READY.json"
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        written = False
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump({"format": "celina.release.v1", "id": name}, stream, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            written = True
        finally:
            if not written:
                marker.unlink(missing_ok=True)
        # A killed process leaves .PREPARING, so even a complete-looking marker
        # cannot be selected. This does not establish power-loss durability.
        preparing.unlink()
        return release_switch._release(root, name)
