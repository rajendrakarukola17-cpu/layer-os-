"""SmolLM lifecycle migration: fail-closed cleanup + latch, one worker at a time.

Covers the SmolLMRunner (llama.cpp CLI subprocess) path toward the single
reviewed lifecycle contract:
  * a latched model is blocked before any subprocess is spawned;
  * a generate timeout leaves cleanup uncertain -> model is latched and
    subsequent calls fail closed;
  * a non-zero exit or untrustworthy output returns an error but does not
    latch (process exited);
  * a successful generate does not latch.

Fake subprocess only; no real llama.cpp binary or GGUF model.

``fcntl`` is POSIX-only; ``config.py`` imports it at module level but only uses
``fcntl.flock`` inside file-locking functions. Stub it so the smolLM module
(which imports ``config``) can be imported and unit-tested on non-POSIX hosts.
This is test-only scaffolding, not production code.
"""
import sys
import types
import os
import subprocess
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

from celina_pkg import gear05, gear0_5_smolLM as smollm


@pytest.fixture
def latch_file(tmp_path, monkeypatch):
    """Isolate the gear05 cleanup latch to a throwaway file."""
    lf = tmp_path / "gear05_latch.json"
    monkeypatch.setenv("CELINA_GEAR05_LATCH_FILE", str(lf))
    gear05.clear_cleanup_latch()
    yield lf
    gear05.clear_cleanup_latch()


def _make_runner(available=True):
    runner = object.__new__(smollm.SmolLMRunner)
    runner._bin_path = str(Path("/fake/llama-cli"))
    runner._model_path = str(Path("/fake/smolLM.gguf"))
    runner._available = available
    return runner


class _CompletedProc:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_smollm_generate_blocked_when_model_latched(latch_file):
    runner = _make_runner()
    model_path = Path(runner._model_path)
    gear05._latch_cleanup_uncertain(model_path)
    assert gear05._is_latched(model_path)
    with patch("celina_pkg.gear0_5_smolLM.subprocess.run") as run:
        text, err = runner.generate("prompt")
    assert text is None
    assert err and "blocked" in err.lower()
    run.assert_not_called()
    assert str(model_path) in gear05.cleanup_uncertain_models()


def test_smollm_timeout_latches_model_and_blocks_retry(latch_file):
    runner = _make_runner()
    model_path = Path(runner._model_path)
    with patch("celina_pkg.gear0_5_smolLM.subprocess.run") as run:
        run.side_effect = subprocess.TimeoutExpired(cmd="llama-cli", timeout=10.0)
        text, err = runner.generate("prompt")
    assert text is None
    assert err and "timeout" in err.lower()
    assert gear05._is_latched(model_path)
    assert str(model_path) in gear05.cleanup_uncertain_models()
    # Retry must be blocked without spawning another subprocess.
    run.reset_mock()
    text2, err2 = runner.generate("prompt")
    assert text2 is None
    assert err2 and "blocked" in err2.lower()
    run.assert_not_called()


def test_smollm_nonzero_exit_error_no_latch(latch_file):
    runner = _make_runner()
    model_path = Path(runner._model_path)
    with patch("celina_pkg.gear0_5_smolLM.subprocess.run") as run:
        run.return_value = _CompletedProc(1, "", "fail")
        text, err = runner.generate("prompt")
    assert text is None
    assert err
    assert not gear05._is_latched(model_path)


def test_smollm_success_no_latch(latch_file):
    runner = _make_runner()
    model_path = Path(runner._model_path)
    prompt = "hello"
    with patch("celina_pkg.gear0_5_smolLM.subprocess.run") as run:
        run.return_value = _CompletedProc(0, prompt + " world", "")
        text, err = runner.generate(prompt)
    assert text == "world"
    assert err is None
    assert not gear05._is_latched(model_path)


def test_smollm_prompt_echo_missing_returns_error_no_latch(latch_file):
    runner = _make_runner()
    model_path = Path(runner._model_path)
    with patch("celina_pkg.gear0_5_smolLM.subprocess.run") as run:
        run.return_value = _CompletedProc(0, "unrelated output", "")
        text, err = runner.generate("prompt")
    assert text is None
    assert err and "echo" in err.lower()
    assert not gear05._is_latched(model_path)


def test_module_level_generate_blocked_when_latched(latch_file, monkeypatch):
    model_path = Path("/fake/smolLM.gguf")
    gear05._latch_cleanup_uncertain(model_path)
    fake_runner = object.__new__(smollm.SmolLMRunner)
    fake_runner._bin_path = "/fake/bin"
    fake_runner._model_path = str(model_path)
    fake_runner._available = True
    monkeypatch.setattr(smollm, "_get_runner", lambda: fake_runner)
    with patch("celina_pkg.gear0_5_smolLM.subprocess.run") as run:
        text, err = smollm.gear0_5_smolLM_generate("prompt")
    assert text is None
    assert err and "blocked" in err.lower()
    run.assert_not_called()
