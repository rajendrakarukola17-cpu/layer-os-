"""Same-turn routing after a specialist cleanup failure; all runtimes are fakes."""
import pytest

from celina_pkg import dispatch, gear05, router
from celina_pkg.meta_orchestrator import MetaOrchestrator


class FakeBrain:
    model_path = "/fake/not-used.gguf"

    def __init__(self):
        self.calls = []

    def is_loaded(self):
        return True

    def sleep(self):
        self.calls.append("sleep")
        return True

    def wake(self):
        self.calls.append("wake")
        return True

    def reason(self, *_):
        self.calls.append("reason")
        return gear05.Response(text="unsafe fallback", resolved_at="fixture")


@pytest.fixture(params=[False, None, "exception"])
def failing_specialist(monkeypatch, tmp_path, request):
    model = tmp_path / "fake.gguf"
    with model.open("wb") as handle:
        handle.truncate(dispatch._MIN_MODEL_BYTES + 1)
    spec = {"name": "fixture", "status": "execution", "model_path": "fake.gguf",
            "min_ram_gb": 6.0, "quant": "Q4", "n_ctx": 512,
            "task_shapes": ["coding"], "trigger_rules": [], "conflicts_with": []}
    calls = []
    class Server:
        def __init__(self, **_kwargs):
            calls.append("init")
        def start_ready(self, _path):
            calls.append("start")
            self._served_path = _path
        def running(self):
            return True
        def served_model_strict(self):
            return (str(getattr(self, "_served_path", "")), "")
        def chat(self, _messages):
            calls.append("chat")
            return {"choices": [{"message": {"content": "fixture answer"}}]}
        def unload(self):
            calls.append("unload")
            if request.param == "exception":
                raise RuntimeError("fixture cleanup failed")
            return request.param
    monkeypatch.setattr(dispatch.llama_server, "free_port", lambda: 12345)
    monkeypatch.setattr(dispatch.llama_server, "LlamaServer", Server)
    monkeypatch.setattr(router, "_agent4_available_ram_gb", lambda: 16.0)
    monkeypatch.setattr(router.events, "emit", lambda *a, **kw: None)
    monkeypatch.setattr(router, "_agent4_log_event", lambda *a, **kw: None)
    brain = FakeBrain()
    monkeypatch.setattr(router, "_agent4_get_main_brain", lambda: brain)
    original = dispatch.dispatch
    def use_fixture(packaged, target_brain, **kwargs):
        kwargs.update(candidates=[spec], models_root=tmp_path)
        return original(packaged, target_brain, **kwargs)
    monkeypatch.setattr(dispatch, "dispatch", use_fixture)
    return brain, calls


def test_escalate_preserves_dispatch_no_retry_marker(failing_specialist):
    brain, calls = failing_specialist
    result = router.escalate("fixture", {"task_shape": "coding", "confidence": 1.0})
    assert calls == ["init", "start", "chat", "unload"]
    assert not result.ok() and result.metadata["reason"] == dispatch.REASON_CLEANUP_FAILED
    assert result.metadata.get("can_retry_main_brain") is False
    assert "wake" not in brain.calls and "reason" not in brain.calls


def test_preempt_blocks_tier_one_after_actual_cleanup_failure(monkeypatch, failing_specialist):
    brain, calls = failing_specialist
    monkeypatch.setenv("CELINA_ESCALATION", "main_brain_preempt")
    r = router.CelinaRouter()
    monkeypatch.setattr(r, "_tier1_available", lambda: True)
    monkeypatch.setattr(r, "_tier0_5_micro_classify", lambda *a, **kw: (None, None, None))
    monkeypatch.setattr(r, "_tier0_5_smollm_generate", lambda *a, **kw: (None, None, None))
    tier_calls = []
    monkeypatch.setattr(r, "_tier1_local_fast", lambda *a, **kw: tier_calls.append("tier1") or ("unsafe", None, "tier1"))
    # Use the real escalation and dispatch; only classify/briefing are fixed.
    monkeypatch.setattr(router._agent4_briefing, "build", lambda *a, **kw: {
        "task_shape": "coding", "intent": "fixture", "escalation_reason": "fixture", "confidence": 1.0,
    })
    reply, source = r.ask("fixture request")
    # Router construction can create another inert fake server object.
    assert [c for c in calls if c != "init"] == ["start", "chat", "unload"]
    assert tier_calls == []
    assert "wake" not in brain.calls and "reason" not in brain.calls
    assert source == "model_safety_blocked"
    assert "cleanup" in reply.lower()


def test_orchestrator_preserves_dispatch_no_retry_marker():
    brain = FakeBrain()
    failure = dispatch.DispatchResult(responded=False, reason=dispatch.REASON_CLEANUP_FAILED,
                                      can_retry_main_brain=False)
    # Existing orchestrator tests exercise the full cognition pipeline; this
    # asserts the separate metadata contract using the same fake dispatcher.
    result = MetaOrchestrator().orchestrate({"intent": "fixture", "task_shape": "coding",
                                            "available_ram_gb": 16}, brain,
                                           lambda *_a, **_kw: failure)
    assert not result.ok()
    assert result.metadata.get("can_retry_main_brain") is False
    assert "reason" not in brain.calls


