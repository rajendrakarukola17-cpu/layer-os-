"""Mirage worker lifecycle migration: fail-closed cleanup + latch, one worker at a time.

Covers the Gear051MirageRouter path toward the single reviewed lifecycle contract:
  * a latched model is blocked before any model load;
  * an initialize() failure leaves cleanup uncertain -> model is latched and
    subsequent calls fail closed;
  * unload() returns True to confirm cleanup;
  * a successful initialize() does not latch.

Fake servers only; no real Mirage model or cactus-compute binary.
"""
import sys
import types
import os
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
    router._model = None
    router._initialized = False
    router._lock = __import__("threading").RLock()
    return router


def test_mirage_initialize_blocked_when_model_latched(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    gear05._latch_cleanup_uncertain(model_path)
    assert gear05._is_latched(model_path)
    ok, reason = router.initialize()
    assert ok is False
    assert str(model_path) in gear05.cleanup_uncertain_models()


def test_mirage_initialize_failure_latches_model_and_blocks_retry(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    with patch(
        "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
        return_value=(False, "hash mismatch"),
    ):
        ok, reason = router.initialize()
    assert ok is False
    assert gear05._is_latched(model_path)
    assert str(model_path) in gear05.cleanup_uncertain_models()
    # Retry must be blocked without initializing again.
    ok2, reason2 = router.initialize()
    assert ok2 is False
    assert str(model_path) in gear05.cleanup_uncertain_models()


def test_mirage_initialize_success_no_latch(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    with patch(
        "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
        return_value=(True, "verified"),
    ):
        # Patch _cactus to be a mock module with a Mirage class
        mock_cactus = types.ModuleType("cactus")
        mock_cactus.Mirage = lambda: object()
        with patch.dict(sys.modules, {"cactus": mock_cactus}):
            with patch.object(mirage_mod, "_cactus", mock_cactus):
                with patch.object(mirage_mod, "MIRAGE_AVAILABLE", True):
                    ok, reason = router.initialize()
    assert ok is True
    assert not gear05._is_latched(model_path)
    assert str(model_path) not in gear05.cleanup_uncertain_models()


def test_mirage_unload_returns_true_for_cleanup_confirmation(latch_file):
    router = _make_router()
    router._model = object()  # simulate loaded model
    router._initialized = True
    result = router.unload()
    assert result is True
    assert router._model is None
    assert router._initialized is False


def test_mirage_unload_after_initialize_failure_does_not_latch(latch_file):
    router = _make_router()
    model_path = router.model_dir / "mirage.cact"
    with patch(
        "celina_pkg.gear0_5_1_mirage.Gear051MirageRouter._verify_cached_weights",
        return_value=(False, "hash mismatch"),
    ):
        ok, reason = router.initialize()
    assert ok is False
    assert gear05._is_latched(model_path)
    # unload() should still work and return True
    result = router.unload()
    assert result is True
