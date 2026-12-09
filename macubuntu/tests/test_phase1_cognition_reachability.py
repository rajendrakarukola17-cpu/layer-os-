"""Cognition reachability characterization (traced 2026-12-09).

Pins the actual registry/dispatch behavior so the docs corrected in the
same change stay honest:

- All 9 cognition entries are registered ``execution`` with empty
  ``model_path`` but non-empty triggers/task_shapes; none is
  ``reserved_for_agent_5`` by default, so ``cognition_stubs()`` is [].
- ``candidates_for`` CAN return cognition entries (no production
  caller uses it today).
- ``dispatch.select_specialist`` default pool excludes empty
  ``model_path`` entries, so cognition entries are never selected by
  default; even when passed explicitly, dispatch fails closed with
  ``model_absent`` at the model-file check.
- Cognition helpers (world_model / meta_orchestrator) are reached via
  router/orchestrator direct imports, not via specialist dispatch.
"""
from celina_pkg import dispatch, specialist_registry as reg

COGNITION_NAMES = [
    "world_model", "causal_debate", "tom", "evolution", "planner",
    "symbolic_verifier", "embodied", "meta_orchestrator", "narrative",
]


def test_cognition_entries_are_execution_with_empty_model_path():
    for name in COGNITION_NAMES:
        entry = reg.get(name)
        assert entry is not None, name
        assert entry["status"] == "execution", name
        assert entry["model_path"] == "", name
        assert entry["trigger_rules"] and entry["task_shapes"], name


def test_no_reserved_entries_by_default():
    assert reg.cognition_stubs() == []
    assert reg.by_status(reg.RESERVED_STATUS) == []


def test_candidates_for_can_return_cognition_entries():
    found = {c["name"] for c in reg.candidates_for("world_prediction", "predict the state")}
    assert "world_model" in found
    found = {c["name"] for c in reg.candidates_for("creative", "write a story")}
    assert "narrative" in found


def test_dispatch_default_pool_never_selects_cognition():
    result = dispatch.select_specialist(
        {"task_shape": "world_prediction", "intent": "predict the state"})
    assert result is None
    result = dispatch.select_specialist(
        {"task_shape": "creative", "intent": "write a story"})
    assert result is None


class _FakeBrain:
    def is_loaded(self):
        return False


def test_dispatch_explicit_cognition_candidate_fails_closed_model_absent():
    entry = reg.get("world_model")
    result = dispatch.dispatch(
        {"task_shape": "world_prediction", "intent": "predict the state"},
        _FakeBrain(), available_ram_gb=32.0, candidates=[entry])
    assert result.responded is False
    assert result.reason == dispatch.REASON_MODEL_ABSENT
    assert result.specialist == "world_model"
