"""Gemini adapter over the REST API (httpx). NOT exercised in the build sandbox (no network/credentials)."""
from __future__ import annotations

import base64
import time

from .base import GenResult, Provider, ProviderError, estimate_tokens

BASE = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, api_key: str | None, thinking_headroom: int = 2048):
        self.api_key = api_key
        # Gemini 3 "thinking" tokens count against maxOutputTokens; leave room so visible answers are not cut off.
        self.thinking_headroom = thinking_headroom

    async def health(self) -> dict:
        if not self.api_key:
            return {"ok": False, "models": [], "error": "GEMINI_API_KEY not set"}
        import httpx
        try:
            async with httpx.AsyncClient(timeout=5.0) as c:
                r = await c.get(f"{BASE}/models", headers={"x-goog-api-key": self.api_key})
            if r.status_code in (400, 401, 403):
                return {"ok": False, "models": [], "error": f"credentials rejected (HTTP {r.status_code})"}
            r.raise_for_status()
            return {"ok": True, "models": [m["name"] for m in r.json().get("models", [])][:20], "error": None}
        except Exception as e:
            return {"ok": False, "models": [], "error": f"Gemini unreachable: {e}"}

    async def generate(self, model, prompt, system="", max_tokens=512, timeout=90.0, attachments=None) -> GenResult:
        if not self.api_key:
            raise ProviderError(self.name, "GEMINI_API_KEY not configured", "unavailable")
        import httpx
        parts = [{"text": prompt}] + [{"inlineData": {"mimeType": a.mime, "data": base64.b64encode(a.data).decode()}}
                                      for a in attachments or [] if a.kind in ("image", "audio")]
        body = {"contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"maxOutputTokens": max_tokens + self.thinking_headroom, "temperature": 0.2}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                r = await c.post(f"{BASE}/models/{model}:generateContent", json=body,
                                 headers={"x-goog-api-key": self.api_key})
            if r.status_code in (401, 403):
                raise ProviderError(self.name, "API key rejected", "auth")
            if r.status_code == 429:
                raise ProviderError(self.name, "rate limited / quota exceeded", "rate_limit")
            r.raise_for_status()
            d = r.json()
        except ProviderError:
            raise
        except httpx.TimeoutException:
            raise ProviderError(self.name, f"timeout after {timeout}s", "timeout")
        except Exception as e:
            raise ProviderError(self.name, str(e))
        try:
            text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"])
        except (KeyError, IndexError):
            raise ProviderError(self.name, f"empty/blocked response: {str(d)[:200]}", "empty")
        u = d.get("usageMetadata", {})
        in_t, out_t = u.get("promptTokenCount"), u.get("candidatesTokenCount")
        if out_t is not None:
            out_t += u.get("thoughtsTokenCount") or 0   # thinking tokens are billed as output
        est = in_t is None or out_t is None
        finish = d["candidates"][0].get("finishReason")
        return GenResult(text, self.name, model, in_t if in_t is not None else estimate_tokens(prompt + system),
                         out_t if out_t is not None else estimate_tokens(text),
                         (time.perf_counter() - t0) * 1000, tokens_estimated=est, finish_reason=finish)
