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
