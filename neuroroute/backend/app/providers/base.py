"""Provider-independent model interface (Module 5)."""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass


class ProviderError(Exception):
    def __init__(self, provider: str, message: str, kind: str = "error"):
        super().__init__(f"[{provider}] {message}")
        self.provider, self.kind, self.message = provider, kind, message


@dataclass
class Attachment:
    mime: str
    data: bytes
    name: str = ""

    @property
    def kind(self) -> str:
        return "image" if self.mime.startswith("image/") else "audio" if self.mime.startswith("audio/") else "other"


@dataclass
class GenResult:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    tokens_estimated: bool = False     # True when the provider did not report usage
    finish_reason: str | None = None   # provider-reported stop reason (e.g. STOP, MAX_TOKENS, length)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class Provider(ABC):
    name: str

    @abstractmethod
    async def generate(self, model: str, prompt: str, system: str = "", max_tokens: int = 512,
                       timeout: float = 90.0, attachments: list[Attachment] | None = None) -> GenResult: ...

    @abstractmethod
    async def health(self) -> dict:
        """Returns {'ok': bool, 'models': [...], 'error': str|None}."""

    @staticmethod
    def now() -> float:
        return time.perf_counter()
