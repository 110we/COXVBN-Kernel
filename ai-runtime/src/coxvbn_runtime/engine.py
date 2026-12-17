"""Inference backend contract and safe no-backend implementation."""
from dataclasses import dataclass
from typing import Iterator, Protocol


class EngineUnavailable(RuntimeError):
    """No usable inference backend is configured."""


@dataclass(frozen=True)
class GenerateRequest:
    model: str
    prompt: str
    system: str | None = None


@dataclass(frozen=True)
class GenerateResult:
    model: str
    response: str
    done: bool = True


class InferenceEngine(Protocol):
    def generate(self, request: GenerateRequest) -> GenerateResult: ...

    def generate_stream(self, request: GenerateRequest) -> Iterator[str]: ...


class UnavailableEngine:
    def generate(self, request: GenerateRequest) -> GenerateResult:
        raise EngineUnavailable(
            "No inference backend configured. Install and register a real engine adapter."
        )

    def generate_stream(self, request: GenerateRequest) -> Iterator[str]:
        raise EngineUnavailable(
            "No inference backend configured. Install and register a real engine adapter."
        )
