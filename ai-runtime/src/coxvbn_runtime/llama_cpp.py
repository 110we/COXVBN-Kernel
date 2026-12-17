"""Optional llama.cpp backend for local GGUF models."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Any, Iterator

from .device import DeviceConfig
from .engine import EngineUnavailable, GenerateRequest, GenerateResult
from .registry import ModelRegistry


class LlamaCppEngine:
    """Lazy-load GGUF models and place layers according to CPU/GPU/hybrid mode."""

    def __init__(
        self,
        registry: ModelRegistry,
        llama_factory: Callable[..., Any] | None = None,
        *,
        n_ctx: int | None = None,
        n_gpu_layers: int | None = None,
        device_config: DeviceConfig | None = None,
        gpu_support_checker: Callable[[], bool] | None = None,
    ) -> None:
        self.registry = registry
        self._llama_factory = llama_factory
        self.n_ctx = n_ctx or int(os.getenv("COXVBN_N_CTX", "4096"))
        self.device_config = device_config or DeviceConfig.from_env()
        # Keep explicit constructor overrides for controlled tests/integrations.
        if n_gpu_layers is not None:
            if n_gpu_layers < 0:
                self.device_config = DeviceConfig("gpu", -1)
            elif n_gpu_layers == 0:
                self.device_config = DeviceConfig("cpu", 0)
            else:
                self.device_config = DeviceConfig("hybrid", n_gpu_layers)
        self.n_gpu_layers = self.device_config.n_gpu_layers
        self._gpu_support_checker = gpu_support_checker
        self._instances: dict[str, Any] = {}

    @property
    def runtime_info(self) -> dict:
        return {
            "backend": "llama.cpp",
            "device_mode": self.device_config.mode,
            "n_gpu_layers": self.n_gpu_layers,
            "n_ctx": self.n_ctx,
        }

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

    def _ensure_gpu_support(self) -> None:
        if self.n_gpu_layers == 0:
            return
        checker = self._gpu_support_checker
        if checker is None:
            try:
                from llama_cpp import llama_supports_gpu_offload
                checker = llama_supports_gpu_offload
            except ImportError:
                checker = None
        if checker is None or not checker():
            raise EngineUnavailable(
                f"{self.device_config.mode} mode requested, but this llama-cpp-python "
                "build does not report GPU offload support. Install a GPU-enabled build "
                "or select CPU mode."
            )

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
            self._ensure_gpu_support()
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
