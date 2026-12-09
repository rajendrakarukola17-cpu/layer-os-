"""Unverified neural embedding must degrade to the deterministic fallback.

The ONNX embed path synthesized token IDs from Python's randomized hash(),
so identical text embedded differently in every process, and vectors stored
by that path are not comparable to fallback vectors. Until a verified
tokenizer/input contract exists, embed() always uses the deterministic
sha256-based fallback and backend_status() must not open the Bekko session.
Stored-vector migration/rebuild is a separate reviewed plan; none is done here.
"""
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

try:  # config.py (protected) imports POSIX-only fcntl at module load.
    import fcntl  # noqa: F401
except ModuleNotFoundError:  # Windows-only: gear0's import chain needs the name to exist.
    _fcntl_stub = types.ModuleType("fcntl")
    _fcntl_stub.LOCK_EX = 2
    _fcntl_stub.LOCK_UN = 8
    _fcntl_stub.LOCK_SH = 1
    _fcntl_stub.LOCK_NB = 4

    def _no_flock(*_a, **_k):
        raise NotImplementedError("fcntl.flock exercised under the Windows test shim")

    _fcntl_stub.flock = _no_flock
    sys.modules["fcntl"] = _fcntl_stub

    _pwd_stub = types.ModuleType("pwd")

    def _no_pwd(_name):
        raise KeyError(_name)  # config.py falls back to Path.home() on KeyError

    _pwd_stub.getpwnam = _no_pwd
    _pwd_stub.getpwuid = _no_pwd
    sys.modules["pwd"] = _pwd_stub
    if not hasattr(os, "getuid"):
        os.getuid = lambda: 0  # config.py builds a socket path from it at import
    if not hasattr(os, "geteuid"):
        os.geteuid = lambda: 0

from celina_pkg import gear0  # noqa: E402


def _as_list(vec):
    return [float(x) for x in vec]


def test_embed_uses_fallback_without_opening_onnx_session(monkeypatch):
    def forbidden(_filename):
        pytest.fail("unverified embedder session must not be opened")

    monkeypatch.setattr(gear0, "_onnx_session", forbidden)
    result = gear0.embed("reset account password")
    assert _as_list(result) == pytest.approx(gear0._fallback_embed("reset account password"))


def test_status_labels_embed_fallback_and_does_not_open_bekko_session(monkeypatch):
    calls = []
    monkeypatch.setattr(gear0, "_onnx_session", lambda name: calls.append(name) or object())
    status = gear0.backend_status()
    assert status["embed"] == "fallback"
    assert gear0._BEKKO_FILE not in calls
    # Extract is regex-only (never invokes ONNX): status must say so
    # without opening the GLiNER session.
    assert status["extract"] == "fallback"
    assert gear0._GLINER_FILE not in calls


def test_embed_empty_text_is_deterministic_fallback(monkeypatch):
    monkeypatch.setattr(gear0, "_onnx_session", lambda _name: pytest.fail("unexpected model load"))
    assert _as_list(gear0.embed("")) == pytest.approx(gear0._fallback_embed(""))


def test_embed_does_not_depend_on_python_hash_seed():
    script = '''
import json, sys, types
try:
    import fcntl  # noqa
except ModuleNotFoundError:
    stub = types.ModuleType("fcntl")
    stub.LOCK_EX, stub.LOCK_UN, stub.LOCK_SH, stub.LOCK_NB = 2, 8, 1, 4
    stub.flock = lambda *a, **k: (_ for _ in ()).throw(NotImplementedError("shim"))
    sys.modules["fcntl"] = stub
    pwd_stub = types.ModuleType("pwd")
    pwd_stub.getpwnam = lambda name: (_ for _ in ()).throw(KeyError(name))
    pwd_stub.getpwuid = lambda uid: (_ for _ in ()).throw(KeyError(uid))
    sys.modules["pwd"] = pwd_stub
    import os as _os
    if not hasattr(_os, "getuid"):
        _os.getuid = lambda: 0
        _os.geteuid = lambda: 0
from celina_pkg import gear0
class FakeSession:
    def get_inputs(self):
        class Input:
            name = "input_ids"
        return [Input()]
    def run(self, outputs, inputs):
        import numpy as np
        ids = inputs["input_ids"]
        return [np.array([[float(int(x) % 7) for x in ids[0]] * 384], dtype=np.float32)]
gear0._onnx_session = lambda _: FakeSession()
vec = gear0.embed("reset account password")
print(json.dumps([round(float(x), 6) for x in vec]))
print(json.dumps([round(float(x), 6) for x in gear0._fallback_embed("reset account password")]))
'''
    outputs = []
    celina_root = str(Path(gear0.__file__).resolve().parents[1])
    for seed in ("1", "2"):
        existing = os.environ.get("PYTHONPATH", "")
        env = dict(
            os.environ,
            PYTHONHASHSEED=seed,
            PYTHONPATH=celina_root + (os.pathsep + existing if existing else ""),
        )
        proc = subprocess.run([sys.executable, "-c", script], env=env, check=True,
                              capture_output=True, text=True, timeout=30)
        lines = proc.stdout.strip().splitlines()
        outputs.append((json.loads(lines[0]), json.loads(lines[1])))
    assert outputs[0] == outputs[1], "embed() must not depend on PYTHONHASHSEED"
    assert outputs[0][0] == outputs[0][1], "embed() must equal the deterministic fallback"
