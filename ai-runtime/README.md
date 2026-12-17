# COXVBN AI Runtime

An independent, Ollama-inspired AI model serving service. It is separate from the AArch64 kernel build.

## M0: API and runtime foundation

- FastAPI service, health/version and model-list endpoints.
- Local JSON model registry (metadata only).
- Pluggable inference-engine contract.
- Ollama-shaped `/api/tags` and `/api/generate` routes.
- OpenAI-compatible `/v1/models` and `/v1/chat/completions` route shape.
- Explicit 503 when no real inference backend is configured.
- Local GGUF register/unregister endpoints; unregistering removes registry metadata only and never deletes model files.

## M1: first real inference backend

The optional `llama.cpp` adapter loads local GGUF files using `llama-cpp-python`. It validates that model paths remain inside the configured model directory, lazy-loads each registered model once, and exposes configurable context/GPU-layer/token settings.

Both generation routes support streaming:
- `POST /api/generate` with `stream: true` returns newline-delimited JSON events in an Ollama-shaped format.
- `POST /v1/chat/completions` with `stream: true` returns OpenAI-style server-sent events, ending with `data: [DONE]`.

Install:
```bash
pip install -e ".[llama-cpp,dev]"
```

Create `models/registry.json`:
```json
{
  "models": [
    {
      "name": "your-model",
      "format": "gguf",
      "path": "your-model.gguf"
    }
  ]
}
```
Place the GGUF file inside `models/`, register it, then start:
```bash
curl -X POST http://127.0.0.1:11434/api/models/register \
  -H 'Content-Type: application/json' \
  -d '{"name":"your-model","path":"your-model.gguf"}'
```

Then start:
```bash
COXVBN_MODEL_DIR=./models \
COXVBN_ENGINE=llama_cpp \
COXVBN_N_CTX=4096 \
COXVBN_N_GPU_LAYERS=0 \
uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434
```

For CPU-only use, keep `COXVBN_N_GPU_LAYERS=0`. GPU offload depends on how llama-cpp-python was built and on the host's hardware/drivers. The registry management API is local-file registration, not a downloader. Model downloads, multimodal inputs, GPU auto-detection and multi-model resource scheduling are not implemented yet.

## Development

Python 3.11+:
```bash
cd ai-runtime
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

## Architecture

Client APIs -> HTTP layer -> runtime coordinator -> model registry + inference adapter -> llama.cpp / future vLLM, SGLang or other backends.

The runtime owns model metadata, lifecycle, API compatibility, policy and observability. Backends own tokenization and tensor inference. Bind to loopback by default; require authentication, quotas and transport security before remote exposure.
