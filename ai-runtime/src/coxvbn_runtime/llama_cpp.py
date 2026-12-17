"""Optional llama.cpp backend for local GGUF models."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Any, Iterator

from .engine import EngineUnavailable, GenerateRequest, GenerateResult
from .registry import ModelRegistry


class LlamaCppEngine:
    """Lazy-loads GGUF models through llama-cpp-python.

    Registry paths must resolve inside COXVBN_MODEL_DIR. Model files are treated
    as data; this adapter never downloads or executes arbitrary helper scripts.
    """

    def __init__(
        self,
        registry: ModelRegistry,
        llama_factory: Callable[..., Any] | None = None,
        *,
        n_ctx: int | None = None,
        n_gpu_layers: int | None = None,
    ) -> None:
        self.registry = registry
        self._llama_factory = llama_factory
        self.n_ctx = n_ctx or int(os.getenv("COXVBN_N_CTX", "4096"))
        self.n_gpu_layers = (
            n_gpu_layers
            if n_gpu_layers is not None
            else int(os.getenv("COXVBN_N_GPU_LAYERS", "0"))
        )
        self._instances: dict[str, Any] = {}

    def _factory(self) -> Callable[..., Any]:
        if self._llama_factory is not None:
            return self._llama_factory
        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise EngineUnavailable(
                "llama-cpp-python is not installed. Install the llama-cpp optional extra."
            ) from exc
        self._llama_factory = Llama
        return Llama

    def _model_path(self, metadata: dict) -> Path:
        root = self.registry.root.resolve()
        raw_path = metadata.get("path")
        if not isinstance(raw_path, str) or not raw_path:
            raise EngineUnavailable("Model registry entry has no valid 'path'.")
        candidate = (root / raw_path).resolve()
        if candidate != root and root not in candidate.parents:
            raise EngineUnavailable("Model path escapes the configured model directory.")
        if not candidate.is_file():
            raise EngineUnavailable(f"Model file does not exist: {candidate.name}")
        if candidate.suffix.lower() != ".gguf":
            raise EngineUnavailable("llama.cpp adapter currently accepts GGUF files only.")
        return candidate

    def _load(self, name: str, metadata: dict) -> Any:
        if name not in self._instances:
            path = self._model_path(metadata)
            try:
                self._instances[name] = self._factory()(
                    model_path=str(path),
                    n_ctx=self.n_ctx,
                    n_gpu_layers=self.n_gpu_layers,
                    verbose=False,
                )
            except EngineUnavailable:
                raise
            except Exception as exc:
                raise EngineUnavailable(f"Failed to load GGUF model '{name}': {exc}") from exc
        return self._instances[name]

    def _messages(self, request: GenerateRequest) -> list[dict[str, str]]:
        messages = []
        if request.system:
            messages.append({"role": "system", "content": request.system})
        messages.append({"role": "user", "content": request.prompt})
        return messages

    def _registered_model(self, request: GenerateRequest) -> Any:
        metadata = self.registry.get(request.model)
        if metadata is None:
            raise EngineUnavailable(f"Model is not registered: {request.model}")
        if metadata.get("format", "gguf").lower() != "gguf":
            raise EngineUnavailable("This backend supports GGUF model entries only.")
        return self._load(request.model, metadata)

    def generate(self, request: GenerateRequest) -> GenerateResult:
        model = self._registered_model(request)
        try:
            output = model.create_chat_completion(
                messages=self._messages(request),
                temperature=float(os.getenv("COXVBN_TEMPERATURE", "0.7")),
                max_tokens=int(os.getenv("COXVBN_MAX_TOKENS", "512")),
            )
            response = output["choices"][0]["message"]["content"]
        except Exception as exc:
            raise EngineUnavailable(f"llama.cpp inference failed: {exc}") from exc
        if not isinstance(response, str):
            raise EngineUnavailable("llama.cpp returned an invalid response payload.")
        return GenerateResult(model=request.model, response=response)

    def generate_stream(self, request: GenerateRequest) -> Iterator[str]:
        # Validate/load and create the upstream stream before returning it so
        # setup failures can still become an HTTP 503 response.
        model = self._registered_model(request)
        try:
            upstream = model.create_chat_completion(
                messages=self._messages(request),
                temperature=float(os.getenv("COXVBN_TEMPERATURE", "0.7")),
                max_tokens=int(os.getenv("COXVBN_MAX_TOKENS", "512")),
                stream=True,
            )
        except Exception as exc:
            raise EngineUnavailable(f"llama.cpp streaming setup failed: {exc}") from exc

        def chunks() -> Iterator[str]:
            try:
                for chunk in upstream:
                    choices = chunk.get("choices", [])
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {})
                    content = delta.get("content")
                    if isinstance(content, str) and content:
                        yield content
            except Exception as exc:
                raise EngineUnavailable(f"llama.cpp streaming inference failed: {exc}") from exc

        return chunks()
