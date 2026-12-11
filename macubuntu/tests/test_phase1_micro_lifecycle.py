"""Micro worker lifecycle migration: fail-closed cleanup + latch, one worker at a time.

Covers the Gear05MicroRouter (FastText / SmolLM backend) path toward the
single reviewed lifecycle contract, following the smolLM precedent
(``gear0_5_smolLM``, commit ``bf045de``):
  * a latched model is blocked before any model load AND before any
    classify, even if this instance already holds a loaded handle, and
    even for the default (model_path=None) production path;
  * ordinary initialize() failure (missing file/binding) returns False
    WITHOUT latching — nothing was loaded, so there is no uncertain
    cleanup, and a retry may succeed later;
  * unload() returns True only when the handle was dropped and any
    explicit close()/release() succeeded; a close failure returns False
    and latches the effective model path;
  * unload() is serialized against an in-flight classify().

Fake models only; no real FastText / SmolLM model or binary.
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

from celina_pkg import gear05, gear0_5_micro as micro


@pytest.fixture
def latch_file(tmp_path, monkeypatch):
    """Isolate the gear05 cleanup latch to a throwaway file."""
    lf = tmp_path / "gear05_latch.json"
    monkeypatch.setenv("CELINA_GEAR05_LATCH_FILE", str(lf))
    gear05.clear_cleanup_latch()
    yield lf
    gear05.clear_cleanup_latch()


def _make_router(backend="fasttext", model_path="/fake/micro_model.bin"):
    router = object.__new__(micro.Gear05MicroRouter)
    router.backend = backend
    router.model_path = model_path
    router._model = None
    router._initialized = False
    # Deliberately no _lock: lifecycle methods must lazily create it so
    # instances built without __init__ remain safe.
    return router


class _ClosableModel:
    def __init__(self, fail=False):
        self.closed = False
        self._fail = fail

    def close(self):
        if self._fail:
            raise RuntimeError("native close failed")
        self.closed = True


def test_micro_initialize_blocked_when_model_latched(latch_file):
    router = _make_router()
    model_path = Path(router.model_path)
    gear05._latch_cleanup_uncertain(model_path)
    assert gear05._is_latched(model_path)
    with patch.object(micro.Gear05MicroRouter, "_init_fasttext") as init_mock:
        ok = router.initialize()
    assert ok is False
    init_mock.assert_not_called()
    assert str(model_path) in gear05.cleanup_uncertain_models()


def test_micro_initialize_blocked_by_default_path_latch_when_model_path_none(latch_file, monkeypatch):
    # Production singleton uses model_path=None; the latch identity must be
    # the effective default artifact path, not None-skipped.
    monkeypatch.setenv("HOME", str(latch_file.parent))
    router = _make_router(model_path=None)
    effective = router._effective_model_path()
    assert effective is not None
    assert effective.name == "intent_fasttext.bin"
    gear05._latch_cleanup_uncertain(effective)
    with patch.object(micro.Gear05MicroRouter, "_init_fasttext") as init_mock:
        ok = router.initialize()
    assert ok is False
    init_mock.assert_not_called()


def test_micro_initialize_failure_no_latch_and_retry_retries(latch_file):
    router = _make_router()
    model_path = Path(router.model_path)
    with patch(
        "celina_pkg.gear0_5_micro.Gear05MicroRouter._init_fasttext",
        return_value=False,
    ) as init_mock:
        ok = router.initialize()
        assert ok is False
        # Ordinary unavailability: nothing was loaded, so no latch, and the
        # router is not permanently disabled — a retry re-attempts the load.
        assert not gear05._is_latched(model_path)
        assert str(model_path) not in gear05.cleanup_uncertain_models()
        assert router._initialized is False
        ok2 = router.initialize()
    assert ok2 is False
    assert init_mock.call_count == 2
    assert not gear05._is_latched(model_path)


def test_micro_initialize_success_no_latch(latch_file):
    router = _make_router()
    model_path = Path(router.model_path)
    with patch(
        "celina_pkg.gear0_5_micro.Gear05MicroRouter._init_fasttext",
        return_value=True,
    ):
        ok = router.initialize()
    assert ok is True
    assert not gear05._is_latched(model_path)
    assert str(model_path) not in gear05.cleanup_uncertain_models()


def test_micro_classify_blocked_when_latched_even_if_initialized(latch_file):
    router = _make_router()
    model_path = Path(router.model_path)

    class _FakeFastText:
        calls = 0

        def predict(self, _text, k=1):
            type(self).calls += 1
            return (("__label__timer",), (0.9,))

    fake = _FakeFastText()
    router._model = fake
    router._initialized = True
    gear05._latch_cleanup_uncertain(model_path)
    result = router.classify("set a timer for 5 minutes")
    assert result.intent == "unknown"
    assert result.error and "cleanup unconfirmed" in result.error
    assert fake.calls == 0


def test_micro_unload_returns_true_for_cleanup_confirmation(latch_file):
    router = _make_router()
    model = _ClosableModel()
    router._model = model
    router._initialized = True
    result = router.unload()
    assert result is True
    assert model.closed is True
    assert router._model is None
    assert router._initialized is False
    assert not gear05._is_latched(Path(router.model_path))


def test_micro_unload_close_failure_returns_false_and_latches(latch_file):
    router = _make_router()
    model_path = Path(router.model_path)
    router._model = _ClosableModel(fail=True)
    router._initialized = True
    result = router.unload()
    assert result is False
    assert router._model is None
    assert gear05._is_latched(model_path)
    assert str(model_path) in gear05.cleanup_uncertain_models()


def test_micro_unload_after_initialize_failure_does_not_latch(latch_file):
    router = _make_router()
    model_path = Path(router.model_path)
    with patch(
        "celina_pkg.gear0_5_micro.Gear05MicroRouter._init_fasttext",
        return_value=False,
    ):
        ok = router.initialize()
    assert ok is False
    # Nothing was ever loaded: no latch from the failure, and unload()
    # trivially confirms cleanup of the absent handle.
    assert not gear05._is_latched(model_path)
    result = router.unload()
    assert result is True
    assert not gear05._is_latched(model_path)


def test_micro_unload_serialized_against_inflight_classify(latch_file):
    router = _make_router()
    entered = threading.Event()
    release = threading.Event()

    class _BlockingFastText:
        def predict(self, _text, k=1):
            entered.set()
            release.wait(timeout=5)
            return (("__label__timer",), (0.9,))

    router._model = _BlockingFastText()
    router._initialized = True

    classify_out: dict[str, object] = {}
    unload_out: dict[str, object] = {}

    def _run_classify():
        classify_out["r"] = router.classify("set a timer for 5 minutes")

    def _run_unload():
        unload_out["r"] = router.unload()

    classify_thread = threading.Thread(target=_run_classify)
    classify_thread.start()
    assert entered.wait(timeout=5), "classify never entered predict"

    unload_thread = threading.Thread(target=_run_unload)
    unload_thread.start()
    time.sleep(0.2)
    # unload must wait for the in-flight inference, not drop the handle
    # underneath it.
    assert unload_thread.is_alive()

    release.set()
    classify_thread.join(timeout=5)
    unload_thread.join(timeout=5)
    assert not classify_thread.is_alive()
    assert not unload_thread.is_alive()
    assert classify_out["r"].intent == "timer"  # type: ignore[attr-defined]
    assert unload_out["r"] is True
    assert router._model is None
    assert router._initialized is False


def test_router_micro_classify_skips_load_when_any_cleanup_latched(latch_file, monkeypatch):
    # Router-level ownership gate: while any Gear 0.5 cleanup is latched,
    # the micro tier must not load/classify (mirrors the smolLM tier gate).
    from celina_pkg import router as router_mod

    gear05._latch_cleanup_uncertain(Path("/fake/any-worker.gguf"))
    called: list[object] = []
    monkeypatch.setattr(
        router_mod.gear0_5_micro,
        "get_gear05_router",
        lambda backend=None: called.append(backend),
    )
    monkeypatch.setattr(router_mod.config, "GEAR0_5_BACKEND", "fasttext", raising=False)
    fake_self = object.__new__(router_mod.CelinaRouter)
    result = router_mod.CelinaRouter._tier0_5_micro_classify(
        fake_self, "set a timer", False, None, None, None, None
    )
    assert result == (None, None, None)
    assert called == []
