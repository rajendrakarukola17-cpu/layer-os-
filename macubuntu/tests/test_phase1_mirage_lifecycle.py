"""Mirage worker lifecycle migration: fail-closed cleanup + latch, one worker at a time.

Covers the Gear051MirageRouter path toward the single reviewed lifecycle
contract, following the smolLM precedent (``gear0_5_smolLM``, commit
``bf045de``):
  * a latched model is blocked before any load, even if this instance
    already holds a loaded handle;
  * ordinary unavailability (cactus-compute missing, weights not cached,
    SHA-256 mismatch, constructor failure) returns its specific reason
    WITHOUT latching — nothing was loaded, so there is no uncertain
    cleanup, and a retry may succeed later;
  * unload() returns True only when the handle was dropped and any
    explicit close()/release() succeeded; a close failure returns False
    and latches the model path;
  * a forced re-initialize releases the previous handle first;
  * an inference failure does not latch (the warm model is still loaded)
    and a later perceive may succeed;
  * unload() is serialized against an in-flight perceive().

Fake models only; no real Mirage model or cactus-compute binary.
"""
import sys
import types
import os
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest

if "fcntl" not in sys.modules:
    _fcntl = types.ModuleType("fcntl")
    _fcntl.LOCK_EX = 2
    _fcntl.LOCK_UN = 8

    def _flock(*_a, **_k):
        return None

    _fcntl.flock = _flock
    sys.modules["fcntl"] = _fcntl

if "pwd" not in sys.modules:
    _pwd = types.ModuleType("pwd")

    class _Passwd:
        pw_dir = str(Path.home())

    def _getpwnam(_name):
        return _Passwd()

    _pwd.getpwnam = _getpwnam
    sys.modules["pwd"] = _pwd

if not hasattr(os, "getuid"):
    os.getuid = lambda: 0  # type: ignore[attr-defined]

from celina_pkg import gear05, gear0_5_1_mirage as mirage_mod


@pytest.fixture
def latch_file(tmp_path, monkeypatch):
    """Isolate the gear05 cleanup latch to a throwaway file."""
    lf = tmp_path / "gear05_latch.json"
    monkeypatch.setenv("CELINA_GEAR05_LATCH_FILE", str(lf))
    gear05.clear_cleanup_latch()
    yield lf
    gear05.clear_cleanup_latch()


def _make_router(model_path="/fake/mirage.cact"):
    router = object.__new__(mirage_mod.Gear051MirageRouter)
    router.model_dir = Path(model_path).parent
    router.min_confidence = 0.55
    router.allow_download = False
    router._model = None
    router._initialized = False
    router._lock = __import__("threading").RLock()
    return router


class _ClosableModel:
    def __init__(self, fail=False):
        self.closed = False
        self._fail = fail

    def close(self):
        if self._fail:
            raise RuntimeError("native close failed")
        self.closed = True


def _fake_cactus(model):
    module = types.ModuleType("cactus")
    module.Mirage = lambda: model
    return module


