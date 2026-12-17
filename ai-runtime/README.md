# COXVBN AI Runtime

An independent, Ollama-inspired AI model serving service. It is separate from the AArch64 kernel build.

## Runtime device modes

Select placement with `COXVBN_DEVICE_MODE`:

- `cpu`: force `n_gpu_layers=0`; all model layers execute on CPU.
- `gpu`: request `n_gpu_layers=-1`; llama.cpp offloads all supported layers to GPU. The installed llama-cpp-python build must support GPU offload.
- `hybrid`: offload `COXVBN_N_GPU_LAYERS` layers to GPU and the remaining layers to CPU. The value must be a positive integer.
- `auto`: inspect llama.cpp GPU-offload support and available NVIDIA VRAM, then choose GPU, hybrid, or CPU. If GPU memory cannot be measured or GPU support is absent, it conservatively selects CPU. If an automatically selected GPU placement fails during model loading, it retries on CPU and reports the fallback.

Examples:
```bash
# CPU
COXVBN_DEVICE_MODE=cpu COXVBN_ENGINE=llama_cpp uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434

# GPU: request all supported layers
COXVBN_DEVICE_MODE=gpu COXVBN_ENGINE=llama_cpp uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434

# Hybrid: request 18 layers on GPU
COXVBN_DEVICE_MODE=hybrid COXVBN_N_GPU_LAYERS=18 COXVBN_ENGINE=llama_cpp uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434

# Automatic placement
COXVBN_DEVICE_MODE=auto COXVBN_ENGINE=llama_cpp uvicorn coxvbn_runtime.app:app --host 127.0.0.1 --port 11434
```

Automatic mode settings:
- `COXVBN_AUTO_GPU_MEMORY_FRACTION` (default `0.80`): conservative fraction of free VRAM required for the GGUF file-size estimate to choose full GPU offload; accepted range is 0.10–0.95.
- `COXVBN_AUTO_MIN_GPU_MEMORY_GB` (default `2`): minimum free VRAM required before requesting hybrid placement.
- `COXVBN_AUTO_HYBRID_GPU_LAYERS` (default `8`): GPU layer count requested in hybrid auto mode.

The automatic selector currently reads free NVIDIA VRAM via `nvidia-smi`. It uses GGUF file size as a rough estimate, not a precise measurement of runtime memory: context/KV cache, compute buffers, fragmentation, concurrent workloads, and uneven layer sizes can change actual needs. The hybrid layer count is a conservative configurable request, not a guarantee the model will fit. Automatic selection is best-effort and must be verified on the target hardware. It does not yet probe AMD/ROCm or Apple Metal memory.

Inspect the configuration and selected placement with `GET /api/runtime`. Before the first model is loaded, automatic mode reports that placement is pending. After loading, the response includes the selected mode and reason. Explicit GPU/hybrid modes never silently fall back.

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

Other settings: `COXVBN_N_CTX` (default 4096), `COXVBN_TEMPERATURE` (default 0.7), and `COXVBN_MAX_TOKENS` (default 512). The registry API is local-file registration, not a downloader. Model downloads, multimodal inference, multi-model resource scheduling, authentication and quotas are not implemented yet.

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
