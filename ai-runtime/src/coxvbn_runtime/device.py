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
            raw = os.getenv("COXVBN_N_GPU_LAYERS", "").strip()
            if not raw:
                raise ValueError(
                    "Hybrid mode requires COXVBN_N_GPU_LAYERS to be a positive integer."
                )
            try:
                layers = int(raw)
            except ValueError as exc:
                raise ValueError("COXVBN_N_GPU_LAYERS must be a positive integer.") from exc
            if layers <= 0:
                raise ValueError("Hybrid mode requires COXVBN_N_GPU_LAYERS > 0.")
            return cls(mode="hybrid", n_gpu_layers=layers)
        raise ValueError("COXVBN_DEVICE_MODE must be cpu, gpu, or hybrid.")
