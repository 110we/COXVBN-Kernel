from pathlib import Path

import pytest

from coxvbn_runtime.device import DeviceConfig
from coxvbn_runtime.engine import EngineUnavailable, GenerateRequest
from coxvbn_runtime.llama_cpp import LlamaCppEngine
from coxvbn_runtime.registry import ModelRegistry


class FakeLlama:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def create_chat_completion(self, **kwargs):
        if kwargs.get("stream"):
            return iter([
                {"choices": [{"delta": {"content": "hello "}}]},
                {"choices": [{"delta": {"content": "world"}}]},
            ])
        return {"choices": [{"message": {"content": "local response"}}]}


def make_registry(tmp_path: Path):
    root = tmp_path / "models"
    root.mkdir()
    (root / "tiny.gguf").write_bytes(b"test fixture only")
    registry = ModelRegistry(root / "registry.json")
    registry.manifest.write_text(
        '{"models":[{"name":"tiny","format":"gguf","path":"tiny.gguf"}]}',
        encoding="utf-8",
    )
    return registry


def test_cpu_mode_uses_no_gpu_layers(monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "cpu")
    monkeypatch.delenv("COXVBN_N_GPU_LAYERS", raising=False)
    assert DeviceConfig.from_env() == DeviceConfig("cpu", 0)


def test_gpu_mode_offloads_all_layers(monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "gpu")
    config = DeviceConfig.from_env()
    assert config == DeviceConfig("gpu", -1)


def test_hybrid_mode_requires_positive_gpu_layer_count(monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "hybrid")
    monkeypatch.setenv("COXVBN_N_GPU_LAYERS", "12")
    assert DeviceConfig.from_env() == DeviceConfig("hybrid", 12)
    monkeypatch.setenv("COXVBN_N_GPU_LAYERS", "0")
    with pytest.raises(ValueError, match="positive"):
        DeviceConfig.from_env()


def test_invalid_device_mode_is_rejected(monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "tpu")
    with pytest.raises(ValueError, match="cpu, gpu, hybrid, or auto"):
        DeviceConfig.from_env()


def test_gpu_mode_requires_gpu_enabled_backend(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "gpu")
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(
        registry, llama_factory=FakeLlama, gpu_support_checker=lambda: False
    )
    with pytest.raises(EngineUnavailable, match="GPU offload support"):
        engine.generate(GenerateRequest("tiny", "hello"))


def test_hybrid_passes_selected_layer_count_to_backend(tmp_path):
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(
        registry,
        llama_factory=FakeLlama,
        device_config=DeviceConfig("hybrid", 7),
        gpu_support_checker=lambda: True,
    )
    engine.generate(GenerateRequest("tiny", "hello"))
    assert engine._instances["tiny"].kwargs["n_gpu_layers"] == 7


def test_cpu_passes_zero_gpu_layers_to_backend(tmp_path):
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(
        registry, llama_factory=FakeLlama, device_config=DeviceConfig("cpu", 0)
    )
    engine.generate(GenerateRequest("tiny", "hello"))
    assert engine._instances["tiny"].kwargs["n_gpu_layers"] == 0


def test_llama_cpp_adapter_loads_and_generates(tmp_path):
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    result = engine.generate(GenerateRequest("tiny", "hello", "be concise"))
    assert result.response == "local response"
    assert result.model == "tiny"
    assert len(engine._instances) == 1


def test_llama_cpp_adapter_streams_chunks(tmp_path):
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    assert list(engine.generate_stream(GenerateRequest("tiny", "hello"))) == ["hello ", "world"]


def test_model_path_cannot_escape_model_root(tmp_path):
    registry = make_registry(tmp_path)
    registry.manifest.write_text(
        '{"models":[{"name":"escape","format":"gguf","path":"../outside.gguf"}]}',
        encoding="utf-8",
    )
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    with pytest.raises(EngineUnavailable, match="escapes"):
        engine.generate(GenerateRequest("escape", "hello"))


