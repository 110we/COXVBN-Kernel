# COXVBN AI Runtime

An independent, Ollama-inspired AI model serving service. This service is separate from the AArch64 kernel build.

## M0 foundation
- FastAPI HTTP service and health/version endpoints.
- Local JSON model registry (metadata only).
- Pluggable inference-engine contract.
- Ollama-shaped model listing/generation routes.
- OpenAI-compatible model listing/chat-completions route shape.
- Explicit 503 when no real inference backend is configured; no fabricated output.

Not yet implemented: model download/import, real llama.cpp/vLLM/SGLang adapters, streaming, multimodal inference, GPU scheduling, authentication, quotas, and production deployment.

## Run
Python 3.11+:
```bash
cd ai-runtime
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
COXVBN_MODEL_DIR=./models uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434
```

## Architecture
Client APIs -> HTTP layer -> runtime coordinator -> model registry + inference adapter -> llama.cpp / vLLM / SGLang / other backend.

The runtime owns metadata, lifecycle, API compatibility, policy and observability. Backends own tokenization and tensor inference. Bind to loopback by default; require authentication and quotas before remote exposure.
