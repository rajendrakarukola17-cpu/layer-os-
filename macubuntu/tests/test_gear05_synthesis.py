"""Task A tests: synthesizing Response from the live Gear 0.5 path."""

from __future__ import annotations

import pytest

from celina_pkg import briefing, config, gear05
from celina_pkg import router as R


def _make_isolated_router(monkeypatch: pytest.MonkeyPatch) -> R.CelinaRouter:
    """Create a CelinaRouter whose Tier 1/2/3 all decline cleanly.

    Gear 0.5 is opt-in (``GEAR05_AUTO_ENABLED``), so it is enabled explicitly
    here: these tests are about the micro/smolLM path, not its default.
    """
    monkeypatch.setattr(config, "GEAR05_AUTO_ENABLED", True)
    r = R.CelinaRouter()
    monkeypatch.setattr(r, "_tier1_available", lambda: False)
    for name in (
        "_tier0_5_micro_classify",
        "_tier0_5_smollm_generate",
        "_tier1_local_fast",
        "_tier2_local_heavy",
        "_tier3_cloud",
    ):
        monkeypatch.setattr(r, name, lambda *a, **kw: (None, None, None), raising=False)
    return r


def test_live_path_stores_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Successful Tier 0.5 generation stores a Response with non-empty text."""
    r = _make_isolated_router(monkeypatch)
    assert r._last_gear05_response is None

    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: ("Quick local draft answer", None, "tier0_5_smolLM"),
    )

    reply, source = r.ask("summarize this quickly")

    assert "Quick local draft answer" in reply
    assert source == "tier0_5_smolLM"
    stored = r._last_gear05_response
    assert isinstance(stored, gear05.Response)
    assert stored.text == "Quick local draft answer"
    assert stored.resolved_at == "L3_gear05"
    assert stored.ok() is True


def test_live_micro_classify_also_stores_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Successful Tier 0.5 micro-classify path also stores a Response."""
    r = _make_isolated_router(monkeypatch)
    monkeypatch.setattr(
        r,
        "_tier0_5_micro_classify",
        lambda *a, **kw: ("Timer set for 5 minutes.", None, "tier0_5_micro"),
    )

    reply, source = r.ask("set a 5 minute timer")
    assert "Timer set" in reply
    assert source == "tier0_5_micro"
    assert isinstance(r._last_gear05_response, gear05.Response)
    assert r._last_gear05_response.text == "Timer set for 5 minutes."
    assert r._last_gear05_response.resolved_at == "L3_gear05"


def test_failed_tier05_does_not_reuse_the_prior_turn_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each ask() starts clean: a previous turn's draft is not this turn's work.

    ``_last_gear05_response`` is reset at the top of ``ask()``. Carrying the
    prior turn's answer into a later escalation briefing would present stale
    text as this turn's unverified draft.
    """
    r = _make_isolated_router(monkeypatch)
    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: ("First good draft", None, "tier0_5_smolLM"),
    )
    r.ask("first turn succeeds")
    prior = r._last_gear05_response
    assert prior is not None
    assert prior.text == "First good draft"

    # Now Tier 0.5 fails transiently in a NEW turn.
    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: (None, "timeout", None),
    )
    reply, source = r.ask("second turn fails")
    assert source == "no_match"
    assert r._last_gear05_response is None, "a prior turn's draft leaked into this turn"


def test_escalation_receives_no_stale_gear05_draft(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cross-turn escalation gets None, and the briefing's draft is empty."""
    monkeypatch.setenv("CELINA_ESCALATION", "main_brain")
    r = _make_isolated_router(monkeypatch)

    # Turn 1: Tier 0.5 succeeds and stores a draft Response.
    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: ("Stored Gear 0.5 draft", None, "tier0_5_smolLM"),
    )
    r.ask("turn one")
    assert r._last_gear05_response is not None

    # Turn 2: Tier 0.5 declines, escalation fires; the prior draft is gone.
    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: (None, None, None),
    )
    captured: list[dict] = []
    seen: list[object] = []

    def spy_escalate(user_input, route_result=None, gear05_response=None, **kw):
        seen.append(gear05_response)
        captured.append(briefing.build(user_input, route_result or {}, gear05_response, {}, 16.0))
        return gear05.Response(text="Main Brain refined answer", resolved_at="L4_mainbrain")

    monkeypatch.setattr(R, "escalate", spy_escalate)

    reply, source = r.ask("turn two needs escalation")

    assert reply == "Main Brain refined answer"
    assert source == "main_brain_escalation"
    assert seen == [None]
    assert captured[0]["draft_answer_unverified"] == ""


def test_emotion_is_stored_on_the_gear05_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Response.emotion is synthesized from sensed context in the same turn."""
    r = _make_isolated_router(monkeypatch)
    monkeypatch.setattr(
        R,
        "_agent2_gear0_decide",
        lambda _q, **kw: {"task_shape": "short_gen", "confidence": 0.9, "emotion": "<|HAPPY|>"},
    )
    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: ("Glad to help!", None, "tier0_5_smolLM"),
    )
    r.ask("happy turn")

    assert r._last_gear05_response is not None
    assert r._last_gear05_response.emotion == "<happy>"


def test_next_turn_does_not_inherit_the_prior_emotion(monkeypatch: pytest.MonkeyPatch) -> None:
    """Emotion from a prior turn's Response must not leak into a later briefing."""
    monkeypatch.setenv("CELINA_ESCALATION", "main_brain")
    r = _make_isolated_router(monkeypatch)
    monkeypatch.setattr(
        R,
        "_agent2_gear0_decide",
        lambda _q, **kw: {"task_shape": "short_gen", "confidence": 0.9, "emotion": "<|HAPPY|>"},
    )
    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: ("Glad to help!", None, "tier0_5_smolLM"),
    )
    r.ask("turn one happy")
    assert r._last_gear05_response.emotion == "<happy>"

    monkeypatch.setattr(
        r,
        "_tier0_5_smollm_generate",
        lambda *a, **kw: (None, None, None),
    )
    captured: list[dict] = []

    def spy_escalate(user_input, route_result=None, gear05_response=None, **kw):
        captured.append(briefing.build(user_input, route_result or {}, gear05_response, {}, 16.0))
        return gear05.Response(text="Escalated", resolved_at="L4_mainbrain")

    monkeypatch.setattr(R, "escalate", spy_escalate)
    r.ask("turn two escalate")

    assert len(captured) == 1
    assert captured[0]["user_emotion"] is None
