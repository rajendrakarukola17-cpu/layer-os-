"""Unverified neural reranking must degrade without creating a model session."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from celina_pkg import gear0


def test_rerank_uses_lexical_scores_without_opening_onnx(monkeypatch):
    def forbidden(_filename):
        pytest.fail("unverified reranker session must not be opened")
    monkeypatch.setattr(gear0, "_onnx_session", forbidden)
    query = "reset account password"
    docs = ["a penguin in Antarctica", "reset your account password"]
    result = gear0.rerank(query, docs)
    assert result[0][0] == docs[1]
    assert result == sorted([(doc, gear0._lexical_score(query, doc)) for doc in docs],
                            key=lambda row: row[1], reverse=True)


def test_status_labels_reranker_fallback_and_does_not_open_its_session(monkeypatch):
    calls = []
    monkeypatch.setattr(gear0, "_onnx_session", lambda name: calls.append(name) or object())
    status = gear0.backend_status()
    assert status["rerank"] == "fallback"
    assert gear0._RERANK_FILE not in calls
    # Embedder and extractor are likewise fallback-only (extract() never
    # invokes ONNX); status must not open any of their sessions.
    assert status["embed"] == "fallback" and status["extract"] == "fallback"
    assert gear0._BEKKO_FILE not in calls and gear0._GLINER_FILE not in calls


@pytest.mark.parametrize("docs", [[], ["", ""], ["one", "two", "three"]])
def test_rerank_empty_and_tied_scores_preserve_input_order(monkeypatch, docs):
    monkeypatch.setattr(gear0, "_onnx_session", lambda _name: pytest.fail("unexpected model load"))
    ranked = gear0.rerank("", docs)
    assert ranked == [(doc, 0.0) for doc in docs]


def test_rerank_results_do_not_depend_on_python_hash_seed():
    script = '''
import json, sys, types
try:
    import fcntl  # noqa
except ModuleNotFoundError:  # Windows: gear0's import chain needs POSIX names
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
        ids = inputs["input_ids"]
        import numpy as np
        return [np.array([[float(sum(int(x) for x in ids[0]))]])]
gear0._onnx_session = lambda _: FakeSession()
print(json.dumps(gear0.rerank("reset account", ["reset now", "account password"])))
'''
    results = []
    celina_root = str(Path(gear0.__file__).resolve().parents[1])
    for seed in ("1", "2"):
        existing = os.environ.get("PYTHONPATH", "")
        env = dict(
            os.environ,
            PYTHONHASHSEED=seed,
            PYTHONPATH=celina_root + (os.pathsep + existing if existing else ""),
        )
        proc = subprocess.run([sys.executable, "-c", script], env=env, check=True,
                              capture_output=True, text=True, timeout=15)
        results.append(json.loads(proc.stdout))
    assert results[0] == results[1]


def test_router_retrieval_boundary_uses_lexical_rerank(monkeypatch):
    from celina_pkg import router
    monkeypatch.setattr(gear0, "_onnx_session", lambda _: pytest.fail("unexpected model load"))
    docs = [{"text": "ocean tide", "id": 1},
            {"text": "account password reset", "id": 2},
            {"text": "account password reset", "id": 3}]
    ranked = router._agent2_rerank_docs("account password reset", docs)
    assert [doc["id"] for doc in ranked] == [2, 3, 1]
