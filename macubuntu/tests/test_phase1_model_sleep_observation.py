"""Fail-closed parsing of fictional llama-server lifecycle responses.

No model, network, GPU or real service is used. Server confirmation is not a
measurement of actual host or device memory reclamation.
"""
import json

import pytest

from celina_pkg import dispatch, llama_server, main_brain


class FakeResponse:
    def __init__(self, body=b"{}", status=200):
        self.body = body
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def read(self):
        return self.body


def fake_http(monkeypatch, raw_props):
    def urlopen(request, **_kwargs):
        if isinstance(request, str) and request.endswith("/props"):
            return FakeResponse(raw_props)
        return FakeResponse()
    monkeypatch.setattr(llama_server.urllib.request, "urlopen", urlopen)


@pytest.mark.parametrize("value", [None, "false", "true", "", 0, 1, [], {}, [True]])
def test_nonboolean_is_sleeping_is_unknown(monkeypatch, value):
    fake_http(monkeypatch, json.dumps({"is_sleeping": value}).encode())
    assert llama_server.LlamaServer().is_asleep() is None


@pytest.mark.parametrize("value", [True, False])
def test_real_boolean_is_preserved(monkeypatch, value):
    fake_http(monkeypatch, json.dumps({"is_sleeping": value}).encode())
    assert llama_server.LlamaServer().is_asleep() is value


@pytest.mark.parametrize("raw", [
    b'{"is_sleeping":false,"is_sleeping":true}',
    b'{"is_sleeping":true,"is_sleeping":false}',
])
def test_duplicate_sleep_state_is_unknown(monkeypatch, raw):
    fake_http(monkeypatch, raw)
    assert llama_server.LlamaServer().is_asleep() is None


@pytest.mark.parametrize("value", ["false", "true", 1, [True]])
def test_sleep_does_not_confirm_invalid_props(monkeypatch, value):
    fake_http(monkeypatch, json.dumps({"is_sleeping": value}).encode())
    server = llama_server.LlamaServer()
    assert server.sleep() is False
    assert server._sleeping is False
    assert server.state != llama_server.STATE_SLEEPING


@pytest.mark.parametrize("value", [None, "", 0, [], {}])
def test_wake_does_not_confirm_invalid_props(monkeypatch, value):
    fake_http(monkeypatch, json.dumps({"is_sleeping": value}).encode())
    server = llama_server.LlamaServer()
    monkeypatch.setattr(server, "running", lambda: True)
    server._sleeping = True
    assert server.wake() is False
    assert server.state != llama_server.STATE_READY


def test_dispatch_refuses_to_spend_ram_from_invalid_sleep_report(tmp_path, monkeypatch):
    fake_http(monkeypatch, b'{"is_sleeping":"false"}')
    server = llama_server.LlamaServer(model_path="fixture.gguf")
    monkeypatch.setattr(server, "running", lambda: True)
    brain = main_brain.MainBrain("8GB")
    brain._server = server
    brain._loaded = True
    monkeypatch.setattr(brain, "refresh_tier", lambda: None)
    models = tmp_path / "repo/models"
    models.mkdir(parents=True)
    # Sparse, temporary fake model: selection checks it but never executes it.
    with (models / "x.gguf").open("wb") as file:
        file.truncate(60 * 1024 * 1024)
    candidate = {
        "name": "coder", "status": "execution", "model_path": "models/x.gguf",
        "quant": "Q4", "n_ctx": 8192, "min_ram_gb": 6.0,
        "conflicts_with": [], "task_shapes": ["coding"], "trigger_rules": [],
    }
    calls = []
    result = dispatch.dispatch(
        {"intent": "fix", "task_shape": "coding"}, brain,
        available_ram_gb=3.0, models_root=models.parent, candidates=[candidate],
        runner=lambda *_: calls.append("ran") or "fake answer",
    )
    assert result.reason == dispatch.REASON_INSUFFICIENT_RAM
    assert "sleep_failed" in result.actions
    assert "load(specialist)" not in result.actions
    assert calls == []
    assert brain.is_loaded()
