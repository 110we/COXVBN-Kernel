"""CPU/GPU placement policy for the local inference runtime."""
from dataclasses import dataclass
import os


@dataclass(frozen=True)
class DeviceConfig:
    mode: str
    n_gpu_layers: int

    @classmethod
    def from_env(cls) -> "DeviceConfig":
        mode = os.getenv("COXVBN_DEVICE_MODE", "cpu").strip().lower()
        if mode == "cpu":
            return cls(mode="cpu", n_gpu_layers=0)
        if mode == "gpu":
            # llama.cpp convention: -1 offloads all supported layers.
            return cls(mode="gpu", n_gpu_layers=-1)
        if mode == "hybrid":
            return cls(mode="hybrid", n_gpu_layers=_positive_env("COXVBN_N_GPU_LAYERS"))
        if mode == "auto":
            # -2 is an internal sentinel. LlamaCppEngine resolves it per model.
            return cls(mode="auto", n_gpu_layers=-2)
        raise ValueError("COXVBN_DEVICE_MODE must be cpu, gpu, hybrid, or auto.")


def _positive_env(name: str, default: int | None = None) -> int:
    raw = os.getenv(name, "").strip()
    if not raw and default is not None:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value