def test_mirage_initialize_blocked_when_model_latched(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    gear05._latch_cleanup_uncertain(model_path)
    assert gear05._is_latched(model_path)
    ok, reason = router.initialize()
    assert ok is False
    assert "cleanup unconfirmed" in reason
    assert str(model_path) in gear05.cleanup_uncertain_models()


def test_mirage_initialize_blocked_even_if_already_initialized(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    held = object()
    router._model = held
    router._initialized = True
    gear05._latch_cleanup_uncertain(model_path)
    ok, reason = router.initialize()
    assert ok is False
    assert "cleanup unconfirmed" in reason
    # The held handle is untouched; only an operator-verified unload clears it.
    assert router._model is held


def test_mirage_cactus_unavailable_no_latch(latch_file):
    # Pins the M2 regression fix: missing cactus-compute is ordinary
    # unavailability with its specific reason, not a cleanup latch, and it
    # is reported before any weights check.
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    with patch.object(mirage_mod, "MIRAGE_AVAILABLE", False):
        with patch.object(mirage_mod, "_cactus", None):
            ok, reason = router.initialize()
    assert ok is False
    assert "cactus-compute" in reason.lower()
    assert not gear05._is_latched(model_path)


def test_mirage_verify_failure_no_latch_and_retry_retries(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    fake_cactus = _fake_cactus(object())
    with patch.object(mirage_mod, "MIRAGE_AVAILABLE", True):
        with patch.object(mirage_mod, "_cactus", fake_cactus):
            with patch(
                "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
                return_value=(False, "hash mismatch"),
            ) as verify_mock:
                ok, reason = router.initialize()
                assert ok is False
                assert reason == "hash mismatch"
                # Nothing was loaded: no latch, and a retry re-verifies.
                assert not gear05._is_latched(model_path)
                ok2, reason2 = router.initialize()
    assert ok2 is False
    assert verify_mock.call_count == 2
    assert not gear05._is_latched(model_path)


def test_mirage_constructor_failure_no_latch(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"

    def _boom():
        raise RuntimeError("native init exploded")

    fake_cactus = types.ModuleType("cactus")
    fake_cactus.Mirage = _boom
    with patch.object(mirage_mod, "MIRAGE_AVAILABLE", True):
        with patch.object(mirage_mod, "_cactus", fake_cactus):
            with patch(
                "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
                return_value=(True, "verified"),
            ):
                ok, reason = router.initialize()
    assert ok is False
    assert "init failed" in reason
    assert router._model is None
    assert router._initialized is False
    assert not gear05._is_latched(model_path)


def test_mirage_initialize_success_no_latch(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    with patch(
        "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
        return_value=(True, "verified"),
    ):
        mock_cactus = _fake_cactus(object())
        with patch.dict(sys.modules, {"cactus": mock_cactus}):
            with patch.object(mirage_mod, "_cactus", mock_cactus):
                with patch.object(mirage_mod, "MIRAGE_AVAILABLE", True):
                    ok, reason = router.initialize()
    assert ok is True
    assert not gear05._is_latched(model_path)
    assert str(model_path) not in gear05.cleanup_uncertain_models()


def test_mirage_force_reinitialize_releases_previous_handle(latch_file):
    router = _make_router()
    old = _ClosableModel()
    new = object()
    router._model = old
    router._initialized = True
    fake_cactus = _fake_cactus(new)
    with patch.object(mirage_mod, "MIRAGE_AVAILABLE", True):
        with patch.object(mirage_mod, "_cactus", fake_cactus):
            with patch(
                "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
                return_value=(True, "verified"),
            ):
                ok, _reason = router.initialize(force=True)
    assert ok is True
    assert old.closed is True
    assert router._model is new


def test_mirage_unload_returns_true_for_cleanup_confirmation(latch_file):
    router = _make_router()
    model = _ClosableModel()
    router._model = model
    router._initialized = True
    result = router.unload()
    assert result is True
    assert model.closed is True
    assert router._model is None
    assert router._initialized is False
    assert not gear05._is_latched(router.model_dir / "mirage.cact")


def test_mirage_unload_close_failure_returns_false_and_latches(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    router._model = _ClosableModel(fail=True)
    router._initialized = True
    result = router.unload()
    assert result is False
    assert router._model is None
    assert gear05._is_latched(model_path)


def test_mirage_unload_after_initialize_failure_does_not_latch(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    fake_cactus = _fake_cactus(object())
    with patch.object(mirage_mod, "MIRAGE_AVAILABLE", True):
        with patch.object(mirage_mod, "_cactus", fake_cactus):
            with patch(
                "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
                return_value=(False, "hash mismatch"),
            ):
                ok, reason = router.initialize()
    assert ok is False
    # Nothing was ever loaded: no latch from the failure, and unload()
    # trivially confirms cleanup of the absent handle.
    assert not gear05._is_latched(model_path)
    result = router.unload()
    assert result is True
    assert not gear05._is_latched(model_path)


def test_mirage_inference_failure_no_latch_and_retry_succeeds(latch_file, tmp_path):
    router = _make_router()

    class _FlakyModel:
        calls = 0

        def describe(self, _path):
            type(self).calls += 1
            if type(self).calls == 1:
                raise RuntimeError("transient inference boom")
            return {"scene": "a desk", "objects": []}

    flaky = _FlakyModel()
    fake_cactus = _fake_cactus(flaky)
    with patch.object(mirage_mod, "MIRAGE_AVAILABLE", True):
        with patch.object(mirage_mod, "_cactus", fake_cactus):
            with patch(
                "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
                return_value=(True, "verified"),
            ):
                ok, _reason = router.initialize()
    assert ok is True

    img = tmp_path / "img.png"
    img.write_bytes(b"\x89PNG fake")

    first = router.perceive(img)
    assert first.ok is False
    assert "inference error" in first.escalation_reason
    # The warm model is still loaded by design; an inference error is not
    # uncertain cleanup.
    assert not gear05._is_latched(router.model_dir / "mirage.cact")
    assert router._initialized is True

    second = router.perceive(img)
    assert second.ok is True
    assert second.summary == "a desk"


def test_mirage_unload_serialized_against_inflight_perceive(latch_file, tmp_path):
    router = _make_router()
    entered = threading.Event()
    release = threading.Event()

    class _BlockingModel:
        def describe(self, _path):
            entered.set()
            release.wait(timeout=5)
            return {"scene": "a desk", "objects": []}

    router._model = _BlockingModel()
    router._initialized = True
    img = tmp_path / "img.png"
    img.write_bytes(b"\x89PNG fake")

    perceive_out: dict[str, object] = {}
    unload_out: dict[str, object] = {}

    def _run_perceive():
        perceive_out["r"] = router.perceive(img)

    def _run_unload():
        unload_out["r"] = router.unload()

    perceive_thread = threading.Thread(target=_run_perceive)
    perceive_thread.start()
    assert entered.wait(timeout=5), "perceive never entered describe"

    unload_thread = threading.Thread(target=_run_unload)
    unload_thread.start()
    time.sleep(0.2)
    # unload must wait for the in-flight inference holding the lock.
    assert unload_thread.is_alive()

    release.set()
    perceive_thread.join(timeout=5)
    unload_thread.join(timeout=5)
    assert not perceive_thread.is_alive()
    assert not unload_thread.is_alive()
    assert perceive_out["r"].ok is True  # type: ignore[attr-defined]
    assert unload_out["r"] is True
    assert router._model is None
    assert router._initialized is False
