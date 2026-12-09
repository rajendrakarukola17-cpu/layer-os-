"""RAM admission boundaries, with fake brain/runner and temporary model files."""
from fractions import Fraction

import pytest

from celina_pkg import dispatch


INVALID = [float("nan"), float("inf"), -float("inf"), -0.1, True, False,
           None, "8", "bad", object(), 10 ** 400]


class FakeBrain:
    def __init__(self, loaded=False):
        self.loaded = loaded
        self.calls = []

    def refresh_tier(self):
        self.calls.append("refresh")

    def is_loaded(self):
        self.calls.append("is_loaded")
        return self.loaded

    def sleep(self):
        self.calls.append("sleep")
        self.loaded = False
        return True

    def wake(self):
        self.calls.append("wake")
        self.loaded = True
        return True


@pytest.fixture
def fixture(tmp_path):
    model = tmp_path / "fake.gguf"
    with model.open("wb") as f:
        f.truncate(dispatch._MIN_MODEL_BYTES + 1)
    candidate = {"name": "fixture", "status": "execution", "model_path": "fake.gguf",
                 "min_ram_gb": 6.0, "quant": "Q4", "n_ctx": 512,
                 "task_shapes": ["coding"], "trigger_rules": [], "conflicts_with": []}
    return tmp_path, candidate


def run(fixture, brain, ram, **kwargs):
    root, spec = fixture
    calls = []
    options = {"available_ram_gb": ram, "models_root": root, "candidates": [spec],
               "runner": lambda *_: calls.append("run") or "fixture answer"}
    options.update(kwargs)
    return dispatch.dispatch({"task_shape": "coding", "intent": "fixture"}, brain, **options), calls


@pytest.mark.parametrize("ram", INVALID)
@pytest.mark.parametrize("loaded", [False, True])
def test_invalid_initial_refuses_before_lifecycle(fixture, ram, loaded):
    brain = FakeBrain(loaded)
    measurements = []
    result, calls = run(fixture, brain, ram, multi_turn=True,
                        measure_available_ram=lambda: measurements.append("measure") or 100)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert "insufficient_ram:invalid_available_ram" in result.actions
    assert brain.calls == calls == measurements == []


@pytest.mark.parametrize("minimum", INVALID)
def test_invalid_matching_minimum_refuses_before_lifecycle(fixture, minimum):
    root, spec = fixture
    spec["min_ram_gb"] = minimum
    brain = FakeBrain(True)
    result, calls = run((root, spec), brain, 16)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert "insufficient_ram:invalid_model_requirement" in result.actions
    assert brain.calls == calls == []


def test_missing_matching_minimum_refuses(fixture):
    del fixture[1]["min_ram_gb"]
    brain = FakeBrain()
    result, calls = run(fixture, brain, 16)
    assert "insufficient_ram:invalid_model_requirement" in result.actions
    assert brain.calls == calls == []


@pytest.mark.parametrize("minimum", INVALID)
def test_selector_raises_for_any_matching_invalid_candidate(fixture, minimum):
    spec = fixture[1]
    other = dict(spec, name="other", min_ram_gb=minimum)
    with pytest.raises(dispatch.InvalidRamValue):
        dispatch.select_specialist({"task_shape": "coding"}, [spec, other])


def test_invalid_unmatched_and_nonexecution_candidates_do_not_block(fixture):
    spec = fixture[1]
    other = dict(spec, name="other", min_ram_gb=float("nan"), task_shapes=["other"])
    reserved = dict(spec, name="reserved", min_ram_gb=None, status="reserved")
    assert dispatch.select_specialist({"task_shape": "coding"}, [other, reserved, spec]) is spec


@pytest.mark.parametrize("ram", INVALID)
def test_invalid_post_sleep_observation_refuses_and_wakes(fixture, ram):
    brain = FakeBrain(True)
    result, calls = run(fixture, brain, 16, measure_available_ram=lambda: ram)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert "insufficient_ram:measurement_failed" in result.actions
    assert calls == []
    assert "sleep" in brain.calls and "wake" in brain.calls


def test_measurement_exception_refuses_and_wakes(fixture):
    brain = FakeBrain(True)
    def boom():
        raise RuntimeError("fixture")
    result, calls = run(fixture, brain, 16, measure_available_ram=boom)
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert "insufficient_ram:measurement_failed" in result.actions
    assert calls == [] and "wake" in brain.calls


@pytest.mark.parametrize("ram", [0, 0.0, 1, 8.5, Fraction(17, 2)])
def test_valid_ram_zero_or_real_number_is_accepted(fixture, ram):
    fixture[1]["min_ram_gb"] = 0
    brain = FakeBrain()
    result, calls = run(fixture, brain, ram)
    assert result.responded and result.reason == dispatch.REASON_OK
    assert calls == ["run"]


def test_normal_candidate_and_measured_ram_still_work(fixture):
    brain = FakeBrain(True)
    result, calls = run(fixture, brain, 16, measure_available_ram=lambda: 9.0)
    assert result.responded and result.reason == dispatch.REASON_OK
    assert calls == ["run"] and brain.calls[-1] == "wake"