def test_missing_model_file_is_rejected(tmp_path):
    registry = make_registry(tmp_path)
    registry.manifest.write_text(
        '{"models":[{"name":"missing","format":"gguf","path":"missing.gguf"}]}',
        encoding="utf-8",
    )
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    with pytest.raises(EngineUnavailable, match="does not exist"):
        engine.generate(GenerateRequest("missing", "hello"))


def test_non_gguf_model_is_rejected(tmp_path):
    registry = make_registry(tmp_path)
    registry.manifest.write_text(
        '{"models":[{"name":"other","format":"safetensors","path":"tiny.gguf"}]}',
        encoding="utf-8",
    )
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    with pytest.raises(EngineUnavailable, match="GGUF"):
        engine.generate(GenerateRequest("other", "hello"))



def test_auto_mode_selects_gpu_when_memory_is_sufficient(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "auto")
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(
        registry, llama_factory=FakeLlama,
        gpu_support_checker=lambda: True,
        gpu_memory_checker=lambda: 8 * 1024**3,
    )
    engine.generate(GenerateRequest("tiny", "hello"))
    assert engine._instances["tiny"].kwargs["n_gpu_layers"] == -1
    assert engine.runtime_info["device_mode"] == "gpu"


def test_auto_mode_selects_hybrid_when_gpu_memory_is_limited(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "auto")
    monkeypatch.setenv("COXVBN_AUTO_HYBRID_GPU_LAYERS", "6")
    registry = make_registry(tmp_path)
    (registry.root / "tiny.gguf").write_bytes(b"x" * 1)
    # Sparse allocation keeps the fixture small while exercising the VRAM heuristic.
    with (registry.root / "tiny.gguf").open("wb") as model_file:
        model_file.truncate(4 * 1024**3)
    engine = LlamaCppEngine(
        registry, llama_factory=FakeLlama,
        gpu_support_checker=lambda: True,
        gpu_memory_checker=lambda: 3 * 1024**3,
    )
    engine.generate(GenerateRequest("tiny", "hello"))
    assert engine._instances["tiny"].kwargs["n_gpu_layers"] == 6
    assert engine.runtime_info["device_mode"] == "hybrid"


def test_auto_mode_falls_back_to_cpu_without_gpu_support(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "auto")
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(
        registry, llama_factory=FakeLlama,
        gpu_support_checker=lambda: False,
        gpu_memory_checker=lambda: 8 * 1024**3,
    )
    engine.generate(GenerateRequest("tiny", "hello"))
    assert engine._instances["tiny"].kwargs["n_gpu_layers"] == 0
    assert engine.runtime_info["device_mode"] == "cpu"


def test_auto_mode_uses_cpu_when_gpu_memory_cannot_be_measured(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "auto")
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(
        registry, llama_factory=FakeLlama,
        gpu_support_checker=lambda: True,
        gpu_memory_checker=lambda: None,
    )
    engine.generate(GenerateRequest("tiny", "hello"))
    assert engine._instances["tiny"].kwargs["n_gpu_layers"] == 0
    assert engine.runtime_info["device_mode"] == "cpu"



def test_auto_mode_retries_on_cpu_when_gpu_model_load_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_DEVICE_MODE", "auto")
    registry = make_registry(tmp_path)
    calls = []

    class GpuFailsOnce:
        def __init__(self, **kwargs):
            calls.append(kwargs["n_gpu_layers"])
            if kwargs["n_gpu_layers"] != 0:
                raise RuntimeError("GPU memory allocation failed")

        def create_chat_completion(self, **kwargs):
            return {"choices": [{"message": {"content": "cpu fallback"}}]}

    engine = LlamaCppEngine(
        registry, llama_factory=GpuFailsOnce,
        gpu_support_checker=lambda: True,
        gpu_memory_checker=lambda: 8 * 1024**3,
    )
    result = engine.generate(GenerateRequest("tiny", "hello"))
    assert result.response == "cpu fallback"
    assert calls == [-1, 0]
    assert engine.runtime_info["device_mode"] == "cpu"
    assert "retried successfully on CPU" in engine.runtime_info["selection_reason"]


