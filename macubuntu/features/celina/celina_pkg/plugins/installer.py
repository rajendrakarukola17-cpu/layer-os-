"""Validate and copy a plugin directory. No plugin code is ever executed."""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from .manifest import ManifestError, PluginManifest

ALLOWED_SUFFIXES = frozenset({".json", ".py", ".md", ".txt"})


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
        for entry in src.rglob("*"):
            if entry.is_file():
                out = staging / entry.relative_to(src)
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(entry, out)
        staging.replace(target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return target
