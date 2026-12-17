"""Optional llama.cpp backend for local GGUF models."""
from __future__ import annotations

import os
import time
import inspect
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Any, Iterator

from .device import DeviceConfig, _positive_env
from .engine import EngineUnavailable, GenerateRequest, GenerateResult
from .hardware import probe_hardware
from .registry import ModelRegistry


class LlamaCppEngine:
    """Lazy-load GGUF models with explicit or best-effort automatic placement."""

    def __init__(
        self,
        registry: ModelRegistry,
        llama_factory: Callable[..., Any] | None = None,
        *,
        n_ctx: int | None = None,
        n_gpu_layers: int | None = None,
        device_config: DeviceConfig | None = None,
        gpu_support_checker: Callable[[], bool] | None = None,
        gpu_memory_checker: Callable[[], int | None] | None = None,
    ) -> None:
        self.registry = registry
        self._llama_factory = llama_factory
        self.n_ctx = n_ctx or int(os.getenv("COXVBN_N_CTX", "4096"))
        self.device_config = device_config or DeviceConfig.from_env()
        if n_gpu_layers is not None:
            if n_gpu_layers < 0:
                self.device_config = DeviceConfig("gpu", -1)
            elif n_gpu_layers == 0:
                self.device_config = DeviceConfig("cpu", 0)
            else:
                self.device_config = DeviceConfig("hybrid", n_gpu_layers)
        self.n_gpu_layers = self.device_config.n_gpu_layers
        self._gpu_support_checker = gpu_support_checker
        self._gpu_memory_checker = gpu_memory_checker
        self._instances: dict[str, Any] = {}
        self._active_devices: dict[str, dict] = {}
        self._hardware_snapshot = None
        self._loaded_at: dict[str, str] = {}
        self._performance: dict[str, dict] = {}
        self._state_lock = threading.RLock()
        self._active_uses: dict[str, int] = {}
        self._last_used: dict[str, float] = {}
        self._inference_locks: dict[str, threading.Lock] = {}
        self._effective_init_parameters: dict[str, dict] = {}

    @property
    def runtime_info(self) -> dict:
        active = next(iter(self._active_devices.values()), None)
        snapshot = self._snapshot()
        return {
            "backend": "llama.cpp",
            "requested_mode": self.device_config.mode,
            "device_mode": active["selected_mode"] if active else ("pending" if self.device_config.mode == "auto" else self.device_config.mode),
            "n_gpu_layers": active["n_gpu_layers"] if active else (None if self.device_config.mode == "auto" else self.n_gpu_layers),
            "hardware": ({
                "platform": snapshot.platform,
                "accelerator": snapshot.accelerator,
                "total_vram_bytes": snapshot.total_vram_bytes,
                "used_vram_bytes": snapshot.used_vram_bytes,
                "free_vram_bytes": snapshot.free_vram_bytes,
                "total_ram_bytes": snapshot.total_ram_bytes,
                "used_ram_bytes": snapshot.used_ram_bytes,
                "available_ram_bytes": snapshot.available_ram_bytes,
                "probe_note": snapshot.probe_note,
            } if snapshot else None),
            "selection_reason": active["reason"] if active else (
                "Automatic placement is resolved when a model is first loaded."
                if self.device_config.mode == "auto" else "Explicit device mode."
            ),
            "n_ctx": self.n_ctx,
            "loaded_models": len(self._instances),
            "max_loaded_models": self._max_loaded_models(),
            "loaded_model_file_bytes": self._loaded_model_file_bytes(),
            "model_memory_budget_bytes": self._model_memory_budget_bytes(),
            "model_memory_budget_note": (
                "Budget accounting uses GGUF file sizes as a conservative residency proxy, "
                "not measured per-model RAM/VRAM allocation."
            ),
        }

    def _factory(self) -> Callable[..., Any]:
        if self._llama_factory is not None:
            return self._llama_factory
        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise EngineUnavailable(
                "llama-cpp-python is not installed in this environment. Reinstall the COXVBN AI Runtime package with its required dependencies."
            ) from exc
        self._llama_factory = Llama
        return Llama

    def _gpu_supported(self) -> bool:
        checker = self._gpu_support_checker
        if checker is None:
            try:
                from llama_cpp import llama_supports_gpu_offload
                checker = llama_supports_gpu_offload
            except (ImportError, AttributeError):
                checker = None
        try:
            return bool(checker and checker())
        except Exception:
            return False

    def _snapshot(self):
        if self._hardware_snapshot is None:
            self._hardware_snapshot = probe_hardware()
        return self._hardware_snapshot

    def _free_gpu_memory(self) -> int | None:
        if self._gpu_memory_checker is not None:
            try:
                return self._gpu_memory_checker()
            except Exception:
                return None
        return self._snapshot().free_vram_bytes

    def _ensure_gpu_support(self, config: DeviceConfig) -> None:
        if config.n_gpu_layers == 0:
            return
        if not self._gpu_supported():
            raise EngineUnavailable(
                f"{config.mode} mode requested, but this llama-cpp-python build does not "
                "report GPU offload support. Install a GPU-enabled build or select CPU mode."
            )

    def _select_auto_device(self, model_path: Path) -> tuple[DeviceConfig, str]:
        if not self._gpu_supported():
            return DeviceConfig("cpu", 0), "No GPU-enabled llama.cpp backend detected; using CPU."
        free_bytes = self._free_gpu_memory()
        if free_bytes is None:
            return DeviceConfig("cpu", 0), "GPU memory could not be measured safely; using CPU."
        model_bytes = model_path.stat().st_size
        fraction = float(os.getenv("COXVBN_AUTO_GPU_MEMORY_FRACTION", "0.80"))
        if not 0.10 <= fraction <= 0.95:
            raise EngineUnavailable("COXVBN_AUTO_GPU_MEMORY_FRACTION must be between 0.10 and 0.95.")
        try:
            context_reserve = int(os.getenv("COXVBN_AUTO_CONTEXT_RESERVE_BYTES", str(1024**3)))
        except ValueError as exc:
            raise EngineUnavailable("COXVBN_AUTO_CONTEXT_RESERVE_BYTES must be an integer.") from exc
        if context_reserve < 0:
            raise EngineUnavailable("COXVBN_AUTO_CONTEXT_RESERVE_BYTES cannot be negative.")
        # GGUF size is a rough weights proxy; reserve extra for KV cache and compute buffers.
        estimated_need = int(model_bytes / fraction) + context_reserve
        snapshot = self._snapshot() if self._gpu_memory_checker is None else None
        if free_bytes >= estimated_need:
            source = snapshot.accelerator if snapshot else "injected probe"
            return DeviceConfig("gpu", -1), (
                f"{source}: {free_bytes} free VRAM bytes; estimated model budget "
                f"{estimated_need} bytes including context reserve. Selected full GPU offload."
            )
        minimum_hybrid = int(os.getenv("COXVBN_AUTO_MIN_GPU_MEMORY_GB", "2")) * 1024**3
        if free_bytes >= minimum_hybrid:
            layers = _positive_env("COXVBN_AUTO_HYBRID_GPU_LAYERS", 8)
            source = snapshot.accelerator if snapshot else "injected probe"
            return DeviceConfig("hybrid", layers), (
                f"{source}: {free_bytes} free VRAM bytes is below the full-offload "
                f"estimate ({estimated_need} bytes); requesting {layers} GPU layers."
            )
        return DeviceConfig("cpu", 0), (
            f"Available GPU memory ({free_bytes} bytes) is below the hybrid threshold; using CPU."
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

    def _max_loaded_models(self) -> int:
        try:
            value = int(os.getenv("COXVBN_MAX_LOADED_MODELS", "1"))
        except ValueError as exc:
            raise EngineUnavailable("COXVBN_MAX_LOADED_MODELS must be an integer.") from exc
        if value < 1:
            raise EngineUnavailable("COXVBN_MAX_LOADED_MODELS must be at least 1.")
        return value

    def _model_file_bytes(self, name: str) -> int:
        metadata = self.registry.get(name)
        if metadata is None:
            raise EngineUnavailable(f"Model is not registered: {name}")
        try:
            return self._model_path(metadata).stat().st_size
        except OSError as exc:
            raise EngineUnavailable(f"Cannot inspect model size for '{name}': {exc}") from exc

    def _loaded_model_file_bytes(self) -> int:
        return sum(self._model_file_bytes(name) for name in self._instances)

    @staticmethod
    def _model_memory_budget_bytes() -> int | None:
        raw = os.getenv("COXVBN_MODEL_MEMORY_BUDGET_BYTES")
        if raw is None or not raw.strip():
            return None
        try:
            value = int(raw)
        except ValueError as exc:
            raise EngineUnavailable("COXVBN_MODEL_MEMORY_BUDGET_BYTES must be an integer.") from exc
        if value <= 0:
            raise EngineUnavailable("COXVBN_MODEL_MEMORY_BUDGET_BYTES must be greater than zero.")
        return value

    def _ensure_capacity(self, incoming_name: str) -> None:
        limit = self._max_loaded_models()
        budget = self._model_memory_budget_bytes()
        incoming_bytes = self._model_file_bytes(incoming_name)
        if budget is not None and incoming_bytes > budget:
            raise EngineUnavailable(
                f"Model '{incoming_name}' GGUF file size ({incoming_bytes} bytes) exceeds "
                f"COXVBN_MODEL_MEMORY_BUDGET_BYTES ({budget} bytes)."
            )
        while incoming_name not in self._instances:
            count_full = len(self._instances) >= limit
            bytes_full = budget is not None and (
                self._loaded_model_file_bytes() + incoming_bytes > budget
            )
            if not count_full and not bytes_full:
                break
            candidates = [name for name in self._instances if self._active_uses.get(name, 0) == 0]
            if not candidates:
                reason = "memory budget" if bytes_full else "loaded-model limit"
                raise EngineUnavailable(
                    f"{reason.capitalize()} reached and every loaded model is serving requests. "
                    "Increase COXVBN_MODEL_MEMORY_BUDGET_BYTES/COXVBN_MAX_LOADED_MODELS "
                    "or retry after requests finish."
                )
            victim = min(candidates, key=lambda name: self._last_used.get(name, 0.0))
            self._instances.pop(victim, None)
            self._effective_init_parameters.pop(victim, None)
            self._active_devices.pop(victim, None)
            self._loaded_at.pop(victim, None)
            self._performance.pop(victim, None)
            self._last_used.pop(victim, None)
            self._inference_locks.pop(victim, None)

    @staticmethod
    def _env_int(name: str, default: int, minimum: int = 1) -> int:
        try:
            value = int(os.getenv(name, str(default)))
        except ValueError as exc:
            raise EngineUnavailable(f"{name} must be an integer.") from exc
        if value < minimum:
            raise EngineUnavailable(f"{name} must be at least {minimum}.")
        return value

    @staticmethod
    def _env_bool(name: str, default: bool) -> bool:
        raw = os.getenv(name, "true" if default else "false").strip().lower()
        if raw in {"1", "true", "yes", "on"}:
            return True
        if raw in {"0", "false", "no", "off"}:
            return False
        raise EngineUnavailable(f"{name} must be a boolean (true/false).")

    def _create_model(self, path: Path, config: DeviceConfig) -> tuple[Any, dict]:
        factory = self._factory()
        requested = {
            "model_path": str(path),
            "n_ctx": self.n_ctx,
            "n_gpu_layers": config.n_gpu_layers,
            "n_batch": self._env_int("COXVBN_N_BATCH", 512),
            "n_ubatch": self._env_int("COXVBN_N_UBATCH", 128),
            "n_threads": self._env_int("COXVBN_N_THREADS", os.cpu_count() or 4),
            "n_threads_batch": self._env_int("COXVBN_N_THREADS_BATCH", os.cpu_count() or 4),
            "use_mmap": self._env_bool("COXVBN_USE_MMAP", True),
            "use_mlock": self._env_bool("COXVBN_USE_MLOCK", False),
            "offload_kqv": self._env_bool("COXVBN_OFFLOAD_KQV", True),
            "flash_attn": self._env_bool("COXVBN_FLASH_ATTN", False),
            "verbose": False,
        }
        try:
            signature = inspect.signature(factory)
            accepts_kwargs = any(
                parameter.kind == inspect.Parameter.VAR_KEYWORD
                for parameter in signature.parameters.values()
            )
            supported = requested if accepts_kwargs else {
                key: value for key, value in requested.items()
                if key in signature.parameters
            }
        except (TypeError, ValueError):
            # Some C-extension callables do not expose signatures. Let the backend
            # validate its own arguments rather than silently dropping settings.
            supported = requested
        instance = factory(**supported)
        return instance, {key: value for key, value in supported.items() if key != "model_path"}

    def _load(self, name: str, metadata: dict) -> Any:
        with self._state_lock:
            return self._load_unlocked(name, metadata)

    def _load_unlocked(self, name: str, metadata: dict) -> Any:
        if name not in self._instances:
            path = self._model_path(metadata)
            if self.device_config.mode == "auto":
                config, reason = self._select_auto_device(path)
            else:
                config = self.device_config
                reason = "Explicit device mode."
            self._ensure_gpu_support(config)
            self._ensure_capacity(name)
            try:
                instance, effective_parameters = self._create_model(path, config)
            except Exception as exc:
                # Auto mode has a safe CPU fallback; explicit modes never silently change.
                if self.device_config.mode != "auto" or config.mode == "cpu":
                    raise EngineUnavailable(f"Failed to load GGUF model '{name}': {exc}") from exc
                try:
                    instance, effective_parameters = self._create_model(path, DeviceConfig("cpu", 0))
                    config = DeviceConfig("cpu", 0)
                    reason += f" GPU placement failed ({exc}); retried successfully on CPU."
                except Exception as fallback_exc:
                    raise EngineUnavailable(
                        f"Automatic placement and CPU fallback both failed for '{name}': {fallback_exc}"
                    ) from fallback_exc
            self._instances[name] = instance
            self._effective_init_parameters[name] = effective_parameters
            self._inference_locks[name] = threading.Lock()
            self._loaded_at[name] = datetime.now(timezone.utc).isoformat()
            self._last_used[name] = time.monotonic()
            self._active_devices[name] = {
                "selected_mode": config.mode,
                "n_gpu_layers": config.n_gpu_layers,
                "reason": reason,
            }
        self._last_used[name] = time.monotonic()
        return self._instances[name]


    @staticmethod
    def _json_safe_metadata(value: Any) -> Any:
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, dict):
            return {str(k): LlamaCppEngine._json_safe_metadata(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [LlamaCppEngine._json_safe_metadata(v) for v in value]
        return str(value)

    def model_info(self, name: str) -> dict:
        metadata = self.registry.get(name)
        if metadata is None:
            raise EngineUnavailable(f"Model is not registered: {name}")
        path = self._model_path(metadata)
        loaded = name in self._instances
        model = self._instances.get(name)
        gguf_metadata = getattr(model, "metadata", {}) if model is not None else {}
        if not isinstance(gguf_metadata, dict):
            gguf_metadata = {}
        runtime_parameters = {
            "n_ctx": self.n_ctx,
            "n_gpu_layers": self._active_devices.get(name, {}).get("n_gpu_layers"),
            "device_mode": self._active_devices.get(name, {}).get("selected_mode"),
            "requested_device_mode": self.device_config.mode,
            "temperature": float(os.getenv("COXVBN_TEMPERATURE", "0.7")),
            "max_tokens": int(os.getenv("COXVBN_MAX_TOKENS", "512")),
            **self._effective_init_parameters.get(name, {}),
        }
        for key in ("n_ctx", "n_vocab", "n_embd", "n_layer", "n_head"):
            attr = getattr(model, key, None) if model is not None else None
            try:
                value = attr() if callable(attr) else attr
                if isinstance(value, (int, float, str)):
                    runtime_parameters[key] = value
            except Exception:
                pass
        return {
            "name": name, "format": metadata.get("format", "gguf"),
            "file_name": path.name, "file_size_bytes": path.stat().st_size,
            "loaded": loaded, "loaded_at": self._loaded_at.get(name),
            "active_requests": self._active_uses.get(name, 0),
            "last_used_monotonic": self._last_used.get(name),
            "compatibility": {
                "backend": "llama.cpp",
                "format_supported": path.suffix.lower() == ".gguf",
                "file_present": path.is_file(),
                "status": "loaded_verified" if loaded else "registered_not_load_tested",
                "note": "A successful model load verifies runtime compatibility; registration alone does not."
            },
            "runtime_parameters": runtime_parameters,
            "placement": self._active_devices.get(name),
            "gguf_metadata": self._json_safe_metadata(gguf_metadata),
            "performance": self._performance.get(name),
        }

    def load_model(self, name: str) -> dict:
        metadata = self.registry.get(name)
        if metadata is None:
            raise EngineUnavailable(f"Model is not registered: {name}")
        self._load(name, metadata)
        return self.model_info(name)

    def warmup_model(self, name: str) -> dict:
        """Load a model and run a tiny non-user warmup completion on demand."""
        metadata = self.registry.get(name)
        if metadata is None:
            raise EngineUnavailable(f"Model is not registered: {name}")
        model = self._registered_model(GenerateRequest(name, ""))
        started = time.perf_counter()
        try:
            with self._inference_locks[name]:
                model.create_chat_completion(
                    messages=[{"role": "user", "content": " "}],
                    temperature=0.0,
                    max_tokens=1,
                )
            elapsed = max(time.perf_counter() - started, 1e-9)
            result = {
                "status": "warmed",
                "model": name,
                "warmup_elapsed_seconds": round(elapsed, 4),
                "note": "One-token warmup; this is not a quality or throughput benchmark.",
            }
            self._performance[name] = {
                **(self._performance.get(name) or {}),
                "warmup_elapsed_seconds": result["warmup_elapsed_seconds"],
            }
            return result
        except Exception as exc:
            raise EngineUnavailable(f"Model warmup failed for '{name}': {exc}") from exc
        finally:
            self._release_model(name)

    def unload_model(self, name: str) -> bool:
        with self._state_lock:
            if name not in self._instances:
                return False
            if self._active_uses.get(name, 0):
                raise EngineUnavailable(f"Cannot unload '{name}' while inference requests are active.")
            self._instances.pop(name, None)
            self._effective_init_parameters.pop(name, None)
            self._active_devices.pop(name, None)
            self._loaded_at.pop(name, None)
            self._performance.pop(name, None)
            self._last_used.pop(name, None)
            self._inference_locks.pop(name, None)
            import gc
            gc.collect()
            return True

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
        with self._state_lock:
            model = self._load(request.model, metadata)
            self._active_uses[request.model] = self._active_uses.get(request.model, 0) + 1
            self._last_used[request.model] = time.monotonic()
            return model

    def _release_model(self, name: str) -> None:
        with self._state_lock:
            active = self._active_uses.get(name, 0)
            if active <= 1:
                self._active_uses.pop(name, None)
            else:
                self._active_uses[name] = active - 1
            self._last_used[name] = time.monotonic()

    def generate(self, request: GenerateRequest) -> GenerateResult:
        model = self._registered_model(request)
        started = time.perf_counter()
        try:
            try:
                with self._inference_locks[request.model]:
                    output = model.create_chat_completion(
                        messages=self._messages(request),
                        temperature=float(os.getenv("COXVBN_TEMPERATURE", "0.7")),
                        max_tokens=int(os.getenv("COXVBN_MAX_TOKENS", "512")),
                    )
                response = output["choices"][0]["message"]["content"]
                elapsed = max(time.perf_counter() - started, 1e-9)
                usage = output.get("usage", {}) if isinstance(output, dict) else {}
                completion_tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
                self._performance[request.model] = {
                    "elapsed_seconds": round(elapsed, 4),
                    "prompt_tokens": usage.get("prompt_tokens") if isinstance(usage, dict) else None,
                    "completion_tokens": completion_tokens,
                    "tokens_per_second": round(completion_tokens / elapsed, 3)
                        if isinstance(completion_tokens, (int, float)) else None,
                    "streaming": False,
                }
            except Exception as exc:
                raise EngineUnavailable(f"llama.cpp inference failed: {exc}") from exc
            if not isinstance(response, str):
                raise EngineUnavailable("llama.cpp returned an invalid response payload.")
            return GenerateResult(model=request.model, response=response)
        finally:
            self._release_model(request.model)

    def generate_stream(self, request: GenerateRequest) -> Iterator[str]:
        def chunks() -> Iterator[str]:
            model = self._registered_model(request)
            started = time.perf_counter()
            characters = 0
            first_content_at = None
            try:
                with self._inference_locks[request.model]:
                    upstream = model.create_chat_completion(
                        messages=self._messages(request),
                        temperature=float(os.getenv("COXVBN_TEMPERATURE", "0.7")),
                        max_tokens=int(os.getenv("COXVBN_MAX_TOKENS", "512")),
                        stream=True,
                    )
                    for chunk in upstream:
                        choices = chunk.get("choices", [])
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})
                        content = delta.get("content")
                        if isinstance(content, str) and content:
                            if first_content_at is None:
                                first_content_at = time.perf_counter()
                            characters += len(content)
                            yield content
                elapsed = max(time.perf_counter() - started, 1e-9)
                self._performance[request.model] = {
                    "elapsed_seconds": round(elapsed, 4),
                    "streamed_characters": characters,
                    "time_to_first_content_seconds": round(first_content_at - started, 4) if first_content_at is not None else None,
                    "tokens_per_second": None,
                    "streaming": True,
                    "note": "Token throughput is not reported for streaming until backend token usage is available.",
                }
            except Exception as exc:
                raise EngineUnavailable(f"llama.cpp streaming inference failed: {exc}") from exc
            finally:
                self._release_model(request.model)

        return chunks()
