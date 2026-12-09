"""Finite, fictional protocol model: NOT an implementation or authorization.

The atomic gate, enrolled participants, failure handling and observations are
assumptions. This exhaustive small-state exploration has no I/O or adapters.
"""
from collections import deque
from dataclasses import dataclass, replace
from itertools import product

import pytest


NORMAL = ("job-a", "job-b")
SERVICES = ("service-a", "service-b")
ACTORS = NORMAL + SERVICES
CLOSED = ("draining", "install-held", "locked", "worked", "writer-released", "restoring", "verified", "review")


@dataclass(frozen=True)
class State:
    phase: str = "open"
    active: frozenset[str] = frozenset()
    restored: frozenset[str] = frozenset()
    triggers_enabled: bool = True
    install_lock: bool = False
    writer_lock: bool = False
    work_count: int = 0


def step(s, action):
    """One idealized atomic event, or None if the event is refused.

    All participant labels, observations, lock results and the gate itself are
    abstract values; in particular no privileged credential is implemented.
    """
    op, _, who = action.partition(":")
    if op == "normal-start" and who in ACTORS and s.phase in ("open", "done") and who not in s.active:
        return replace(s, active=s.active | {who})
    if op == "finish" and who in s.active:
        return replace(s, active=s.active - {who})
    if action == "close" and s.phase == "open":
        return replace(s, phase="draining", triggers_enabled=False)
    if action == "acquire-install" and s.phase == "draining" and not s.active:
        return replace(s, phase="install-held", install_lock=True)
    if action == "acquire-writer" and s.phase == "install-held":
        return replace(s, phase="locked", writer_lock=True)
    if action == "lock-failure" and s.phase in ("draining", "install-held"):
        return replace(s, phase="review")
    if action == "work-success" and s.phase == "locked" and s.install_lock and s.writer_lock and not s.active:
        return replace(s, phase="worked", work_count=s.work_count + 1)
    if action == "work-failure" and s.phase == "locked":
        return replace(s, phase="review")
    if action == "release-writer" and s.phase == "worked":
        return replace(s, phase="writer-released", writer_lock=False)
    if action == "release-install" and s.phase == "writer-released":
        return replace(s, phase="restoring", install_lock=False)
    if op == "controlled-start" and who in SERVICES and s.phase == "restoring" and who not in s.restored:
        return replace(s, active=s.active | {who}, restored=s.restored | {who})
    if action == "verify" and s.phase == "restoring" and set(SERVICES) <= s.active and s.restored == frozenset(SERVICES):
        return replace(s, phase="verified")
    if action == "restore-failure" and s.phase in ("restoring", "verified"):
        return replace(s, phase="review")
    if action == "reopen" and s.phase == "verified" and set(SERVICES) <= s.active:
        return replace(s, phase="done")
    if action == "resume-triggers" and s.phase == "done":
        return replace(s, triggers_enabled=True)
    # Crashes are treated conservatively: the barrier remains closed and no
    # automatic recovery occurs. Real persistence is NOT provided or proven.
    if action == "crash" and s.phase in CLOSED and s.phase != "review":
        return replace(s, phase="review")
    return None


ACTIONS = tuple(f"{op}:{actor}" for op, actor in product(("normal-start", "finish"), ACTORS)) + tuple(
    f"controlled-start:{actor}" for actor in ACTORS
) + ("close", "acquire-install", "acquire-writer", "lock-failure", "work-success", "work-failure", "release-writer", "release-install", "verify", "restore-failure", "reopen", "resume-triggers", "crash")


def reachable():
    initial = State()
    paths = {initial: ()}
    todo = deque([initial])
    while todo:
        before = todo.popleft()
        for action in ACTIONS:
            after = step(before, action)
            if after is not None and after not in paths:
                paths[after] = paths[before] + (action,)
                todo.append(after)
    return paths


