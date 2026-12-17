# COXVBN AI Runtime

An independent, Ollama-inspired AI model serving service. It is separate from the AArch64 kernel build.

## Runtime device modes

Select the execution placement with `COXVBN_DEVICE_MODE`:

- `cpu`: force `n_gpu_layers=0`; all model layers execute on CPU.
- `gpu`: request `n_gpu_layers=-1`; llama.cpp offloads all supported layers to GPU. Startup/inference is rejected if the installed llama-cpp-python build does not report GPU offload support.
- `hybrid`: offload exactly the configured number of layers using `COXVBN_N_GPU_LAYERS`; remaining layers execute on CPU. The layer count must be a positive integer and GPU offload support is required.

Examples:
```bash
# CPU
COXVBN_DEVICE_MODE=cpu COXVBN_ENGINE=llama_cpp uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434

# GPU: all supported layers
COXVBN_DEVICE_MODE=gpu COXVBN_ENGINE=llama_cpp uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434

# Hybrid: offload 18 layers to GPU, rest on CPU
COXVBN_DEVICE_MODE=hybrid COXVBN_N_GPU_LAYERS=18 COXVBN_ENGINE=llama_cpp uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434
```

Inspect selected runtime configuration with `GET /api/runtime`. GPU mode requires a GPU-enabled `llama-cpp-python` build and compatible drivers; it cannot create GPU capability on unsupported hardware. Hybrid layer count is a placement request, not a guarantee that the model fits in VRAM. Context size and model size also affect memory use.

## API and model registry

- FastAPI health/version and model-list endpoints.
- Ollama-shaped `/api/tags` and `/api/generate` routes.
- OpenAI-compatible `/v1/models` and `/v1/chat/completions` route shapes.
- Local JSON model registry.
- Local GGUF register/unregister endpoints; unregistering removes metadata only and never deletes model files.
- Explicit 503 when no real inference backend is configured.

## Inference backend

The optional `llama.cpp` adapter loads local GGUF files using `llama-cpp-python`, validates model paths, lazy-loads models and supports streaming.

Both generation routes support streaming:
- `POST /api/generate` with `stream: true` returns newline-delimited JSON.
- `POST /v1/chat/completions` with `stream: true` returns OpenAI-style server-sent events ending with `data: [DONE]`.

Install:
```bash
pip install -e ".[llama-cpp,dev]"
```

Create `models/registry.json` and place the GGUF file inside `models/`:
```json
{"models":[{"name":"your-model","format":"gguf","path":"your-model.gguf"}]}
```

Register it:
```bash
curl -X POST http://127.0.0.1:11434/api/models/register -H 'Content-Type: application/json' -d '{"name":"your-model","path":"your-model.gguf"}'
```

Other settings: `COXVBN_N_CTX` (default 4096), `COXVBN_TEMPERATURE` (default 0.7), and `COXVBN_MAX_TOKENS` (default 512). The registry API is local-file registration, not a downloader. Model downloads, multimodal inference, GPU auto-detection, multi-model resource scheduling, authentication and quotas are not implemented yet.

## Development

Python 3.11+:
```bash
cd ai-runtime
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
pytest -q
```

Bind to loopback by default; require authentication, quotas and transport security before remote exposure.
