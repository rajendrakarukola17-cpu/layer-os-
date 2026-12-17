"""Whole-machine RAM budgets: installed memory is not available memory."""

from __future__ import annotations

from dataclasses import dataclass

from ..resource_headroom import effective_available_mb

# Reserves for the desktop, background apps, safety margin and KV cache.
# Capped at half of installed RAM so the 8 GB tier can still run a small model.
MAX_RESERVE_MB = 8192
KV_RESERVE_MB = 2048


def read_total_mb() -> int | None:
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        return None
    return None


def reserve_mb(total_mb: int) -> int:
    return min(MAX_RESERVE_MB, max(0, int(total_mb) // 2))


def ai_budget_mb(total_mb: int) -> int:
    """Memory the AI stack may plan for, after OS and safety reserves."""
    return max(0, int(total_mb) - reserve_mb(total_mb))


@dataclass(frozen=True)
class LoadDecision:
    allowed: bool
    reason: str


def can_load(
    model_mb: int, *, total_mb: int | None = None, available_mb: int | None = None
) -> LoadDecision:
    """Refuse when the model exceeds the planned budget or live headroom."""
    if model_mb <= 0:
        return LoadDecision(True, "no positive footprint requested")
    total = read_total_mb() if total_mb is None else int(total_mb)
    budget = ai_budget_mb(total) if total is not None else None
    live = effective_available_mb() if available_mb is None else max(0, int(available_mb))
    if budget is not None and model_mb > budget:
        return LoadDecision(False, f"model {model_mb} MB exceeds AI budget {budget} MB")
    if model_mb > live:
        return LoadDecision(False, f"model {model_mb} MB exceeds live headroom {live} MB")
    return LoadDecision(True, f"model {model_mb} MB fits budget/live headroom")
