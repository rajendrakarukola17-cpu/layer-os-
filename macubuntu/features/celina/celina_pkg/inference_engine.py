"""One inference contract; existing engines stay the implementation.

The abstract base is the only thing callers should depend on. Adapters wrap
what the repo already ships (owned llama-server, optional Ollama) without
changing their public APIs. Adding a backend means adding an adapter here,
not a second authority.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator


@dataclass(frozen=True)
class EngineHealth:
    ok: bool
    detail: str


class InferenceEngine(ABC):
    """Minimal contract: generate, stream, list models, report health."""

    name: str = "base"

    @abstractmethod
    def generate(self, prompt: str, **options: Any) -> str:
        raise NotImplementedError

    def stream(self, prompt: str, **options: Any) -> Iterator[str]:
        """Default streaming: one complete answer. Adapters may chunk it."""
        yield self.generate(prompt, **options)

    @abstractmethod
    def list_models(self) -> list[str]:
        raise NotImplementedError

    @abstractmethod
    def health(self) -> EngineHealth:
        raise NotImplementedError


class LlamaServerEngine(InferenceEngine):
    """Adapter over the existing owned llama-server lifecycle."""

    name = "llama-server"

    def __init__(self, model_path: str | Path, *, ctx: int = 4096, port: int = 8081) -> None:
        self.model_path = str(model_path)
        self.ctx = int(ctx)
        self.port = int(port)

    def generate(self, prompt: str, **options: Any) -> str:
        from .llama_server import LlamaServer

        server = LlamaServer(model_path=self.model_path, ctx=self.ctx, port=self.port)
        server.start_ready(self.model_path)
        try:
            reply = server.chat([{"role": "user", "content": prompt}], **options)
            return str(reply.get("choices", [{}])[0].get("message", {}).get("content", ""))
        finally:
            server.unload()

    def list_models(self) -> list[str]:
        return [Path(self.model_path).name]

    def health(self) -> EngineHealth:
        path = Path(self.model_path)
        return EngineHealth(
            path.is_file(), f"model file {'present' if path.is_file() else 'missing'}: {path.name}"
        )


class OllamaEngine(InferenceEngine):
    """Optional adapter for a local Ollama endpoint (never required)."""

    name = "ollama"

    def __init__(self, model: str = "qwen3:1.7b", endpoint: str = "http://127.0.0.1:11434") -> None:
        self.model = model
        self.endpoint = endpoint.rstrip("/")

    def generate(self, prompt: str, **options: Any) -> str:
        import json
        import urllib.request

        payload = json.dumps(
            {"model": self.model, "prompt": prompt, "stream": False, **options}
        ).encode()
        request = urllib.request.Request(  # noqa: S310 - loopback endpoint only
            self.endpoint + "/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:  # nosec B310 - fixed loopback endpoint
            return str(json.load(response).get("response", ""))

    def list_models(self) -> list[str]:
        return [self.model]

    def health(self) -> EngineHealth:
        import urllib.request

        try:
            with urllib.request.urlopen(self.endpoint + "/api/tags", timeout=1) as response:  # nosec B310 - loopback
                return EngineHealth(response.status == 200, f"ollama at {self.endpoint}")
        except Exception as exc:  # noqa: BLE001 - health must never raise
            return EngineHealth(False, f"ollama unavailable: {type(exc).__name__}")
