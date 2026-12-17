"""InferenceEngine contract and adapters."""

from __future__ import annotations

from celina_pkg.inference_engine import (
    EngineHealth,
    InferenceEngine,
    LlamaServerEngine,
    OllamaEngine,
)


class _FakeEngine(InferenceEngine):
    name = "fake"

    def generate(self, prompt: str, **options) -> str:
        return "echo:" + prompt

    def list_models(self) -> list[str]:
        return ["fake-model"]

    def health(self) -> EngineHealth:
        return EngineHealth(True, "fake healthy")


def test_contract_and_default_stream() -> None:
    engine: InferenceEngine = _FakeEngine()
    assert engine.generate("hi") == "echo:hi"
    assert list(engine.stream("hi")) == ["echo:hi"]
    assert engine.list_models() == ["fake-model"]
    assert engine.health().ok is True


def test_llama_adapter_health_reflects_model_file(tmp_path) -> None:
    missing = LlamaServerEngine(tmp_path / "nope.gguf")
    assert missing.health().ok is False
    model = tmp_path / "tiny.gguf"
    model.write_bytes(b"GGUF")
    present = LlamaServerEngine(model)
    assert present.health().ok is True
    assert present.list_models() == ["tiny.gguf"]


def test_ollama_adapter_health_never_raises() -> None:
    result = OllamaEngine(endpoint="http://127.0.0.1:1").health()
    assert result.ok is False
    assert "unavailable" in result.detail
