"""Find plugin manifests on disk without importing plugin code."""

from __future__ import annotations

from pathlib import Path

MANIFEST_NAMES = ("plugin.json", "manifest.json")


def discover(root: Path) -> list[Path]:
    """Return manifest paths under ``root``, sorted, never following symlinks."""
    root = Path(root)
    if not root.is_dir():
        return []
    found: list[Path] = []
    for child in sorted(root.iterdir()):
        if child.is_symlink() or not child.is_dir():
            continue
        for name in MANIFEST_NAMES:
            candidate = child / name
            if candidate.is_file() and not candidate.is_symlink():
                found.append(candidate)
                break
    return found
