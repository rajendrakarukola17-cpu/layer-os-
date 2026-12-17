"""Single resource authority for Celina: pressure, budgets and admission.

Every module here reads existing sources (/proc, cgroup, optional GPU tools)
and returns estimates. None of them replaces kernel enforcement or the
concurrency reservations held by callers.
"""

from .cpu_scheduler import recommendation as cpu_recommendation
from .model_residency import ModelResidency
from .pressure_monitor import current as pressure_level
from .ram_manager import ai_budget_mb, can_load
from .resource_monitor import snapshot
from .resource_policy import decide
from .task_admission import admit, in_flight, release
from .vram_manager import read_vram

__all__ = [
    "ModelResidency",
    "admit",
    "ai_budget_mb",
    "can_load",
    "cpu_recommendation",
    "decide",
    "in_flight",
    "pressure_level",
    "read_vram",
    "release",
    "snapshot",
]
