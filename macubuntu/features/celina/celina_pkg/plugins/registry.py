"""In-memory plugin registry: manifests and gates, never imports plugin code."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .compatibility import is_compatible
from .discovery import discover
from .lifecycle import PluginState, next_state
from .manifest import ManifestError, PluginManifest
from .permissions import PermissionGate


@dataclass
class PluginRecord:
    manifest: PluginManifest
    state: PluginState = PluginState.DISCOVERED
    gate: PermissionGate | None = field(default=None)


class PluginRegistry:
    def __init__(self) -> None:
        self._records: dict[str, PluginRecord] = {}

    def register(self, manifest: PluginManifest) -> PluginRecord:
        record = PluginRecord(manifest=manifest)
        self._records[manifest.id] = record
        return record

    def get(self, plugin_id: str) -> PluginRecord | None:
        return self._records.get(plugin_id)

    def list(self) -> list[PluginManifest]:
        return [r.manifest for r in sorted(self._records.values(), key=lambda r: r.manifest.id)]

    def enable(self, plugin_id: str, *, celina_version: str = "4.4") -> PermissionGate:
        record = self._records[plugin_id]
        if not is_compatible(record.manifest.minimum_celina_version, celina_version):
            raise ManifestError(
                f"plugin {plugin_id} needs Celina >= {record.manifest.minimum_celina_version}, "
                f"running {celina_version}"
            )
        record.state = next_state(record.state, "enable")
        record.gate = PermissionGate.from_manifest(record.manifest)
        return record.gate

    def disable(self, plugin_id: str) -> None:
        record = self._records[plugin_id]
        record.state = next_state(record.state, "disable")
        record.gate = None

    def remove(self, plugin_id: str) -> bool:
        """Remove one plugin independently; other plugins are untouched."""
        record = self._records.get(plugin_id)
        if record is None:
            return False
        if record.state is PluginState.ENABLED:
            self.disable(plugin_id)
        record.state = next_state(record.state, "remove")
        del self._records[plugin_id]
        return True

    def load_directory(self, root: Path) -> int:
        count = 0
        for path in discover(root):
            self.register(PluginManifest.load(path))
            count += 1
        return count