def test_model_info_reports_runtime_compatibility_and_lifecycle(tmp_path):
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    before = engine.model_info("tiny")
    assert before["loaded"] is False
    assert before["compatibility"]["status"] == "registered_not_load_tested"
    loaded = engine.load_model("tiny")
    assert loaded["loaded"] is True
    assert loaded["compatibility"]["status"] == "loaded_verified"
    assert loaded["runtime_parameters"]["n_ctx"] == engine.n_ctx
    assert engine.unload_model("tiny") is True
    assert engine.unload_model("tiny") is False


def test_loaded_model_limit_evicts_least_recently_used(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_MAX_LOADED_MODELS", "1")
    registry = make_registry(tmp_path)
    (registry.root / "second.gguf").write_bytes(b"second fixture")
    registry.manifest.write_text(
        '{"models":[{"name":"tiny","format":"gguf","path":"tiny.gguf"},'
        '{"name":"second","format":"gguf","path":"second.gguf"}]}',
        encoding="utf-8",
    )
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    engine.load_model("tiny")
    engine.load_model("second")
    assert set(engine._instances) == {"second"}
    assert engine.runtime_info["loaded_models"] == 1
    assert engine.runtime_info["max_loaded_models"] == 1


def test_active_model_is_not_unloaded_or_evicted(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_MAX_LOADED_MODELS", "1")
    registry = make_registry(tmp_path)
    (registry.root / "second.gguf").write_bytes(b"second fixture")
    registry.manifest.write_text(
        '{"models":[{"name":"tiny","format":"gguf","path":"tiny.gguf"},'
        '{"name":"second","format":"gguf","path":"second.gguf"}]}',
        encoding="utf-8",
    )
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    active = engine._registered_model(GenerateRequest("tiny", "hello"))
    assert active is engine._instances["tiny"]
    with pytest.raises(EngineUnavailable, match="active"):
        engine.unload_model("tiny")
    with pytest.raises(EngineUnavailable, match="every loaded model"):
        engine.generate(GenerateRequest("second", "hello"))
    engine._release_model("tiny")
    assert engine.unload_model("tiny") is True


def test_stream_does_not_pin_model_until_consumed(tmp_path):
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    stream = engine.generate_stream(GenerateRequest("tiny", "hello"))
    assert engine._active_uses.get("tiny", 0) == 0
    assert list(stream) == ["hello ", "world"]
    assert engine._active_uses.get("tiny", 0) == 0



def test_runtime_tuning_parameters_are_passed_and_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_N_BATCH", "256")
    monkeypatch.setenv("COXVBN_N_UBATCH", "64")
    monkeypatch.setenv("COXVBN_N_THREADS", "3")
    monkeypatch.setenv("COXVBN_N_THREADS_BATCH", "2")
    monkeypatch.setenv("COXVBN_USE_MMAP", "false")
    monkeypatch.setenv("COXVBN_USE_MLOCK", "true")
    monkeypatch.setenv("COXVBN_OFFLOAD_KQV", "false")
    monkeypatch.setenv("COXVBN_FLASH_ATTN", "true")
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    engine.load_model("tiny")
    kwargs = engine._instances["tiny"].kwargs
    assert kwargs["n_batch"] == 256
    assert kwargs["n_ubatch"] == 64
    assert kwargs["n_threads"] == 3
    assert kwargs["n_threads_batch"] == 2
    assert kwargs["use_mmap"] is False
    assert kwargs["use_mlock"] is True
    assert kwargs["offload_kqv"] is False
    assert kwargs["flash_attn"] is True
    info = engine.model_info("tiny")["runtime_parameters"]
    assert info["n_batch"] == 256
    assert info["flash_attn"] is True


def test_runtime_tuning_filters_unsupported_constructor_parameters(tmp_path):
    registry = make_registry(tmp_path)
    calls = []

    class OlderLlama:
        def __init__(self, model_path, n_ctx, n_gpu_layers, verbose=False):
            calls.append({"model_path": model_path, "n_ctx": n_ctx,
                          "n_gpu_layers": n_gpu_layers, "verbose": verbose})

        def create_chat_completion(self, **kwargs):
            return {"choices": [{"message": {"content": "ok"}}]}

    engine = LlamaCppEngine(registry, llama_factory=OlderLlama)
    engine.load_model("tiny")
    assert set(calls[0]) == {"model_path", "n_ctx", "n_gpu_layers", "verbose"}
    assert "n_batch" not in engine.model_info("tiny")["runtime_parameters"]


def test_invalid_runtime_tuning_values_are_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_N_BATCH", "0")
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    with pytest.raises(EngineUnavailable, match="COXVBN_N_BATCH"):
        engine.load_model("tiny")


def test_on_demand_warmup_loads_model_and_records_elapsed_time(tmp_path):
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    result = engine.warmup_model("tiny")
    assert result["status"] == "warmed"
    assert result["model"] == "tiny"
    assert result["warmup_elapsed_seconds"] >= 0
    assert engine.model_info("tiny")["performance"]["warmup_elapsed_seconds"] >= 0
    assert engine._active_uses.get("tiny", 0) == 0


def test_model_byte_budget_evicts_lru_inactive_model(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_MAX_LOADED_MODELS", "4")
    monkeypatch.setenv("COXVBN_MODEL_MEMORY_BUDGET_BYTES", "25")
    registry = make_registry(tmp_path)
    (registry.root / "second.gguf").write_bytes(b"second fixture")
    registry.manifest.write_text(
        '{"models":[{"name":"tiny","format":"gguf","path":"tiny.gguf"},'
        '{"name":"second","format":"gguf","path":"second.gguf"}]}',
        encoding="utf-8",
    )
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    engine.load_model("tiny")
    engine.load_model("second")
    assert set(engine._instances) == {"second"}
    assert engine.runtime_info["loaded_model_file_bytes"] == len(b"second fixture")
    assert engine.runtime_info["model_memory_budget_bytes"] == 25


def test_model_larger_than_byte_budget_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_MODEL_MEMORY_BUDGET_BYTES", "4")
    registry = make_registry(tmp_path)
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    with pytest.raises(EngineUnavailable, match="exceeds COXVBN_MODEL_MEMORY_BUDGET_BYTES"):
        engine.load_model("tiny")


def test_byte_budget_does_not_evict_active_model(tmp_path, monkeypatch):
    monkeypatch.setenv("COXVBN_MAX_LOADED_MODELS", "4")
    monkeypatch.setenv("COXVBN_MODEL_MEMORY_BUDGET_BYTES", "25")
    registry = make_registry(tmp_path)
    (registry.root / "second.gguf").write_bytes(b"second fixture")
    registry.manifest.write_text(
        '{"models":[{"name":"tiny","format":"gguf","path":"tiny.gguf"},'
        '{"name":"second","format":"gguf","path":"second.gguf"}]}',
        encoding="utf-8",
    )
    engine = LlamaCppEngine(registry, llama_factory=FakeLlama)
    engine._registered_model(GenerateRequest("tiny", "active"))
    with pytest.raises(EngineUnavailable, match="every loaded model is serving requests"):
        engine.load_model("second")
    engine._release_model("tiny")


def test_failed_model_load_leaves_clean_state_and_can_retry(tmp_path):
    registry = make_registry(tmp_path)
    attempts = []

    class FlakyFactory:
        def __init__(self, **kwargs):
            attempts.append(kwargs)
            if len(attempts) == 1:
                raise RuntimeError("temporary backend initialization failure")

        def create_chat_completion(self, **kwargs):
            return {"choices": [{"message": {"content": "recovered"}}]}

    engine = LlamaCppEngine(registry, llama_factory=FlakyFactory)
    with pytest.raises(EngineUnavailable, match="temporary backend initialization failure"):
        engine.load_model("tiny")

    assert "tiny" not in engine._instances
    assert "tiny" not in engine._active_devices
    assert "tiny" not in engine._inference_locks
    assert engine._active_uses.get("tiny", 0) == 0

    result = engine.generate(GenerateRequest("tiny", "retry"))
    assert result.response == "recovered"
    assert len(attempts) == 2
    assert engine._active_uses.get("tiny", 0) == 0
