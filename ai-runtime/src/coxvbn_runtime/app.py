"""HTTP API and local dashboard for COXVBN AI Runtime."""
import json
import time
from collections.abc import Iterator
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from . import __version__
from .dashboard import dashboard_response
from .device import DeviceConfig
from .engine import EngineUnavailable, GenerateRequest, InferenceEngine
from .engine_factory import build_engine
from .metrics import RuntimeMetrics
from .registry import ModelRegistry


class GenerateBody(BaseModel):
    model: str
    prompt: str
    system: str | None = None
    stream: bool = False


class Message(BaseModel):
    role: str
    content: str


class ChatBody(BaseModel):
    model: str
    messages: list[Message] = Field(min_length=1)
    stream: bool = False


class RegisterModelBody(BaseModel):
    name: str
    path: str


def _stream_engine(backend, request: GenerateRequest) -> Iterator[str]:
    method = getattr(backend, "generate_stream", None)
    if not callable(method):
        raise HTTPException(status_code=501, detail="The configured inference engine does not support streaming")
    try:
        return iter(method(request))
    except EngineUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def create_app(registry: ModelRegistry | None = None, engine: InferenceEngine | None = None) -> FastAPI:
    app = FastAPI(title="COXVBN AI Runtime", version=__version__)
    app.state.metrics = RuntimeMetrics()
    models = registry or ModelRegistry()
    backend = engine if engine is not None else build_engine(models)

    @app.get("/dashboard", include_in_schema=False)
    def dashboard():
        return dashboard_response()

    @app.get("/api/dashboard/status")
    def dashboard_status():
        snapshot = app.state.metrics.snapshot()
        runtime_info = getattr(backend, "runtime_info", {})
        model_rows = []
        loaded_count = 0
        for item in models.list_models():
            name = item.get("name")
            if not isinstance(name, str):
                continue
            info_method = getattr(backend, "model_info", None)
            try:
                info = info_method(name) if callable(info_method) else {}
            except EngineUnavailable:
                info = {}
            path = (models.root / str(item.get("path", ""))).resolve()
            try:
                path.relative_to(models.root)
                size = path.stat().st_size if path.is_file() else None
            except (ValueError, OSError):
                size = None
            loaded = bool(info.get("loaded"))
            loaded_count += int(loaded)
            model_rows.append({
                "name": name, "format": item.get("format", "gguf"),
                "file_size_bytes": size,
                "file_size_human": f"{size / (1024**3):.2f} GB" if size is not None else None,
                "loaded": loaded,
                "device_mode": (info.get("placement") or {}).get("selected_mode"),
            })
        return {
            **snapshot, "runtime": runtime_info if isinstance(runtime_info, dict) else {},
            "models": model_rows, "loaded_model_count": loaded_count,
        }

    @app.get("/api/dashboard/models/{name}")
    def dashboard_model_info(name: str):
        if models.get(name) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {name}")
        info_method = getattr(backend, "model_info", None)
        if not callable(info_method):
            return {"name": name, "loaded": False, "detail": "Backend does not expose model introspection."}
        try:
            return info_method(name)
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/dashboard/models/{name}/metadata")
    def dashboard_model_metadata(name: str, include_tensors: bool = False):
        item = models.get(name)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {name}")
        from .metadata import inspect_gguf
        try:
            path = (models.root / str(item.get("path", ""))).resolve()
            path.relative_to(models.root)
            if not path.is_file() or path.suffix.lower() != ".gguf":
                raise ValueError("Registered model path is not a valid GGUF file.")
            return inspect_gguf(path, include_tensors=include_tensors)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/dashboard/models/{name}/warmup")
    def dashboard_warmup_model(name: str):
        if models.get(name) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {name}")
        method = getattr(backend, "warmup_model", None)
        if not callable(method):
            raise HTTPException(status_code=501, detail="The configured backend does not support model warmup")
        try:
            return method(name)
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/dashboard/models/{name}/load")
    def dashboard_load_model(name: str):
        if models.get(name) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {name}")
        method = getattr(backend, "load_model", None)
        if not callable(method):
            raise HTTPException(status_code=501, detail="The configured backend does not support explicit model loading")
        try:
            return {"status": "loaded", "model": method(name)}
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.post("/api/dashboard/models/{name}/unload")
    def dashboard_unload_model(name: str):
        if models.get(name) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {name}")
        method = getattr(backend, "unload_model", None)
        if not callable(method):
            raise HTTPException(status_code=501, detail="The configured backend does not support explicit model unloading")
        try:
            unloaded = method(name)
        except EngineUnavailable as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"status": "unloaded" if unloaded else "already_unloaded", "name": name}

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "coxvbn-ai-runtime"}

    @app.get("/api/runtime")
    def runtime_info():
        try:
            device = DeviceConfig.from_env()
            device_data = {"mode": device.mode, "n_gpu_layers": device.n_gpu_layers}
        except ValueError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        backend_info = getattr(backend, "runtime_info", None)
        return {
            "service": "coxvbn-ai-runtime",
            "backend": backend_info.get("backend") if isinstance(backend_info, dict) else type(backend).__name__,
            "device": backend_info if isinstance(backend_info, dict) else device_data,
        }

    @app.get("/api/version")
    def version():
        return {"version": __version__}

    @app.get("/api/tags")
    def tags():
        return {"models": models.list_models()}

    @app.post("/api/models/register")
    def register_model(body: RegisterModelBody):
        try:
            item = models.register_local_gguf(body.name, body.path)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"status": "registered", "model": item}

    @app.delete("/api/models/{name}")
    def unregister_model(name: str):
        if not models.unregister(name):
            raise HTTPException(status_code=404, detail=f"Model not registered: {name}")
        return {"status": "unregistered", "name": name, "model_file_deleted": False}

    @app.get("/v1/models")
    def openai_models():
        rows = [{"id": m["name"], "object": "model", "owned_by": "local"}
                for m in models.list_models() if isinstance(m, dict) and isinstance(m.get("name"), str)]
        return {"object": "list", "data": rows}

    @app.post("/api/generate")
    def generate(body: GenerateBody):
        if models.get(body.model) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {body.model}")
        request = GenerateRequest(body.model, body.prompt, body.system)
        if body.stream:
            chunks = _stream_engine(backend, request)
            started = app.state.metrics.begin()

            def ollama_events():
                failed = True
                try:
                    for chunk in chunks:
                        yield json.dumps(
                            {"model": body.model, "response": chunk, "done": False},
                            ensure_ascii=False,
                        ) + "\n"
                    yield json.dumps(
                        {"model": body.model, "response": "", "done": True},
                        ensure_ascii=False,
                    ) + "\n"
                    failed = False
                finally:
                    app.state.metrics.finish(started, body.model, failed=failed)

            return StreamingResponse(ollama_events(), media_type="application/x-ndjson")
        started = app.state.metrics.begin()
        try:
            result = backend.generate(request)
        except EngineUnavailable as exc:
            app.state.metrics.finish(started, body.model, failed=True)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        performance = getattr(backend, "_performance", {}).get(body.model, {})
        app.state.metrics.finish(
            started, body.model,
            tokens_per_second=performance.get("tokens_per_second"),
        )
        return {"model": result.model, "response": result.response, "done": result.done}

    @app.post("/v1/chat/completions")
    def chat(body: ChatBody):
        if models.get(body.model) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {body.model}")
        system = "\n".join(m.content for m in body.messages if m.role == "system") or None
        prompt = "\n".join(f"{m.role}: {m.content}" for m in body.messages if m.role != "system")
        request = GenerateRequest(body.model, prompt, system)
        if body.stream:
            chunks = _stream_engine(backend, request)
            started = app.state.metrics.begin()
            completion_id = "coxvbn-" + str(int(time.time() * 1000))

            def openai_events():
                failed = True
                try:
                    for chunk in chunks:
                        payload = {
                            "id": completion_id,
                            "object": "chat.completion.chunk",
                            "model": body.model,
                            "choices": [{"index": 0, "delta": {"content": chunk}, "finish_reason": None}],
                        }
                        yield "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
                    final_payload = {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "model": body.model,
                        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                    }
                    yield "data: " + json.dumps(final_payload, ensure_ascii=False) + "\n\n"
                    yield "data: [DONE]\n\n"
                    failed = False
                finally:
                    app.state.metrics.finish(started, body.model, failed=failed)

            return StreamingResponse(openai_events(), media_type="text/event-stream")
        started = app.state.metrics.begin()
        try:
            result = backend.generate(request)
        except EngineUnavailable as exc:
            app.state.metrics.finish(started, body.model, failed=True)
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        performance = getattr(backend, "_performance", {}).get(body.model, {})
        app.state.metrics.finish(
            started, body.model,
            tokens_per_second=performance.get("tokens_per_second"),
        )
        return {"id": "coxvbn-local-completion", "object": "chat.completion", "model": result.model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": result.response},
                             "finish_reason": "stop"}]}

    return app


app = create_app()
