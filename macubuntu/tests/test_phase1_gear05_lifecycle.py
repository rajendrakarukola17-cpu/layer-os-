"""Gear 0.5 lifecycle checks using fake servers only; no model or sockets.

Contract (Phase 1, owned-per-request design):
  * _llama_generate always starts an OWNED server via start_ready(); it never
    chats to a merely-healthy external endpoint on the port.
  * The served model identity must match the requested model file; unknown
    or mismatched identity is refused before chat.
  * The owned process must be running after start.
  * unload() is always attempted and must return True; absent/false/raising
    cleanup is unconfirmed, discards any answer, and is reported as
    cleanup_uncertain + can_retry_main_brain=False so escalation cannot load
    a competing model on top of a possibly-resident worker.
"""
from pathlib import Path

import pytest

from celina_pkg import gear05, llama_server


class FakeServer:
    instances = []
    reported = "fixture.gguf"
    start_error = None
    cleanup = True
    chat_error = None
    chat_model = None
    live = True

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.events = []
        FakeServer.instances.append(self)

    def health(self):
        self.events.append("health")
        return True  # e.g. an unrelated endpoint is already listening

    def start_ready(self, path):
        self.events.append("start")
        if self.start_error:
            raise RuntimeError(self.start_error)

    def running(self):
        self.events.append("running")
        return self.live

    def served_model(self):
        self.events.append("served_model")
        return self.reported

    def chat(self, _messages, **kwargs):
        self.events.append("chat")
        if self.chat_error:
            raise RuntimeError(self.chat_error)
        reply = {"choices": [{"message": {"content": "fixture answer"}}]}
        if self.chat_model is not None:
            reply["model"] = self.chat_model
        return reply

    def unload(self):
        self.events.append("unload")
        if isinstance(self.cleanup, Exception):
            raise self.cleanup
        return self.cleanup


@pytest.fixture(autouse=True)
def fake_server(monkeypatch, tmp_path):
    FakeServer.instances = []
    FakeServer.reported = "fixture.gguf"
    FakeServer.start_error = None
    FakeServer.cleanup = True
    FakeServer.chat_error = None
    FakeServer.chat_model = None
    FakeServer.live = True
    monkeypatch.setattr(llama_server, "LlamaServer", FakeServer)
    # Latch now persists to disk; keep every test on a throwaway record.
    monkeypatch.setenv("CELINA_GEAR05_LATCH_FILE", str(tmp_path / "gear05_latch.json"))
    if hasattr(gear05, "clear_cleanup_latch"):
        gear05.clear_cleanup_latch()
    yield
    if hasattr(gear05, "clear_cleanup_latch"):
        gear05.clear_cleanup_latch()


def invoke(options=None):
    return gear05._llama_generate(Path("/fake/fixture.gguf"), "fixture prompt", options or {})


@pytest.mark.parametrize("reported", [None, "different.gguf", ""])
def test_unknown_or_wrong_model_never_receives_chat(reported):
    FakeServer.reported = reported
    with pytest.raises(RuntimeError):
        invoke({"keep_alive": 0})
    server = FakeServer.instances[-1]
    assert "start" in server.events
    assert "chat" not in server.events
    assert "unload" in server.events


def test_case_and_path_form_of_same_model_is_accepted():
    FakeServer.reported = "/somewhere/FIXTURE.GGUF"
    assert invoke({"keep_alive": 0}) == "fixture answer"


def test_wrong_model_in_chat_response_discards_answer():
    # Pre-chat identity passes, but the completion itself names a different
    # model (check-then-chat window): the answer must be discarded, cleanup
    # still confirmed by unload, and the model must not be latched.
    FakeServer.chat_model = "different.gguf"
    with pytest.raises(RuntimeError, match="wrong model in chat response"):
        invoke({"keep_alive": 0})
    server = FakeServer.instances[-1]
    assert "chat" in server.events
    assert "unload" in server.events
    assert not gear05._is_latched(Path("/fake/fixture.gguf"))


def test_matching_model_in_chat_response_is_accepted():
    FakeServer.chat_model = "fixture.gguf"
    assert invoke({"keep_alive": 0}) == "fixture answer"


def test_dead_owned_process_never_receives_chat():
    FakeServer.live = False
    with pytest.raises(RuntimeError):
        invoke({"keep_alive": 0})
    assert "chat" not in FakeServer.instances[-1].events


