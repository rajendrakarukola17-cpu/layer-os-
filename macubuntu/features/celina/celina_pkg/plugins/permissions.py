"""Capability, network and credential isolation for plugins.

Plugins never receive raw process credentials: ``sanitized_env`` removes
secret-bearing variables, and privileged actions must pass through an
approval callback supplied by the host.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

_CREDENTIAL_MARKERS = ("TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "PRIVATE_KEY", "API_KEY")


class PluginPermissionError(PermissionError):
    """A plugin asked for something its manifest did not grant."""


@dataclass(frozen=True)
class PermissionGate:
    granted: frozenset[str]
    network_allowed: bool = False

    @classmethod
    def from_manifest(cls, manifest) -> "PermissionGate":
        return cls(granted=frozenset(manifest.permissions), network_allowed=bool(manifest.network))

    def require(self, capability: str) -> None:
        if capability not in self.granted:
            raise PluginPermissionError(f"capability not granted: {capability!r}")

    def require_network(self) -> None:
        if not self.network_allowed:
            raise PluginPermissionError("network access not granted by manifest")

    def sanitized_env(self, env: Mapping[str, str]) -> dict[str, str]:
        """Return env without credential-bearing variables."""
        clean = {}
        for key, value in env.items():
            upper = str(key).upper()
            if any(marker in upper for marker in _CREDENTIAL_MARKERS):
                continue
            clean[str(key)] = str(value)
        return clean

    def request_privileged(
        self, action: str, approval_cb: Callable[[str], bool] | None
    ) -> bool:
        """Privileged actions require an explicit host approval callback."""
        if approval_cb is None:
            return False
        return bool(approval_cb(action))
