"""Gemini adapter checked against a FAKE httpx (no network). Verifies request shaping and usage parsing only."""
import asyncio, sys, types

from app.providers.base import Attachment


def _install_fake_httpx(payload, captured):
    m = types.ModuleType("httpx")
    class TimeoutException(Exception): ...
    class Resp:
        status_code = 200
        def raise_for_status(self): ...
        def json(self): return payload
    class Client:
        def __init__(self, **kw): ...
        async def __aenter__(self): return self
        async def __aexit__(self, *a): ...
        async def post(self, url, json=None, headers=None):
            captured["url"], captured["body"] = url, json
            return Resp()
    m.AsyncClient, m.TimeoutException = Client, TimeoutException
    sys.modules["httpx"] = m


def test_headroom_thinking_tokens_finish_reason_and_attachments(monkeypatch):
    payload = {"candidates": [{"content": {"parts": [{"text": "hi"}]}, "finishReason": "MAX_TOKENS"}],
               "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 20, "thoughtsTokenCount": 300}}
    cap = {}
    _install_fake_httpx(payload, cap)
    try:
        from app.providers.gemini import GeminiProvider
        r = asyncio.run(GeminiProvider("k", thinking_headroom=1000).generate(
            "gemini-3-flash-preview", "q", max_tokens=400, attachments=[Attachment("audio/wav", b"abc")]))
    finally:
        sys.modules.pop("httpx", None)
    assert cap["body"]["generationConfig"]["maxOutputTokens"] == 1400
    assert cap["body"]["contents"][0]["parts"][1]["inlineData"]["mimeType"] == "audio/wav"
    assert r.output_tokens == 320 and r.finish_reason == "MAX_TOKENS" and not r.tokens_estimated
    assert "gemini-3-flash-preview:generateContent" in cap["url"]