def test_port_conflict_never_chats_to_or_takes_over_other_server():
    FakeServer.start_error = "port already occupied"
    with pytest.raises(RuntimeError):
        invoke({"keep_alive": 0})
    events = FakeServer.instances[-1].events
    assert "start" in events and "chat" not in events


@pytest.mark.parametrize("cleanup", [False, None, RuntimeError("fixture cleanup failed")])
def test_unconfirmed_cleanup_cannot_return_success(cleanup):
    FakeServer.cleanup = cleanup
    with pytest.raises(RuntimeError, match="cleanup"):
        invoke({"keep_alive": 0})
    assert "unload" in FakeServer.instances[-1].events


@pytest.mark.parametrize("options", [{}, {"keep_alive": None}, {"keep_alive": 0}, {"keep_alive": 60}])
def test_owned_server_is_cleaned_up_for_every_residency_option(options):
    assert invoke(options) == "fixture answer"
    events = FakeServer.instances[-1].events
    assert events.index("start") < events.index("served_model") < events.index("chat") < events.index("unload")


def test_chat_failure_still_cleans_up_owned_server():
    FakeServer.chat_error = "fixture chat failed"
    with pytest.raises(RuntimeError, match="chat failed"):
        invoke({"keep_alive": 0})
    assert "unload" in FakeServer.instances[-1].events


def test_chat_failure_with_unconfirmed_cleanup_reports_cleanup():
    FakeServer.chat_error = "fixture chat failed"
    FakeServer.cleanup = False
    with pytest.raises(RuntimeError, match="cleanup"):
        invoke({"keep_alive": 0})
    assert "unload" in FakeServer.instances[-1].events


def test_missing_owned_startup_surface_fails_closed(monkeypatch):
    class ChatOnly:
        instances = []

        def __init__(self, **kwargs):
            self.chat_calls = 0
            ChatOnly.instances.append(self)

        def chat(self, *_a, **_k):
            self.chat_calls += 1
            return {"choices": [{"message": {"content": "x"}}]}

        def unload(self):
            return True

    monkeypatch.setattr(llama_server, "LlamaServer", ChatOnly)
    with pytest.raises(RuntimeError):
        gear05._llama_generate(Path("/fake/fixture.gguf"), "p", {})
    assert ChatOnly.instances[-1].chat_calls == 0


def test_execute_short_passes_worker_keep_alive_to_generator():
    seen = {}

    def capture(_prompt, _shape, options):
        seen.update(options)
        return "ok"

    workers = {"general": Path("/models/qwen3.5-0.8b-q5_k_m.gguf")}
    resp = gear05.execute_short(
        "hi", {"task_shape": "short_gen", "confidence": 0.95},
        generator=capture, workers=workers,
    )
    assert resp.ok()
    assert seen.get("keep_alive") == gear05.WORKER_MODELS["qwen3.5-0.8b-q5_k_m.gguf"]["keep_alive"]


def test_execute_short_reports_cleanup_uncertainty_not_success():
    FakeServer.cleanup = RuntimeError("fixture cleanup failed")
    result = gear05.execute_short(
        "fixture input", {"task_shape": "short_gen", "confidence": 1.0},
        workers={"general": Path("/fake/fixture.gguf")},
    )
    assert not result.ok()
    assert result.text == ""
    assert result.metadata.get("cleanup_uncertain") is True
    assert result.metadata.get("can_retry_main_brain") is False


def test_retry_reasoning_reports_cleanup_uncertainty_not_success(tmp_path, monkeypatch):
    path = tmp_path / "lfm2.5-1.2b-thinking-q4_k_m.gguf"
    path.write_bytes(b"fixture")
    monkeypatch.setattr(gear05, "MODELS_DIR", tmp_path)
    FakeServer.reported = path.name
    FakeServer.cleanup = False
    result = gear05.retry_reasoning("fixture")
    assert not result.ok()
    assert result.text == ""
    assert result.metadata.get("cleanup_uncertain") is True
    assert result.metadata.get("can_retry_main_brain") is False


