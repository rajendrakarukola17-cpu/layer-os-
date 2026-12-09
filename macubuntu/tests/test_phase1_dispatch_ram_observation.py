"""Specialist admission based on fixture RAM observations, not estimates.

These tests use a fake brain, a sparse temporary file and a fake runner; they
make no claim about actual model, operating-system or GPU memory behavior.
"""
import pytest

from celina_pkg import dispatch


class Brain:
    def __init__(self, *, loaded=True, sleep_ok=True, wake_ok=True):
        self.loaded = loaded
        self.sleep_ok = sleep_ok
        self.wake_ok = wake_ok
        self.calls = []

    def is_loaded(self):
        return self.loaded

    def sleep(self):
        self.calls.append("sleep")
        if self.sleep_ok:
            self.loaded = False
        return self.sleep_ok

    def wake(self):
        self.calls.append("wake")
        if self.wake_ok:
            self.loaded = True
        return self.wake_ok

    @property
    def ram_footprint_gb(self):
        # A large estimate must never be spent as observed available memory.
        return 100.0


@pytest.fixture
def scenario(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    with (root / "fake.gguf").open("wb") as f:
        f.truncate(60 * 1024 * 1024)
    candidate = {
        "name": "fixture", "status": "execution", "model_path": "fake.gguf",
        "quant": "Q4", "n_ctx": 512, "min_ram_gb": 6.0,
        "conflicts_with": [], "task_shapes": ["coding"], "trigger_rules": [],
    }
    calls = []

    def run(brain, ram=3.0, **kwargs):
        result = dispatch.dispatch(
            {"intent": "fix", "task_shape": "coding"}, brain,
            available_ram_gb=ram, models_root=root, candidates=[candidate],
            runner=lambda *_: calls.append("run") or "fake answer", **kwargs,
        )
        return result

    return run, calls


def test_no_measurement_does_not_turn_estimate_into_available_ram(scenario):
    run, calls = scenario
    brain = Brain()
    result = run(brain)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert not result.loaded
    assert "load(specialist)" not in result.actions
    assert calls == []
    assert brain.calls == ["sleep", "wake"]
    assert brain.loaded


def test_no_measurement_allows_sufficient_pre_sleep_ram(scenario):
    run, calls = scenario
    brain = Brain()
    result = run(brain, ram=6.0)
    assert result.reason == dispatch.REASON_OK
    assert calls == ["run"]
    assert brain.calls == ["sleep", "wake"]


@pytest.mark.parametrize("observed,should_run", [(5.9, False), (6.0, True), (8.0, True)])
def test_measurement_controls_post_sleep_admission(scenario, observed, should_run):
    run, calls = scenario
    brain = Brain()
    result = run(brain, measure_available_ram=lambda: observed)
    assert result.loaded is should_run
    assert bool(calls) is should_run
    assert result.reason == (dispatch.REASON_OK if should_run else dispatch.REASON_INSUFFICIENT_RAM)
    assert brain.calls == ["sleep", "wake"]


def test_measurement_error_does_not_run_and_attempts_wake(scenario):
    run, calls = scenario
    brain = Brain()
    def broken():
        raise OSError("measurement unavailable")
    result = run(brain, ram=9.0, measure_available_ram=broken)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert "insufficient_ram:measurement_failed" in result.actions
    assert calls == []
    assert brain.calls == ["sleep", "wake"]


def test_no_measurement_wake_failure_does_not_run_specialist(scenario):
    run, calls = scenario
    brain = Brain(wake_ok=False)
    result = run(brain)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert not result.loaded
    assert calls == []
    assert brain.calls == ["sleep", "wake"]
    assert not brain.loaded  # a wake attempt is not proof of successful wake


def test_sleep_failure_never_spends_estimate_or_calls_runner(scenario):
    run, calls = scenario
    brain = Brain(sleep_ok=False)
    result = run(brain)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert calls == []
    assert brain.calls == ["sleep"]


def test_multiturn_low_ram_does_not_sleep(scenario):
    run, calls = scenario
    brain = Brain()
    result = run(brain, multi_turn=True, measure_available_ram=lambda: 8.0)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert calls == []
    assert brain.calls == []


def test_low_ram_without_loaded_brain_does_not_wake_or_run(scenario):
    run, calls = scenario
    brain = Brain(loaded=False)
    result = run(brain)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert calls == []
    assert brain.calls == []
