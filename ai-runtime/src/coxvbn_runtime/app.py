"""HTTP API for COXVBN AI Runtime."""
import json
import time
from collections.abc import Iterator
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from . import __version__
from .device import DeviceConfig
from .engine import EngineUnavailable, GenerateRequest, InferenceEngine
from .engine_factory import build_engine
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
    models = registry or ModelRegistry()
    backend = engine if engine is not None else build_engine(models)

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

            def ollama_events():
                for chunk in chunks:
                    yield json.dumps(
                        {"model": body.model, "response": chunk, "done": False},
                        ensure_ascii=False,
                    ) + "\n"
                yield json.dumps(
                    {"model": body.model, "response": "", "done": True},
                    ensure_ascii=False,
                ) + "\n"

            return StreamingResponse(ollama_events(), media_type="application/x-ndjson")
        try:
            result = backend.generate(request)
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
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
            completion_id = "coxvbn-" + str(int(time.time() * 1000))

            def openai_events():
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

            return StreamingResponse(openai_events(), media_type="text/event-stream")
        try:
            result = backend.generate(request)
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"id": "coxvbn-local-completion", "object": "chat.completion", "model": result.model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": result.response},
                             "finish_reason": "stop"}]}

    return app


app = create_app()