def test_exhaustive_small_model_safety():
    paths = reachable()
    assert len(paths) > 100  # ensure exploration did not collapse to a trivial path
    assert any(s.phase == "done" and s.triggers_enabled for s in paths)
    assert any(s.phase == "review" for s in paths)
    for state, path in paths.items():
        assert state.work_count in (0, 1), path
        assert not state.writer_lock or state.install_lock, path
        if state.phase in CLOSED:
            assert not state.triggers_enabled, path
            assert all(step(state, f"normal-start:{actor}") is None for actor in ACTORS), path
        if state.phase in ("install-held", "locked", "worked", "writer-released"):
            assert state.install_lock and not state.active, path
        if state.phase in ("locked", "worked"):
            assert state.writer_lock, path
        if state.phase in ("install-held", "writer-released"):
            assert not state.writer_lock, path
        if state.phase in ("restoring", "verified", "done"):
            assert state.work_count == 1 and not state.install_lock and not state.writer_lock, path
        if state.triggers_enabled and state.phase != "open":
            assert state.phase == "done", path
        for actor in ACTORS:
            after = step(state, f"controlled-start:{actor}")
            if after is not None:
                assert state.phase == "restoring" and actor in SERVICES and actor not in state.restored, path
        if state.phase == "review":
            assert all(step(state, action) is None for action in ("reopen", "work-success", "resume-triggers", "acquire-install", "acquire-writer")), path


def test_close_admission_linearizes_with_a_racing_start():
    initial = State()
    started_first = step(initial, "normal-start:job-a")
    draining = step(started_first, "close")
    assert step(draining, "acquire-install") is None  # an admitted user must drain
    closed_first = step(initial, "close")
    assert step(closed_first, "normal-start:job-a") is None
    assert step(closed_first, "acquire-install") is not None


def test_restart_remains_closed_to_normal_launches_and_needs_presence_observation():
    state = State()
    for action in ("close", "acquire-install", "acquire-writer", "work-success", "release-writer", "release-install", "controlled-start:service-a", "controlled-start:service-b"):
        state = step(state, action)
        assert state is not None, action
    assert step(state, "normal-start:job-a") is None
    assert step(state, "reopen") is None
    assert step(state, "resume-triggers") is None
    observed = step(state, "verify")
    assert step(step(observed, "finish:service-a"), "reopen") is None
    opened = step(observed, "reopen")
    assert step(opened, "normal-start:job-a") is not None
    assert step(opened, "resume-triggers").triggers_enabled


@pytest.mark.parametrize("action", ["work-failure", "crash"])
def test_work_failure_or_crash_does_not_reopen(action):
    locked = step(step(step(State(), "close"), "acquire-install"), "acquire-writer")
    review = step(locked, action)
    assert review.phase == "review"
    assert not review.triggers_enabled
    assert step(review, "reopen") is None
    assert step(review, "work-success") is None


def test_crash_after_restart_still_requires_manual_review():
    state = State()
    for action in ("close", "acquire-install", "acquire-writer", "work-success", "release-writer", "release-install", "controlled-start:service-a", "crash"):
        state = step(state, action)
    assert state.phase == "review" and state.active == frozenset({"service-a"})
    assert step(state, "controlled-start:service-b") is None
    assert step(state, "reopen") is None


def test_current_simulator_has_no_real_admission_barrier():
    # A real trace from the existing simulator can be interleaved with an
    # unmodelled launch: its success says nothing about actual admission.
    from celina_pkg.maintenance_simulator import simulate
    inactive = {"worker": {"state": "inactive", "pending": False}}
    active = {"worker": {"state": "active", "pending": False}}
    result = simulate({
        "triggers": [], "services": ["worker"], "initial": active,
        "stop_outcomes": {"worker": "ok"}, "after_stop": inactive,
        "children_after_stop": 0, "install_lock": "acquired", "writer_lock": "acquired",
        "after_locks": inactive, "children_after_locks": 0, "work_outcome": "success",
        "after_work": inactive, "children_after_work": 0,
        "start_outcomes": {"worker": "ok"}, "after_service_start": active,
        "after_trigger_start": active,
    })
    assert result.status == "simulated-success"
    interleaving = list(result.events)
    after_unlock = interleaving.index("unlock:install") + 1
    interleaving.insert(after_unlock, "uncontrolled-start:other-writer")
    assert interleaving.index("uncontrolled-start:other-writer") < interleaving.index("start-service:worker")


def test_lock_contention_and_failed_restart_leave_barrier_closed():
    draining = step(State(), "close")
    assert step(draining, "acquire-writer") is None
    install_held = step(draining, "acquire-install")
    review = step(install_held, "lock-failure")
    assert review.phase == "review" and review.install_lock
    assert step(review, "normal-start:job-a") is None
    assert step(review, "reopen") is None
    state = State()
    for action in ("close", "acquire-install", "acquire-writer", "work-success", "release-writer", "release-install", "restore-failure"):
        state = step(state, action)
    assert state.phase == "review" and step(state, "reopen") is None
