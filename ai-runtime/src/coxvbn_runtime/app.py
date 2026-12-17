"""HTTP API for COXVBN AI Runtime."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from . import __version__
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


def create_app(registry: ModelRegistry | None = None, engine: InferenceEngine | None = None) -> FastAPI:
    app = FastAPI(title="COXVBN AI Runtime", version=__version__)
    models = registry or ModelRegistry()
    backend = engine if engine is not None else build_engine(models)

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "coxvbn-ai-runtime"}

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
        if body.stream:
            raise HTTPException(status_code=501, detail="Streaming is not implemented yet")
        if models.get(body.model) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {body.model}")
        try:
            result = backend.generate(GenerateRequest(body.model, body.prompt, body.system))
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"model": result.model, "response": result.response, "done": result.done}

    @app.post("/v1/chat/completions")
    def chat(body: ChatBody):
        if body.stream:
            raise HTTPException(status_code=501, detail="Streaming is not implemented yet")
        if models.get(body.model) is None:
            raise HTTPException(status_code=404, detail=f"Model not registered: {body.model}")
        system = "\n".join(m.content for m in body.messages if m.role == "system") or None
        prompt = "\n".join(f"{m.role}: {m.content}" for m in body.messages if m.role != "system")
        try:
            result = backend.generate(GenerateRequest(body.model, prompt, system))
        except EngineUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        return {"id": "coxvbn-local-completion", "object": "chat.completion", "model": result.model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": result.response},
                             "finish_reason": "stop"}]}

    return app


app = create_app()
