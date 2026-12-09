"""LlamaServer served-model identity: lenient legacy vs strict parsing.

Characterization tests pin current served_model() behavior (duplicate
JSON keys last-wins, first identity field wins, first /v1/models entry
wins) and the new served_model_strict() contract Gear 0.5 prefers:
ambiguous identity (duplicate keys, conflicting fields, multiple
models) is refused instead of guessed. Real servers are not involved;
urlopen is faked per-URL.
"""
import json

import pytest

from celina_pkg import llama_server


class FakeResponse:
    def __init__(self, body: bytes, status=200):
        self._body = body
        self.status = status

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _server(monkeypatch, props_body: bytes, models_body: bytes | None = None):
    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if url.endswith("/props"):
            return FakeResponse(props_body)
        if url.endswith("/v1/models"):
            return FakeResponse(models_body if models_body is not None else b'{"data": []}')
        if url.endswith("/health"):
            return FakeResponse(b"{}")
        raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(llama_server.urllib.request, "urlopen", fake_urlopen)
    return llama_server.LlamaServer(model_path="/models/wanted.gguf", port=18099)


def test_lenient_served_model_duplicate_keys_last_wins(monkeypatch):
    server = _server(monkeypatch, b'{"model_path": "first.gguf", "model_path": "second.gguf"}')
    assert server.served_model() == "second.gguf"  # current lenient behavior


def test_strict_duplicate_keys_refused(monkeypatch):
    server = _server(monkeypatch, b'{"model_path": "wanted.gguf", "model_path": "wanted.gguf"}')
    served, reason = server.served_model_strict()
    assert served is None and reason == "duplicate-keys"


def test_lenient_served_model_first_field_wins(monkeypatch):
    server = _server(monkeypatch, b'{"model_path": "a.gguf", "model_alias": "b.gguf"}')
    assert server.served_model() == "a.gguf"  # current precedence


def test_strict_conflicting_fields_refused(monkeypatch):
    server = _server(monkeypatch, b'{"model_path": "a.gguf", "model_alias": "b.gguf"}')
    served, reason = server.served_model_strict()
    assert served is None and reason == "conflicting-fields"


def test_strict_consistent_fields_accepted(monkeypatch):
    server = _server(
        monkeypatch,
        b'{"model_path": "/models/wanted.gguf", "model_alias": "wanted.gguf"}',
    )
    served, reason = server.served_model_strict()
    assert served is not None and reason == ""
    assert llama_server._same_model(served, "/models/wanted.gguf")


def test_lenient_served_model_first_model_entry_wins(monkeypatch):
    server = _server(
        monkeypatch, b"{}",
        b'{"data": [{"id": "first.gguf"}, {"id": "second.gguf"}]}',
    )
    assert server.served_model() == "first.gguf"  # current behavior


def test_strict_multiple_models_refused(monkeypatch):
    server = _server(
        monkeypatch, b"{}",
        b'{"data": [{"id": "first.gguf"}, {"id": "second.gguf"}]}',
    )
    served, reason = server.served_model_strict()
    assert served is None and reason == "multiple-models"


def test_strict_single_model_entry_accepted(monkeypatch):
    server = _server(monkeypatch, b"{}", b'{"data": [{"id": "wanted.gguf"}]}')
    served, reason = server.served_model_strict()
    assert served == "wanted.gguf" and reason == ""


def test_strict_no_identity_anywhere(monkeypatch):
    server = _server(monkeypatch, b"{}")
    served, reason = server.served_model_strict()
    assert served is None and reason == "no-identity"
