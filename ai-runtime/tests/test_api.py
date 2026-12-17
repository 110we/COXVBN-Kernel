from coxvbn_runtime.app import create_app
from coxvbn_runtime.engine import GenerateResult
from coxvbn_runtime.registry import ModelRegistry
from fastapi.testclient import TestClient


class FakeEngine:
    def generate(self, request):
        return GenerateResult(request.model, "echo:" + request.prompt)

    def generate_stream(self, request):
        yield "part-1"
        yield "part-2"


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


def test_ollama_style_streaming(tmp_path):
    r = client(tmp_path, FakeEngine()).post(
        "/api/generate", json={"model": "test-model", "prompt": "hi", "stream": True}
    )
    assert r.status_code == 200
    rows = [__import__("json").loads(line) for line in r.text.splitlines()]
    assert [row["response"] for row in rows] == ["part-1", "part-2", ""]
    assert rows[-1]["done"] is True


def test_openai_style_streaming(tmp_path):
    r = client(tmp_path, FakeEngine()).post(
        "/v1/chat/completions",
        json={"model": "test-model", "messages": [{"role": "user", "content": "hi"}], "stream": True},
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    assert 'data: [DONE]' in r.text
    assert '"content": "part-1"' in r.text


def test_register_and_unregister_model_metadata_only(tmp_path):
    root = tmp_path / "models"
    root.mkdir()
    (root / "local.gguf").write_bytes(b"fixture")
    registry = ModelRegistry(root / "registry.json")
    c = TestClient(create_app(registry, FakeEngine()))
    registered = c.post("/api/models/register", json={"name": "local", "path": "local.gguf"})
    assert registered.status_code == 200
    assert registered.json()["model"]["format"] == "gguf"
    removed = c.delete("/api/models/local")
    assert removed.status_code == 200
    assert removed.json()["model_file_deleted"] is False
    assert (root / "local.gguf").is_file()


def test_register_rejects_path_traversal(tmp_path):
    root = tmp_path / "models"
    root.mkdir()
    outside = tmp_path / "outside.gguf"
    outside.write_bytes(b"fixture")
    registry = ModelRegistry(root / "registry.json")
    c = TestClient(create_app(registry, FakeEngine()))
    response = c.post("/api/models/register", json={"name": "escape", "path": "../outside.gguf"})
    assert response.status_code == 400

def test_dashboard_page_and_status(tmp_path):
    c = client(tmp_path, FakeEngine())
    page = c.get("/dashboard")
    assert page.status_code == 200
    assert "COXVBN / MODEL RUNTIME" in page.text
    status = c.get("/api/dashboard/status")
    assert status.status_code == 200
    data = status.json()
    assert data["process"]["pid"] > 0
    assert data["metrics"]["completed_requests"] == 0
    assert data["models"][0]["name"] == "test-model"


def test_dashboard_model_introspection_fallback(tmp_path):
    c = client(tmp_path, FakeEngine())
    response = c.get("/api/dashboard/models/test-model")
    assert response.status_code == 200
    assert response.json()["loaded"] is False


def test_dashboard_metrics_count_completed_inference(tmp_path):
    c = client(tmp_path, FakeEngine())
    response = c.post("/api/generate", json={"model": "test-model", "prompt": "hello"})
    assert response.status_code == 200
    metrics = c.get("/api/dashboard/status").json()["metrics"]
    assert metrics["completed_requests"] == 1
    assert metrics["active_requests"] == 0
    assert metrics["last_model"] == "test-model"


def test_dashboard_gguf_metadata_endpoint(tmp_path, monkeypatch):
    from coxvbn_runtime import metadata as metadata_module
    root = tmp_path / "models"
    root.mkdir()
    (root / "tiny.gguf").write_bytes(b"fixture")
    registry = ModelRegistry(root / "registry.json")
    registry.manifest.write_text(
        '{"models":[{"name":"tiny","format":"gguf","path":"tiny.gguf"}]}',
        encoding="utf-8",
    )
    monkeypatch.setattr(metadata_module, "inspect_gguf", lambda path, include_tensors=False: {
        "status": "inspected", "architecture": "llama", "parameter_count": 123,
        "tensor_inventory_included": include_tensors,
    })
    c = TestClient(create_app(registry, FakeEngine()))
    response = c.get("/api/dashboard/models/tiny/metadata?include_tensors=true")
    assert response.status_code == 200
    assert response.json()["architecture"] == "llama"
    assert response.json()["tensor_inventory_included"] is True
