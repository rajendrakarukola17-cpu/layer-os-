"""Pure maintenance-coordination simulation; never touches real services or state."""
from __future__ import annotations

from copy import deepcopy
import importlib
import importlib.util
import os
import subprocess

import pytest


def simulator():
    name = "celina_pkg.maintenance_simulator"
    assert importlib.util.find_spec(name) is not None, "maintenance simulator is missing"
    return importlib.import_module(name)


def snapshot(**states):
    return {key: {"state": value, "pending": False} for key, value in states.items()}


@pytest.fixture
def scenario():
    initial = snapshot(timer="active", socket="active", worker="active", event="active", quiet="inactive")
    stopped = snapshot(timer="inactive", socket="inactive", worker="inactive", event="inactive", quiet="inactive")
    services_up = snapshot(timer="inactive", socket="inactive", worker="active", event="active", quiet="inactive")
    return {
        "triggers": ["timer", "socket"],
        "services": ["worker", "event", "quiet"],
        "initial": initial,
        "stop_outcomes": {name: "ok" for name in ("timer", "socket", "worker", "event")},
        "after_stop": stopped,
        "children_after_stop": 0,
        "install_lock": "acquired",
        "writer_lock": "acquired",
        "after_locks": deepcopy(stopped),
        "children_after_locks": 0,
        "work_outcome": "success",
        "after_work": deepcopy(stopped),
        "children_after_work": 0,
        "start_outcomes": {name: "ok" for name in ("timer", "socket", "worker", "event")},
        "after_service_start": services_up,
        "after_trigger_start": deepcopy(initial),
    }


def test_success_is_explicitly_simulated_and_ordered(scenario):
    before = deepcopy(scenario)
    result = simulator().simulate(scenario)
    assert result.status == "simulated-success"
    assert scenario == before
    assert result.events == (
        "stop-trigger:timer", "stop-trigger:socket",
        "stop-service:worker", "stop-service:event",
        "lock:install", "lock:writer", "simulated-work",
        "unlock:writer", "unlock:install",
        "start-service:event", "start-service:worker",
        "start-trigger:socket", "start-trigger:timer",
    )
    assert not any("quiet" in event for event in result.events)


@pytest.mark.parametrize("bad", ["failed", "unknown", "activating", "deactivating", "mystery"])
def test_initial_unsafe_service_state_refuses_without_any_actions(scenario, bad):
    scenario["initial"]["worker"]["state"] = bad
    result = simulator().simulate(scenario)
    assert result.status == "simulated-refused" and result.events == ()


def test_pending_jobs_or_incomplete_initial_observation_refuse(scenario):
    scenario["initial"]["timer"]["pending"] = True
    result = simulator().simulate(scenario)
    assert result.status == "simulated-refused" and not result.events
    scenario["initial"]["timer"]["pending"] = False
    del scenario["initial"]["worker"]
    result = simulator().simulate(scenario)
    assert result.status == "simulated-refused" and not result.events


@pytest.mark.parametrize("malformation", ["duplicate", "overlap", "empty-services", "bad-name", "string-list"])
def test_invalid_inventory_refuses_before_actions(scenario, malformation):
    if malformation == "duplicate":
        scenario["services"].append("worker")
    elif malformation == "overlap":
        scenario["services"].append("timer")
    elif malformation == "empty-services":
        scenario["services"] = []
    elif malformation == "bad-name":
        scenario["services"][0] = "bad\nname"
    else:
        scenario["services"] = "worker"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-refused" and result.events == ()


@pytest.mark.parametrize("outcome", ["failed", "unknown", None])
def test_stop_failure_does_not_proceed_or_auto_restart(scenario, outcome):
    scenario["stop_outcomes"]["socket"] = outcome
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events == ("stop-trigger:timer", "stop-trigger:socket")
    assert all(not event.startswith(("lock:", "start-")) for event in result.events)


@pytest.mark.parametrize("field,bad", [("children_after_stop", 1), ("children_after_stop", None),
                                      ("children_after_stop", True)])
def test_live_or_unknown_children_after_stop_refuse_locks(scenario, field, bad):
    scenario[field] = bad
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert not any(event.startswith("lock:") for event in result.events)


def test_post_stop_service_or_pending_trigger_prevents_lock(scenario):
    scenario["after_stop"]["worker"]["state"] = "active"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert not any(event.startswith("lock:") for event in result.events)
    scenario["after_stop"]["worker"]["state"] = "inactive"
    scenario["after_stop"]["timer"]["pending"] = True
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert not any(event.startswith("lock:") for event in result.events)


@pytest.mark.parametrize("outcome", ["busy", "error", "unknown"])
def test_install_lock_failure_prevents_writer_lock_and_work(scenario, outcome):
    scenario["install_lock"] = outcome
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-1] == "lock:install"
    assert "lock:writer" not in result.events and "simulated-work" not in result.events


@pytest.mark.parametrize("outcome", ["busy", "error", "unknown"])
def test_writer_lock_failure_releases_only_install_lock(scenario, outcome):
    scenario["writer_lock"] = outcome
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-3:] == ("lock:install", "lock:writer", "unlock:install")
    assert "simulated-work" not in result.events


