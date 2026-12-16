"""Plugin ↔ Celina version compatibility."""

from __future__ import annotations

from .manifest import ManifestError


def version_tuple(text: str) -> tuple[int, ...]:
    try:
        parts = tuple(int(p) for p in str(text).strip().split("."))
    except ValueError as exc:
        raise ManifestError(f"invalid version: {text!r}") from exc
    return parts + (0,) * (4 - len(parts))


def is_compatible(minimum_celina_version: str, celina_version: str) -> bool:
    """True when the running Celina satisfies the plugin's minimum."""
    return version_tuple(celina_version) >= version_tuple(minimum_celina_version)
