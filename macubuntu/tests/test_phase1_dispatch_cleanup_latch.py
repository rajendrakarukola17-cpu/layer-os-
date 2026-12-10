"""Specialist cleanup: unconfirmed unload latches the model and blocks retry.

Uses fake servers and temp model files only; no real llama-server, model, or sockets.
"""
from pathlib import Path

import pytest

from celina_pkg import dispatch, gear05, llama_server


class UnconfirmedUnload:
    """Fake LlamaServer whose unload() returns False (cleanup not confirmed)."""

    instances = []

    def __init__(self, model_path=None, ctx=4096, port=8080, **kwargs):
        self.model_path = str(model_path) if model_path else ""
        self.ctx = ctx
        self.port = port
        self.events = []
        UnconfirmedUnload.instances.append(self)

    def start_ready(self, model_path):
        self.events.append("start_ready")

    def running(self):
        self.events.append("running")
        return True

    def chat(self, messages, **kwargs):
        self.events.append("chat")
        return {"choices": [{"message": {"content": "fixture answer"}}]}

    def unload(self):
        self.events.append("unload")
        return False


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


def _spec(tmp_path):
    model = tmp_path / "fake.gguf"
    with model.open("wb") as f:
        f.truncate(dispatch._MIN_MODEL_BYTES + 1)
    return {
        "name": "fixture",
        "status": "execution",
        "model_path": str(model),
        "min_ram_gb": 6.0,
        "quant": "Q4",
        "n_ctx": 512,
        "task_shapes": ["coding"],
        "trigger_rules": [],
        "conflicts_with": [],
    }


@pytest.fixture
def fake_server(monkeypatch, tmp_path):
    UnconfirmedUnload.instances = []
    monkeypatch.setattr(llama_server, "LlamaServer", UnconfirmedUnload)
    gear05.clear_cleanup_latch()
    yield
    gear05.clear_cleanup_latch()


def test_unconfirmed_specialist_cleanup_latches_model(tmp_path, fake_server):
    spec = _spec(tmp_path)
    model_path = str(spec["model_path"])
    brain = FakeBrain(loaded=True)  # resident main brain: context at stake
    before = len(UnconfirmedUnload.instances)
    result = dispatch.dispatch(
        {"task_shape": "coding", "intent": "fixture"},
        brain,
        available_ram_gb=16,
        models_root=tmp_path,
        candidates=[spec],
    )
    # One server was created and chatted to
    assert len(UnconfirmedUnload.instances) == before + 1
    server = UnconfirmedUnload.instances[-1]
    assert "start_ready" in server.events
    assert "chat" in server.events
    assert "unload" in server.events
    # Cleanup was not confirmed
    assert not result.responded
    assert result.reason == dispatch.REASON_CLEANUP_FAILED
    assert result.can_retry_main_brain is False
    assert "specialist_cleanup_failed" in result.actions
    # Main brain was slept but NOT woken: cleanup failure preserves the sleep
    # so a possibly-resident specialist is not covered by a reloaded main brain.
    assert "sleep" in brain.calls
    assert "wake" not in brain.calls
    # Model is latched: future work on it is refused until operator clears it
    assert model_path in gear05.cleanup_uncertain_models()
    assert gear05._is_latched(Path(model_path))


def test_latched_model_is_refused_without_starting_server(tmp_path, fake_server):
    spec = _spec(tmp_path)
    model_path = str(spec["model_path"])
    # Latch the model directly
    gear05._latch_cleanup_uncertain(Path(model_path))
    assert gear05._is_latched(Path(model_path))
    brain = FakeBrain(loaded=False)
    before = len(UnconfirmedUnload.instances)
    result = dispatch.dispatch(
        {"task_shape": "coding", "intent": "fixture"},
        brain,
        available_ram_gb=16,
        models_root=tmp_path,
        candidates=[spec],
    )
    # No server started for a latched model
    assert len(UnconfirmedUnload.instances) == before
    assert not result.responded
    assert result.reason == dispatch.REASON_CLEANUP_FAILED
    assert result.can_retry_main_brain is False