@pytest.mark.parametrize("change", ["new-service", "new-trigger", "pending", "child", "missing"])
def test_changed_state_after_locks_releases_both_without_work(scenario, change):
    if change == "new-service":
        scenario["after_locks"]["worker"]["state"] = "active"
    elif change == "new-trigger":
        scenario["after_locks"]["socket"]["state"] = "active"
    elif change == "pending":
        scenario["after_locks"]["worker"]["pending"] = True
    elif change == "child":
        scenario["children_after_locks"] = 1
    else:
        del scenario["after_locks"]["event"]
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-2:] == ("unlock:writer", "unlock:install")
    assert "simulated-work" not in result.events


@pytest.mark.parametrize("outcome", ["failure", "uncertain", "unknown"])
def test_uncertain_work_never_auto_restarts_or_rolls_back(scenario, outcome):
    scenario["work_outcome"] = outcome
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-3:] == ("simulated-work", "unlock:writer", "unlock:install")
    assert not any(event.startswith(("start-", "rollback")) for event in result.events)


def test_writer_returned_during_work_prevents_restart(scenario):
    scenario["after_work"]["worker"]["state"] = "active"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-2:] == ("unlock:writer", "unlock:install")
    assert not any(event.startswith("start-") for event in result.events)


def test_failed_service_restart_prevents_trigger_restart(scenario):
    scenario["start_outcomes"]["event"] = "failed"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-1] == "start-service:event"
    assert not any(event.startswith("start-trigger:") for event in result.events)


def test_post_restart_verification_must_pass_before_triggers(scenario):
    scenario["after_service_start"]["worker"]["state"] = "inactive"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert not any(event.startswith("start-trigger:") for event in result.events)


def test_final_trigger_state_mismatch_requires_review(scenario):
    scenario["after_trigger_start"]["timer"]["state"] = "inactive"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-1] == "start-trigger:timer"


def test_simulator_uses_no_files_processes_or_network(scenario, monkeypatch):
    module = simulator()
    import builtins
    import socket
    def forbidden(*args, **kwargs):
        raise AssertionError("simulation must not perform external actions")
    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(os, "open", forbidden)
    monkeypatch.setattr(subprocess, "run", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    result = module.simulate(scenario)
    assert result.status == "simulated-success"


def test_unlisted_outcome_refuses_before_simulated_stops(scenario):
    scenario["stop_outcomes"]["unlisted-writer"] = "ok"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-refused" and not result.events


@pytest.mark.parametrize("field", ["children_after_locks", "children_after_work"])
@pytest.mark.parametrize("value", [None, True, 2, "0"])
def test_missing_or_nonzero_child_observation_after_lock_is_manual(scenario, field, value):
    scenario[field] = value
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-2:] == ("unlock:writer", "unlock:install")
    assert not any(e.startswith("start-") for e in result.events)


def test_unexpected_previously_inactive_service_blocks_triggers(scenario):
    scenario["after_service_start"]["quiet"]["state"] = "active"
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert not any(e.startswith("start-trigger:") for e in result.events)


def test_malformed_scenarios_never_report_success():
    for scenario in (None, [], {}, {"triggers": [], "services": [], "extra": True}):
        result = simulator().simulate(scenario)
        assert result.status == "simulated-refused" and not result.events


def test_success_for_all_initial_activity_combinations_restores_only_active(scenario):
    from itertools import product
    names = scenario["triggers"] + scenario["services"]
    for states in product(("active", "inactive"), repeat=len(names)):
        case = deepcopy(scenario)
        case["stop_outcomes"] = {name: "ok" for name in names}
        case["start_outcomes"] = {name: "ok" for name in names}
        for name, state in zip(names, states):
            case["initial"][name]["state"] = state
            case["after_trigger_start"][name]["state"] = state
            if name in case["services"]:
                case["after_service_start"][name]["state"] = state
        result = simulator().simulate(case)
        assert result.status == "simulated-success"
        for name, state in zip(names, states):
            starts = [e for e in result.events if e.startswith("start-") and e.endswith(":" + name)]
            stops = [e for e in result.events if e.startswith("stop-") and e.endswith(":" + name)]
            assert len(starts) == len(stops) == (1 if state == "active" else 0)


def test_no_equality_hook_from_untrusted_scripted_outcome(scenario):
    class UnsafeComparison:
        def __eq__(self, other):
            raise AssertionError("simulation should reject non-string outcome")
    scenario["install_lock"] = UnsafeComparison()
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-1] == "lock:install"


def test_simulation_does_not_acquire_real_install_or_writer_locks(scenario, tmp_path):
    import fcntl
    from celina_pkg import writer_gate
    root = tmp_path / "fixture-root"
    root.mkdir()
    install_lock = root / ".install.lock"
    with install_lock.open("a") as held, writer_gate.writer_lease(root):
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = simulator().simulate(scenario)
        assert result.status == "simulated-success"
        with pytest.raises(writer_gate.WriterGateBusy):
            with writer_gate.maintenance_lease(root):
                pass
    assert "fictional" in result.reason


def test_large_inventory_refuses_before_simulating_any_action(scenario):
    scenario["services"] = [f"service-{i}" for i in range(129)]
    result = simulator().simulate(scenario)
    assert result.status == "simulated-refused" and not result.events


def test_missing_stop_ack_is_manual_review_without_real_work(scenario):
    del scenario["stop_outcomes"]["worker"]
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-1] == "stop-service:worker"
    assert "simulated-work" not in result.events


def test_missing_restart_ack_never_resumes_triggers(scenario):
    del scenario["start_outcomes"]["worker"]
    result = simulator().simulate(scenario)
    assert result.status == "simulated-manual-review"
    assert result.events[-1] == "start-service:worker"
    assert not any(e.startswith("start-trigger:") for e in result.events)