def _stub_escalation(monkeypatch, calls):
    # router's import chain pulls config.py, which imports POSIX-only fcntl;
    # on Windows these two cases are platform-excluded, not passing.
    router = pytest.importorskip("celina_pkg.router")

    monkeypatch.setattr(router, "_agent4_available_ram_gb", lambda: 32.0)
    monkeypatch.setattr(router._agent4_briefing, "build", lambda *a, **k: {
        "escalation_reason": "fixture", "confidence": 1.0,
    })
    monkeypatch.setattr(router, "_agent4_get_main_brain", lambda: object())
    monkeypatch.setattr(router.events, "emit", lambda *a, **k: None)
    monkeypatch.setattr(router, "_agent4_log_event", lambda *a, **k: None)

    def dispatch(*args, **kwargs):
        calls.append("dispatch")
        from types import SimpleNamespace

        return SimpleNamespace(reason="fixture", specialist=None, loaded=False,
                               actions=[], responded=False, response=None,
                               can_retry_main_brain=True)

    monkeypatch.setattr(router._agent4_dispatch, "dispatch", dispatch)
    return router


def test_successful_cleanup_does_not_latch():
    assert invoke({"keep_alive": 0}) == "fixture answer"
    assert gear05.cleanup_uncertain_models() == []


def test_cleanup_latch_blocks_later_execute_short_even_if_server_now_healthy():
    FakeServer.cleanup = False
    first = gear05.execute_short(
        "fixture input", {"task_shape": "short_gen", "confidence": 1.0},
        workers={"general": Path("/fake/fixture.gguf")},
    )
    assert not first.ok() and first.metadata.get("cleanup_uncertain") is True
    assert str(Path("/fake/fixture.gguf")) in gear05.cleanup_uncertain_models()
    FakeServer.cleanup = True  # a later healthy fake must not clear the latch
    instances_before = len(FakeServer.instances)
    second = gear05.execute_short(
        "fixture input", {"task_shape": "short_gen", "confidence": 1.0},
        workers={"general": Path("/fake/fixture.gguf")},
    )
    assert not second.ok()
    assert second.text == ""
    assert second.metadata.get("cleanup_uncertain") is True
    assert second.metadata.get("can_retry_main_brain") is False
    assert len(FakeServer.instances) == instances_before, "latched model must not start a server"


def test_cleanup_latch_blocks_direct_llama_generate():
    FakeServer.cleanup = RuntimeError("fixture cleanup failed")
    with pytest.raises(gear05.CleanupUnconfirmed):
        invoke({"keep_alive": 0})
    FakeServer.cleanup = True
    events_before = list(FakeServer.instances[-1].events)
    with pytest.raises(gear05.CleanupUnconfirmed, match="cleanup"):
        invoke({"keep_alive": 0})
    assert FakeServer.instances[-1].events == events_before, "latched call must not touch a server"


def test_clear_cleanup_latch_restores_service_after_operator_check():
    FakeServer.cleanup = False
    with pytest.raises(gear05.CleanupUnconfirmed):
        invoke({"keep_alive": 0})
    gear05.clear_cleanup_latch(Path("/fake/fixture.gguf"))
    assert gear05.cleanup_uncertain_models() == []
    FakeServer.cleanup = True
    assert invoke({"keep_alive": 0}) == "fixture answer"


def test_retry_reasoning_blocked_by_latch(tmp_path, monkeypatch):
    path = tmp_path / "lfm2.5-1.2b-thinking-q4_k_m.gguf"
    path.write_bytes(b"fixture")
    monkeypatch.setattr(gear05, "MODELS_DIR", tmp_path)
    FakeServer.reported = path.name
    FakeServer.cleanup = False
    first = gear05.retry_reasoning("fixture")
    assert not first.ok() and first.metadata.get("cleanup_uncertain") is True
    FakeServer.cleanup = True
    second = gear05.retry_reasoning("fixture")
    assert not second.ok()
    assert second.metadata.get("cleanup_uncertain") is True
    assert second.metadata.get("can_retry_main_brain") is False


def test_gear05_status_surfaces_cleanup_latch(monkeypatch):
    router = pytest.importorskip("celina_pkg.router")
    FakeServer.cleanup = False
    with pytest.raises(gear05.CleanupUnconfirmed):
        invoke({"keep_alive": 0})
    status = router.gear05_status()
    assert status["cleanup_latched"] is True
    assert str(Path("/fake/fixture.gguf")) in status["cleanup_uncertain_models"]
    gear05.clear_cleanup_latch()
    status = router.gear05_status()
    assert status["cleanup_latched"] is False
    assert status["cleanup_uncertain_models"] == []


