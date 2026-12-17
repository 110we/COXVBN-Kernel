"""Select an explicitly configured inference backend."""
import os

from .engine import EngineUnavailable, UnavailableEngine
from .registry import ModelRegistry


def build_engine(registry: ModelRegistry):
    name = os.getenv("COXVBN_ENGINE", "none").strip().lower()
    if name in ("", "none", "disabled"):
        return UnavailableEngine()
    if name == "llama_cpp":
        from .llama_cpp import LlamaCppEngine
        return LlamaCppEngine(registry)
    raise EngineUnavailable(f"Unknown COXVBN_ENGINE backend: {name}")
