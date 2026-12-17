# COXVBN AI Runtime

An independent, lightweight Ollama-inspired AI model serving service with a local web dashboard. It is separate from the AArch64 kernel build.

## Runtime device modes

Select placement with `COXVBN_DEVICE_MODE`:

- `cpu`: force `n_gpu_layers=0`; all model layers execute on CPU.
- `gpu`: request `n_gpu_layers=-1`; llama.cpp offloads all supported layers to GPU. The installed llama-cpp-python build must support GPU offload.
- `hybrid`: offload `COXVBN_N_GPU_LAYERS` layers to GPU and the remaining layers to CPU. The value must be a positive integer.
- `auto`: inspect llama.cpp GPU-offload support and available accelerator memory, then choose GPU, hybrid, or CPU. NVIDIA is probed with `nvidia-smi`; AMD ROCm is probed with `rocm-smi` (total minus used VRAM where available). If GPU memory cannot be measured or GPU support is absent, it conservatively selects CPU. If an automatically selected GPU placement fails during model loading, it retries on CPU and reports the fallback.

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
- `COXVBN_AUTO_CONTEXT_RESERVE_BYTES` (default `1073741824`): additional VRAM reserve for KV cache and compute buffers.
- `COXVBN_AUTO_MIN_GPU_MEMORY_GB` (default `2`): minimum free VRAM required before requesting hybrid placement.
- `COXVBN_AUTO_HYBRID_GPU_LAYERS` (default `8`): GPU layer count requested in hybrid auto mode.

The automatic selector probes NVIDIA with `nvidia-smi` and AMD with `rocm-smi`. It also reports available host RAM when POSIX `sysconf` exposes it. Apple Metal is identified as an unverified unified-memory path; the current selector does not claim a free-VRAM figure for it and therefore falls back to CPU in auto mode. GGUF file size plus a configurable context reserve is only a heuristic, not a precise measurement of runtime memory: actual KV cache size depends on model architecture and context settings, while compute buffers, fragmentation, concurrent workloads, and uneven layer sizes also affect memory. The hybrid layer count is a configurable request, not a guarantee the model will fit. Automatic selection is best-effort and must be verified on target hardware. A concurrent multi-model memory scheduler is not implemented yet.

Inspect the configuration and selected placement with `GET /api/runtime`. Before the first model is loaded, automatic mode reports that placement is pending. After loading, the response includes the selected mode and reason. Explicit GPU/hybrid modes never silently fall back.

## Local control panel and telemetry\n\nOpen `http://127.0.0.1:11434/dashboard` for the built-in responsive dashboard. It is served by the same process and uses no external JavaScript or CSS dependencies. It shows service uptime, process RSS, registered/loaded models, active requests, failure counts, latency, available throughput data, device placement and hardware probe details. Select a loaded model to inspect runtime parameters and the GGUF metadata exposed by llama.cpp, plus load time and the latest inference performance. The JSON endpoints are `GET /api/dashboard/status` and `GET /api/dashboard/models/{name}`. The dashboard can explicitly load and unload registered GGUF models. Unloading releases the runtime's Python model reference and requests garbage collection; actual accelerator memory reclamation remains backend/driver dependent. Model registration and inference remain API operations.\n\nGGUF metadata and model parameters are exposed when the backend makes them available. Not every low-level internal value is observable through every llama.cpp build. Streaming throughput is not reported as tokens/second unless the backend supplies reliable token usage; streamed characters and elapsed time are shown instead.\n\n## API and model registry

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

## Headless background service (Linux / systemd)

The runtime is an API daemon, not a desktop application. It has **no web dashboard or control panel**. Install it as a per-user systemd service so it starts automatically with the user's systemd session and restarts after an unexpected process failure:

```bash
cd ai-runtime
chmod +x scripts/install-user-service.sh
./scripts/install-user-service.sh
```

The installer creates an isolated virtual environment, installs the base runtime, creates a user service, enables it, and starts it. It does not install model weights or the optional inference backend. By default, `~/.config/coxvbn/ai-runtime.env` sets `COXVBN_ENGINE=none`, so health/API endpoints come up but generation correctly returns 503 until a real backend is installed and configured. For GGUF inference, install a hardware-compatible `llama-cpp-python` build into the service virtual environment, then set `COXVBN_ENGINE=llama_cpp` in that environment file and restart the service.

Service management:
```bash
systemctl --user status coxvbn-ai-runtime
systemctl --user restart coxvbn-ai-runtime
journalctl --user -u coxvbn-ai-runtime -f
```

The service binds to `127.0.0.1:11434` by default. It does not expose a remote unauthenticated API. A user service starts with the user's systemd session; for startup before login, the machine administrator may enable systemd lingering for that user. Remove only the service unit with `scripts/uninstall-user-service.sh`; model files, configuration and the virtual environment are retained.

A GitHub Actions workflow now runs the runtime test suite on relevant pushes and pull requests. A workflow definition is not itself evidence of passing tests; use the actual run result for verification.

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
