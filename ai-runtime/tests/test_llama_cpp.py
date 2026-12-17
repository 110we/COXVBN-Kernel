from pathlib import Path

import pytest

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