def test_ordinary_preempt_failure_still_allows_tier_one(monkeypatch):
    monkeypatch.setenv("CELINA_ESCALATION", "main_brain_preempt")
    monkeypatch.setattr(router, "_agent4_get_main_brain", lambda: FakeBrain())
    monkeypatch.setattr(router, "escalate", lambda *a, **kw: gear05.Response(
        text="", resolved_at="L4_failed", error="model_unavailable", metadata={"reason": "absent"}))
    r = router.CelinaRouter()
    monkeypatch.setattr(r, "_tier1_available", lambda: True)
    monkeypatch.setattr(r, "_tier0_5_micro_classify", lambda *a, **kw: (None, None, None))
    monkeypatch.setattr(r, "_tier0_5_smollm_generate", lambda *a, **kw: (None, None, None))
    monkeypatch.setattr(r, "_tier1_local_fast", lambda *a, **kw: ("tier one", None, "tier1"))
    reply, source = r.ask("fixture request")
    assert source == "tier1" and "tier one" in reply


def test_escalate_refuses_previous_explicit_no_retry_before_any_work(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("must not dispatch or query RAM after no-retry")
    monkeypatch.setattr(router, "_agent4_available_ram_gb", forbidden)
    monkeypatch.setattr(dispatch, "dispatch", forbidden)
    previous = gear05.Response(text="", resolved_at="L3_failed", error="model_unavailable",
                               metadata={"can_retry_main_brain": False})
    result = router.escalate("fixture", {}, previous)
    assert not result.ok() and result.metadata["can_retry_main_brain"] is False


def test_explicit_no_retry_wins_even_over_contradictory_success(monkeypatch):
    monkeypatch.setenv("CELINA_ESCALATION", "main_brain_preempt")
    monkeypatch.setattr(router, "_agent4_get_main_brain", lambda: FakeBrain())
    monkeypatch.setattr(router, "escalate", lambda *a, **kw: gear05.Response(
        text="unsafe success", resolved_at="L4", metadata={"can_retry_main_brain": False}))
    r = router.CelinaRouter()
    monkeypatch.setattr(r, "_tier1_available", lambda: True)
    monkeypatch.setattr(r, "_tier0_5_micro_classify", lambda *a, **kw: (None, None, None))
    monkeypatch.setattr(r, "_tier1_local_fast", lambda *a, **kw: pytest.fail("tier one ran"))
    reply, source = r.ask("fixture request")
    assert source == "model_safety_blocked" and "cleanup" in reply.lower()


def test_last_resort_reports_explicit_safety_refusal(monkeypatch):
    monkeypatch.setenv("CELINA_ESCALATION", "main_brain")
    monkeypatch.setattr(router, "escalate", lambda *a, **kw: gear05.Response(
        text="", resolved_at="L4_failed", error="model_unavailable",
        metadata={"can_retry_main_brain": False}))
    r = router.CelinaRouter()
    r.route_result = {}
    reply, source = r._agent4_maybe_escalate("fixture")
    assert source == "model_safety_blocked" and "cleanup" in reply.lower()


def test_orchestrator_refusal_survives_finish_telemetry_failure(monkeypatch):
    from celina_pkg import meta_orchestrator
    monkeypatch.setenv("CELINA_ESCALATION", "orchestrator")
    monkeypatch.setattr(router, "_agent4_available_ram_gb", lambda: 16)
    monkeypatch.setattr(router, "_agent4_get_main_brain", lambda: FakeBrain())
    monkeypatch.setattr(router._agent4_briefing, "build", lambda *a, **kw: {
        "escalation_reason": "fixture", "confidence": 1.0})
    class FakeOrchestrator:
        def orchestrate(self, *_args):
            return gear05.Response(text="", resolved_at="L5_failed", error="model_unavailable",
                                   metadata={"can_retry_main_brain": False})
    monkeypatch.setattr(meta_orchestrator, "MetaOrchestrator", FakeOrchestrator)
    def emit(event, *_args):
        if event == "pipeline.stage":
            raise RuntimeError("fixture telemetry failure")
    monkeypatch.setattr(router.events, "emit", emit)
    r = router.CelinaRouter()
    r.route_result = {}
    reply, source = r._agent4_maybe_escalate("fixture")
    assert source == "model_safety_blocked" and "cleanup" in reply.lower()


def test_escalate_refusal_overrides_contradictory_dispatch_success(monkeypatch):
    brain = FakeBrain()
    monkeypatch.setattr(router, "_agent4_get_main_brain", lambda: brain)
    monkeypatch.setattr(router, "_agent4_available_ram_gb", lambda: 16.0)
    monkeypatch.setattr(router.events, "emit", lambda *a, **kw: None)
    monkeypatch.setattr(router, "_agent4_log_event", lambda *a, **kw: None)
    monkeypatch.setattr(router._agent4_briefing, "build", lambda *a, **kw: {
        "escalation_reason": "fixture", "confidence": 1.0})
    response = gear05.Response(text="unsafe", resolved_at="L4")
    result = dispatch.DispatchResult(responded=True, response=response, reason="fixture",
                                     can_retry_main_brain=False)
    monkeypatch.setattr(dispatch, "dispatch", lambda *a, **kw: result)
    outcome = router.escalate("fixture", {})
    assert not outcome.ok() and outcome.metadata["can_retry_main_brain"] is False
    assert "reason" not in brain.calls
