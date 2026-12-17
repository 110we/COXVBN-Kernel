from coxvbn_runtime.app import create_app
from coxvbn_runtime.engine import GenerateResult
from coxvbn_runtime.registry import ModelRegistry
from fastapi.testclient import TestClient


class FakeEngine:
    def generate(self, request):
        return GenerateResult(request.model, "echo:" + request.prompt)


def client(tmp_path, engine=None):
    registry = ModelRegistry(tmp_path / "registry.json")
    registry.manifest.write_text('{"models":[{"name":"test-model","format":"gguf"}]}', encoding="utf-8")
    return TestClient(create_app(registry, engine))


def test_health_and_models(tmp_path):
    c = client(tmp_path)
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/api/tags").json()["models"][0]["name"] == "test-model"
    assert c.get("/v1/models").json()["data"][0]["id"] == "test-model"


def test_no_backend_is_explicit(tmp_path):
    r = client(tmp_path).post("/api/generate", json={"model":"test-model", "prompt":"hi"})
    assert r.status_code == 503


def test_fake_backend(tmp_path):
    r = client(tmp_path, FakeEngine()).post("/api/generate", json={"model":"test-model", "prompt":"hi"})
    assert r.status_code == 200 and r.json()["response"] == "echo:hi"


def test_unknown_model(tmp_path):
    r = client(tmp_path, FakeEngine()).post("/api/generate", json={"model":"missing", "prompt":"hi"})
    assert r.status_code == 404


def test_register_and_unregister_model_metadata_only(tmp_path):
    from pathlib import Path

    root = tmp_path / "models"
    root.mkdir()
    (root / "local.gguf").write_bytes(b"fixture")
    registry = ModelRegistry(root / "registry.json")
    client = TestClient(create_app(registry, FakeEngine()))

    registered = client.post(
        "/api/models/register", json={"name": "local", "path": "local.gguf"}
    )
    assert registered.status_code == 200
    assert registered.json()["model"]["format"] == "gguf"

    removed = client.delete("/api/models/local")
    assert removed.status_code == 200
    assert removed.json()["model_file_deleted"] is False
    assert (root / "local.gguf").is_file()


def test_register_rejects_path_traversal(tmp_path):
    root = tmp_path / "models"
    root.mkdir()
    outside = tmp_path / "outside.gguf"
    outside.write_bytes(b"fixture")
    registry = ModelRegistry(root / "registry.json")
    client = TestClient(create_app(registry, FakeEngine()))
    response = client.post(
        "/api/models/register", json={"name": "escape", "path": "../outside.gguf"}
    )
    assert response.status_code == 400
