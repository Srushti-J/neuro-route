"""Deterministic scripted provider for automated tests ONLY. Never used as evidence of live integration."""
from __future__ import annotations

import asyncio
from typing import Callable

from .base import GenResult, Provider, ProviderError, estimate_tokens


class MockProvider(Provider):
    """`script` maps model id -> callable(prompt) -> str, or a list of responses consumed in order."""

    def __init__(self, name: str = "mock", script: dict | None = None, delay: float = 0.0,
                 fail_models: set[str] | None = None):
        self.name = name
        self.script = script or {}
        self.delay = delay
        self.fail_models = fail_models or set()
        self.calls: list[tuple[str, str]] = []
        self.attachment_calls: list[tuple[str, list[str]]] = []

    async def generate(self, model, prompt, system="", max_tokens=512, timeout=90.0, attachments=None) -> GenResult:
        self.calls.append((model, prompt))
        self.attachment_calls.append((model, [a.kind for a in attachments or []]))
        if self.delay:
            await asyncio.sleep(self.delay)
        if model in self.fail_models:
            raise ProviderError(self.name, f"scripted failure for {model}")
        r = self.script.get(model, "Mock answer.")
        if callable(r):
            r = r(prompt)
        elif isinstance(r, list):
            r = r.pop(0) if len(r) > 1 else r[0]
        return GenResult(r, self.name, model, estimate_tokens(system + prompt), estimate_tokens(r),
                         self.delay * 1000 + 1.0, tokens_estimated=True)

    async def health(self) -> dict:
        return {"ok": True, "models": list(self.script), "error": None}
