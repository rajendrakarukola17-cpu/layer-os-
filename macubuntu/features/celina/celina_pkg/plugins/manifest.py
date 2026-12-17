"""Strict plugin manifest contract. JSON only: manifests never execute code."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{1,63}$")
_VERSION_RE = re.compile(r"^\d+(\.\d+){0,3}$")
_ALLOWED_FIELDS = frozenset(
    {
        "id",
        "version",
        "capabilities",
        "permissions",
        "network",
        "minimum_celina_version",
        "entry",
        "description",
    }
)


class ManifestError(ValueError):
    """Invalid plugin manifest (fail closed)."""


@dataclass(frozen=True)
class PluginManifest:
    id: str
    version: str
    capabilities: tuple[str, ...] = ()
    permissions: tuple[str, ...] = ()
    network: bool = False
    minimum_celina_version: str = "0.0"
    entry: str = ""
    description: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "PluginManifest":
        if not isinstance(data, dict):
            raise ManifestError("manifest must be an object")
        unknown = sorted(set(data) - _ALLOWED_FIELDS)
        if unknown:
            raise ManifestError(f"unknown manifest fields: {unknown}")
        plugin_id = data.get("id")
        if not isinstance(plugin_id, str) or not _ID_RE.fullmatch(plugin_id):
            raise ManifestError(f"invalid plugin id: {plugin_id!r}")
        version = data.get("version")
        if not isinstance(version, str) or not _VERSION_RE.fullmatch(version):
            raise ManifestError(f"invalid plugin version: {version!r}")
        caps = data.get("capabilities", [])
        perms = data.get("permissions", [])
        for label, value in (("capabilities", caps), ("permissions", perms)):
            if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
                raise ManifestError(f"{label} must be a list of non-empty strings")
        network = data.get("network", False)
        if not isinstance(network, bool):
            raise ManifestError("network must be a boolean")
        minimum = data.get("minimum_celina_version", "0.0")
        if not isinstance(minimum, str) or not _VERSION_RE.fullmatch(minimum):
            raise ManifestError(f"invalid minimum_celina_version: {minimum!r}")
        entry = data.get("entry", "")
        if not isinstance(entry, str):
            raise ManifestError("entry must be a string")
        description = data.get("description", "")
        if not isinstance(description, str):
            raise ManifestError("description must be a string")
        return cls(
            id=plugin_id,
            version=version,
            capabilities=tuple(caps),
            permissions=tuple(perms),
            network=network,
            minimum_celina_version=minimum,
            entry=entry,
            description=description,
        )

    @classmethod
    def load(cls, path: Path) -> "PluginManifest":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ManifestError(f"cannot read manifest {path}: {exc}") from exc
        return cls.from_dict(data)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "version": self.version,
            "capabilities": list(self.capabilities),
            "permissions": list(self.permissions),
            "network": self.network,
            "minimum_celina_version": self.minimum_celina_version,
            "entry": self.entry,
            "description": self.description,
        }
