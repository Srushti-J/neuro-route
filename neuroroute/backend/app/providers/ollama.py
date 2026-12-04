"""Ollama adapter (Gemma, Qwen). Requires `httpx` (in requirements.txt). NOT exercised in the build sandbox."""
from __future__ import annotations

import base64

from .base import GenResult, Provider, ProviderError, estimate_tokens


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    async def health(self) -> dict:
        import httpx
        try:
            async with httpx.AsyncClient(timeout=3.0) as c:
                r = await c.get(f"{self.base_url}/api/tags")
                r.raise_for_status()
                return {"ok": True, "models": [m["name"] for m in r.json().get("models", [])], "error": None}
        except Exception as e:  # connection refused, timeout, etc.
            return {"ok": False, "models": [], "error": f"Ollama unreachable at {self.base_url}: {e}"}

    async def generate(self, model, prompt, system="", max_tokens=512, timeout=90.0, attachments=None) -> GenResult:
        import httpx
        if any(a.kind == "audio" for a in attachments or []):
            raise ProviderError(self.name, "audio input is not supported by Ollama models", "unsupported")
        payload = {"model": model, "prompt": prompt, "system": system, "stream": False,
                   "options": {"num_predict": max_tokens, "temperature": 0.2}}
        imgs = [base64.b64encode(a.data).decode() for a in attachments or [] if a.kind == "image"]
        if imgs:
            payload["images"] = imgs   # multimodal Ollama models (e.g. gemma3) accept base64 images
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                r = await c.post(f"{self.base_url}/api/generate", json=payload)
            if r.status_code == 404:
                raise ProviderError(self.name, f"model '{model}' not installed (run: ollama pull {model})", "missing_model")
            r.raise_for_status()
            d = r.json()
        except ProviderError:
            raise
        except httpx.TimeoutException:
            raise ProviderError(self.name, f"timeout after {timeout}s", "timeout")
        except httpx.ConnectError as e:
            raise ProviderError(self.name, f"cannot connect to Ollama: {e}", "unavailable")
        except Exception as e:
            raise ProviderError(self.name, str(e))
        text = d.get("response", "")
        in_t, out_t = d.get("prompt_eval_count"), d.get("eval_count")
        est = in_t is None or out_t is None
        return GenResult(text, self.name, model, in_t if in_t is not None else estimate_tokens(prompt + system),
                         out_t if out_t is not None else estimate_tokens(text),
                         (d.get("total_duration") or 0) / 1e6, tokens_estimated=est, finish_reason=d.get("done_reason"))
