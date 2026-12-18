"""Declarative registry of Celina runtime features.

Config owns the actual on/off values (``config.py`` / ``~/.config/celina/env``);
this registry records what each flag *means*: its status, the config attribute
that controls it, and its default. That makes "stable" versus "experimental"
code rather than a comment, and lets tests enforce the defaults policy:

    nothing ships on by default unless it is stable.

The registry does not enable anything by itself. ``is_enabled()`` combines the
registry's policy with the live config value, so an experimental feature stays
off even if a stale env file sets it on without the user opting in through the
documented setting.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

STABLE = "stable"
EXPERIMENTAL = "experimental"
DEPRECATED = "deprecated"
_STATUSES = frozenset({STABLE, EXPERIMENTAL, DEPRECATED})


@dataclass(frozen=True)
class Feature:
    """One runtime feature and the policy that governs it."""

    name: str
    status: str
    setting: str  # config attribute name; "" means always available
    default_on: bool
    requires_gpu: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        if self.status not in _STATUSES:
            raise ValueError(f"unknown feature status {self.status!r} for {self.name}")
        if self.status != STABLE and self.default_on:
            raise ValueError(
                f"{self.name} is {self.status} but defaults on; only stable features may"
            )


REGISTRY: dict[str, Feature] = {
    "celina.routing": Feature(
        "celina.routing", STABLE, "", True, description="Gear 0 -> Gear 0.5 -> tiers routing"
    ),
    "celina.l1_response_cache": Feature(
        "celina.l1_response_cache",
        EXPERIMENTAL,
        "L1_RESPONSE_CACHE_ENABLED",
        False,
        description="Semantic L1 response cache scoped by conversation and backend",
    ),
    "celina.gear05_auto": Feature(
        "celina.gear05_auto",
        EXPERIMENTAL,
        "GEAR05_AUTO_ENABLED",
        False,
        description="Gear 0.5 micro-classify / smolLM auto attempt",
    ),
    "celina.gear0_arch_router": Feature(
        "celina.gear0_arch_router",
        EXPERIMENTAL,
        "GEAR0_ARCH_ROUTER_ENABLED",
        False,
        description="Arch-Router GGUF for Gear 0 classification",
    ),
    "celina.swarm_background": Feature(
        "celina.swarm_background",
        EXPERIMENTAL,
        "SWARM_BACKGROUND_ENABLED",
        False,
        description="Background / swarm commands (/bg, /swarm, /jobs)",
    ),
    "gpu.acceleration": Feature(
        "gpu.acceleration",
        EXPERIMENTAL,
        "",
        False,
        requires_gpu=True,
        description="GPU/NPU inference acceleration",
    ),
}


def get(name: str) -> Feature:
    """Return the registered feature, or raise KeyError for an unknown name."""
    return REGISTRY[name]


def is_enabled(name: str, *, gpu_available: bool = False) -> bool:
    """Whether a feature may run right now.

    A deprecated feature is never enabled, a GPU feature is disabled without a
    GPU, and otherwise the live config value (or the registry default) decides.
    """
    feature = get(name)
    if feature.status == DEPRECATED:
        return False
    if feature.requires_gpu and not gpu_available:
        return False
    if not feature.setting:
        return feature.default_on
    from . import config

    return bool(getattr(config, feature.setting, feature.default_on))


def snapshot(*, gpu_available: bool = False) -> dict[str, Any]:
    """Status of every registered feature, for doctor/diagnostics output."""
    return {
        name: {
            "status": feature.status,
            "enabled": is_enabled(name, gpu_available=gpu_available),
            "requires_gpu": feature.requires_gpu,
            "description": feature.description,
        }
        for name, feature in sorted(REGISTRY.items())
    }
