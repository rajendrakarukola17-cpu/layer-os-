"""Translate resource conditions into one policy decision."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import cpu_scheduler, pressure_monitor, ram_manager

# Action per pressure level. Unknown pressure keeps normal operation but
# admission still checks live headroom, so it cannot overcommit silently.
ACTIONS = {
    "none": "normal",
    "low": "normal",
    "moderate": "reduce_context",
    "high": "unload_idle",
    "critical": "pause_optional",
    "unknown": "normal_with_headroom_check",
}


@dataclass(frozen=True)
class PolicyDecision:
    action: str
    pressure: str
    context_scale: float
    max_concurrency: int
    reasons: list[str] = field(default_factory=list)


def decide() -> PolicyDecision:
    pressure = pressure_monitor.current()
    action = ACTIONS.get(pressure, ACTIONS["unknown"])
    reasons = [f"pressure={pressure}"]
    if action == "reduce_context":
        scale, concurrency = 0.75, 2
    elif action == "unload_idle":
        scale, concurrency = 0.5, 1
    elif action == "pause_optional":
        scale, concurrency = 0.25, 1
    else:
        scale, concurrency = 1.0, 4
    cpu = cpu_scheduler.recommendation()
    if cpu == "throttle":
        concurrency = max(1, concurrency - 1)
        reasons.append("cpu load high")
    total = ram_manager.read_total_mb()
    if total is not None:
        reasons.append(f"ai_budget_mb={ram_manager.ai_budget_mb(total)}")
    return PolicyDecision(action, pressure, scale, concurrency, reasons)