def test_smollm_dispatch_blocked_while_gear05_cleanup_latched(monkeypatch):
    router = pytest.importorskip("celina_pkg.router")
    FakeServer.cleanup = False
    with pytest.raises(gear05.CleanupUnconfirmed):
        invoke({"keep_alive": 0})
    calls = []
    monkeypatch.setattr(router.gear0_5_smolLM, "gear0_5_smolLM_available", lambda: True)

    def fake_generate(*_a, **_k):
        calls.append("generate")
        return "smollm answer", None

    monkeypatch.setattr(router.gear0_5_smolLM, "gear0_5_smolLM_generate", fake_generate)
    obj = router.CelinaRouter.__new__(router.CelinaRouter)
    reply, err, _src = obj._tier0_5_smollm_generate("hello", False)
    assert reply is None and err and "cleanup" in err
    assert calls == [], "no model dispatch while Gear 0.5 cleanup is latched"
    # Dry-run fabricates no model call, so it stays available for inspection.
    reply, err, _src = obj._tier0_5_smollm_generate("hello", True)
    assert reply is not None and err is None
    assert calls == []


def test_gear05_prefers_strict_identity_over_lenient(monkeypatch):
    """If the server offers served_model_strict, Gear 0.5 must use it:
    an ambiguous strict result refuses even when the lenient
    served_model() name would match."""
    class StrictServer(FakeServer):
        def served_model_strict(self):
            self.events.append("served_model_strict")
            return None, "duplicate-keys"

    monkeypatch.setattr(llama_server, "LlamaServer", StrictServer)
    result = gear05.execute_short(
        "fixture input", {"task_shape": "short_gen", "confidence": 1.0},
        workers={"general": Path("/fake/fixture.gguf")},
    )
    assert not result.ok()
    assert result.text == ""
    events = StrictServer.instances[-1].events
    assert "served_model_strict" in events
    assert "chat" not in events


def _free_port() -> int:
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _latch_fixture_model():
    FakeServer.cleanup = False
    with pytest.raises(gear05.CleanupUnconfirmed):
        invoke({"keep_alive": 0})
    assert gear05.cleanup_uncertain_models()


def test_operator_recovery_clears_latch_when_port_free():
    _latch_fixture_model()
    port = _free_port()
    check = gear05.verify_latched_worker_stopped(Path("/fake/fixture.gguf"), port=port)
    assert check["stopped"] is True and check["port_free"] is True
    result = gear05.recover_latched_worker(
        Path("/fake/fixture.gguf"), verified_stopped=True, port=port)
    assert result["cleared"] is True
    assert gear05.cleanup_uncertain_models() == []
    FakeServer.cleanup = True
    assert invoke({"keep_alive": 0}) == "fixture answer"  # service resumes


def test_recovery_refused_while_port_still_listening():
    import socket

    _latch_fixture_model()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(5)
        port = int(listener.getsockname()[1])
        check = gear05.verify_latched_worker_stopped(Path("/fake/fixture.gguf"), port=port)
        assert check["stopped"] is False
        with pytest.raises(RuntimeError, match="still responding"):
            gear05.recover_latched_worker(
                Path("/fake/fixture.gguf"), verified_stopped=True, port=port)
    assert gear05.cleanup_uncertain_models()  # latch remains


def test_recovery_requires_explicit_verification():
    _latch_fixture_model()
    with pytest.raises(RuntimeError, match="verified"):
        gear05.recover_latched_worker(Path("/fake/fixture.gguf"), port=_free_port())
    assert gear05.cleanup_uncertain_models()


def test_recovery_unlatched_model_raises():
    with pytest.raises(RuntimeError, match="not latched"):
        gear05.recover_latched_worker(
            Path("/fake/fixture.gguf"), verified_stopped=True, port=_free_port())


def test_escalation_refuses_cleanup_uncertain_previous_response(monkeypatch):
    calls = []
    router = _stub_escalation(monkeypatch, calls)
    previous = gear05.Response(text="", resolved_at="L3_failed", error="model_unavailable",
                               metadata={"cleanup_uncertain": True, "can_retry_main_brain": False})
    result = router.escalate("fixture", {"task_shape": "short_gen"}, previous)
    assert calls == [], "dispatch must not start after unconfirmed cleanup"
    assert not result.ok()


def test_escalation_refuses_cleanup_uncertain_even_without_no_retry_flag(monkeypatch):
    calls = []
    router = _stub_escalation(monkeypatch, calls)
    previous = gear05.Response(text="", resolved_at="L3_failed", error="model_unavailable",
                               metadata={"cleanup_uncertain": True})
    result = router.escalate("fixture", {"task_shape": "short_gen"}, previous)
    assert calls == [], "cleanup_uncertain alone must block dispatch"
    assert not result.ok()
    assert result.metadata.get("can_retry_main_brain") is False
