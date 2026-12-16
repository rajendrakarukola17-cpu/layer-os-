"""Explicit, reversible plugin lifecycle states."""

from __future__ import annotations

from enum import Enum


class PluginState(str, Enum):
    DISCOVERED = "discovered"
    ENABLED = "enabled"
    DISABLED = "disabled"
    REMOVED = "removed"


_TRANSITIONS: dict[tuple[PluginState, str], PluginState] = {
    (PluginState.DISCOVERED, "enable"): PluginState.ENABLED,
    (PluginState.DISABLED, "enable"): PluginState.ENABLED,
    (PluginState.ENABLED, "disable"): PluginState.DISABLED,
    (PluginState.DISCOVERED, "disable"): PluginState.DISABLED,
    (PluginState.DISABLED, "remove"): PluginState.REMOVED,
    (PluginState.DISCOVERED, "remove"): PluginState.REMOVED,
}


def next_state(current: PluginState, action: str) -> PluginState:
    try:
        return _TRANSITIONS[(current, action)]
    except KeyError as exc:
        raise ValueError(f"invalid transition: {current.value} --{action}-->") from exc
