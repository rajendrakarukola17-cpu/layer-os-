"""Pure maintenance-ordering simulation; not a production coordinator.

This module models scripted observations only. It has no service, process,
filesystem, lock, database, installer, or network adapter and cannot perform
maintenance. A simulated success is never authorization for a real operation.
Caller-provided inventories and observations cannot prove they are complete or
truthful. No production component should import or use this prototype.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any


_NAME = re.compile(r"[A-Za-z0-9_.@:-]{1,128}\Z")
_MAX_UNITS = 128
_KEYS = frozenset(
    {
        "triggers",
        "services",
        "initial",
        "stop_outcomes",
        "after_stop",
        "children_after_stop",
        "install_lock",
        "writer_lock",
        "after_locks",
        "children_after_locks",
        "work_outcome",
        "after_work",
        "children_after_work",
        "start_outcomes",
        "after_service_start",
        "after_trigger_start",
    }
)


@dataclass(frozen=True)
class SimulationResult:
    """A fictional trace; neither the result nor its events are executable."""

    status: str
    reason: str
    events: tuple[str, ...]


def _units(value: object) -> list[str] | None:
    if type(value) is not list or len(value) > _MAX_UNITS:
        return None
    if any(type(name) is not str or _NAME.fullmatch(name) is None for name in value):
        return None
    if len(value) != len(set(value)):
        return None
    return value


def _snapshot(value: object, names: list[str]) -> dict[str, str] | None:
    if type(value) is not dict or set(value) != set(names):
        return None
    states: dict[str, str] = {}
    for name in names:
        entry = value[name]
        if (
            type(entry) is not dict
            or set(entry) != {"state", "pending"}
            or type(entry["state"]) is not str
            or entry["state"] not in ("active", "inactive")
            or entry["pending"] is not False
        ):
            return None
        states[name] = entry["state"]
    return states


def _is(value: object, expected: str) -> bool:
    return type(value) is str and value == expected


def _no_children(value: object) -> bool:
    return type(value) is int and value == 0


def _outcomes(value: object, names: list[str]) -> bool:
    return type(value) is dict and all(type(k) is str and k in names for k in value)


def simulate(scenario: object) -> SimulationResult:
    """Evaluate a fictional complete transcript, returning a non-authorizing trace.

    Scenario maps contain caller-supplied hypothetical states and outcomes. No
    observation is taken and no action is executed. An omitted/unknown result,
    unsafe observation or contention leads to simulated refusal/manual review.
    Names and events are labels, not commands. This is not a crash-safe journal,
    quiescence proof, lock implementation, maintenance API or release switch.
    """
    events: list[str] = []

    def result(status: str, reason: str) -> SimulationResult:
        return SimulationResult(status=status, reason=reason, events=tuple(events))

    if type(scenario) is not dict or not set(scenario).issubset(_KEYS):
        return result("simulated-refused", "invalid scenario")
    triggers = _units(scenario.get("triggers"))
    services = _units(scenario.get("services"))
    if (
        triggers is None
        or services is None
        or not services
        or len(triggers) + len(services) > _MAX_UNITS
        or set(triggers) & set(services)
    ):
        return result("simulated-refused", "invalid or overlapping inventory")
    names = triggers + services
    initial = _snapshot(scenario.get("initial"), names)
    if initial is None:
        return result("simulated-refused", "initial states missing, unknown, failed or pending")
    if not _outcomes(scenario.get("stop_outcomes"), names):
        return result("simulated-refused", "invalid stop outcomes")
    if not _outcomes(scenario.get("start_outcomes"), names):
        return result("simulated-refused", "invalid restart outcomes")

    # These are fictional labels only; no services or triggers are controlled.
    stop_outcomes: dict[str, Any] = scenario["stop_outcomes"]
    for kind, units in (("trigger", triggers), ("service", services)):
        for name in units:
            if initial[name] == "active":
                events.append(f"stop-{kind}:{name}")
                if not _is(stop_outcomes.get(name), "ok"):
                    return result("simulated-manual-review", f"{kind} stop not confirmed")

    stopped = {name: "inactive" for name in names}
    if _snapshot(scenario.get("after_stop"), names) != stopped or not _no_children(
        scenario.get("children_after_stop")
    ):
        return result("simulated-manual-review", "stopped state or child observation uncertain")

    # Proposed ordering only. This does not acquire either real flock.
    events.append("lock:install")
    if not _is(scenario.get("install_lock"), "acquired"):
        return result("simulated-manual-review", "install lock not acquired")
    events.append("lock:writer")
    if not _is(scenario.get("writer_lock"), "acquired"):
        events.append("unlock:install")
        return result("simulated-manual-review", "writer lock not acquired")

    def release_locks() -> None:
        events.extend(("unlock:writer", "unlock:install"))

    if _snapshot(scenario.get("after_locks"), names) != stopped or not _no_children(
        scenario.get("children_after_locks")
    ):
        release_locks()
        return result("simulated-manual-review", "state changed after simulated lock acquisition")
    events.append("simulated-work")
    if not _is(scenario.get("work_outcome"), "success"):
        release_locks()
        return result("simulated-manual-review", "work failed or outcome uncertain")
    if _snapshot(scenario.get("after_work"), names) != stopped or not _no_children(
        scenario.get("children_after_work")
    ):
        release_locks()
        return result("simulated-manual-review", "state changed during simulated work")
    release_locks()

    # Model restoring only units that were active initially. Never resume a
    # trigger until service restarts and their resulting states are observed.
    start_outcomes: dict[str, Any] = scenario["start_outcomes"]
    for name in reversed(services):
        if initial[name] == "active":
            events.append(f"start-service:{name}")
            if not _is(start_outcomes.get(name), "ok"):
                return result("simulated-manual-review", "service restart not confirmed")
    expected_services = {
        name: (initial[name] if name in services else "inactive") for name in names
    }
    if _snapshot(scenario.get("after_service_start"), names) != expected_services:
        return result("simulated-manual-review", "service restart observation is unsafe")
    for name in reversed(triggers):
        if initial[name] == "active":
            events.append(f"start-trigger:{name}")
            if not _is(start_outcomes.get(name), "ok"):
                return result("simulated-manual-review", "trigger restart not confirmed")
    if _snapshot(scenario.get("after_trigger_start"), names) != initial:
        return result("simulated-manual-review", "final observation is unsafe")
    return result("simulated-success", "fictional scenario only; no real action or authorization")
