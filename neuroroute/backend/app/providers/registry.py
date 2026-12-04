"""Model registry: capabilities, pricing, availability, observed latency."""
from __future__ import annotations

from dataclasses import dataclass, field

from ..config import Settings


@dataclass
class ModelSpec:
    key: str
    model_id: str
    provider: str                       # ollama | gemini | mock
    capabilities: set[str]
    quality: dict[str, float]           # per task kind: general | code | reasoning
    context_window: int
    price_in: float | None              # USD / 1M tokens; None => local compute, no API spend
    price_out: float | None
    avg_latency_ms: float               # prior; replaced by EMA of observed latency
    available: bool = True
    unavailable_reason: str = ""
    reliability: float = 1.0
    calls: int = 0
    failures: int = 0
    preferred: bool = True              # user preference toggle

    def est_cost(self, in_tok: int, out_tok: int) -> float | None:
        if self.price_in is None or self.price_out is None:
            return None
        return (in_tok * self.price_in + out_tok * self.price_out) / 1e6

    def to_dict(self) -> dict:
        return {
            "key": self.key, "model_id": self.model_id, "provider": self.provider,
            "capabilities": sorted(self.capabilities), "quality_prior": self.quality,
            "context_window": self.context_window, "price_in_per_m": self.price_in,
            "price_out_per_m": self.price_out, "pricing_note": "local compute (no API spend)" if self.price_in is None else "configured estimate",
            "avg_latency_ms": round(self.avg_latency_ms, 1), "available": self.available,
            "unavailable_reason": self.unavailable_reason, "reliability": round(self.reliability, 3),
            "calls": self.calls, "failures": self.failures, "preferred": self.preferred,
        }


class ModelRegistry:
    def __init__(self) -> None:
        self.models: dict[str, ModelSpec] = {}

    def register(self, spec: ModelSpec) -> None:
        self.models[spec.key] = spec

    def get(self, key: str) -> ModelSpec:
        return self.models[key]

    def available(self) -> list[ModelSpec]:
        return [m for m in self.models.values() if m.available and m.preferred]

    def mark_unavailable(self, key: str, reason: str) -> None:
        m = self.models[key]
        m.available, m.unavailable_reason = False, reason

    def mark_available(self, key: str) -> None:
        m = self.models[key]
        m.available, m.unavailable_reason = True, ""

    def record_call(self, key: str, latency_ms: float, ok: bool) -> None:
        m = self.models[key]
        m.calls += 1
        if ok:
            m.avg_latency_ms = latency_ms if m.calls == 1 else 0.7 * m.avg_latency_ms + 0.3 * latency_ms
        else:
            m.failures += 1
        m.reliability = 1.0 - m.failures / max(1, m.calls)


def default_registry(s: Settings) -> ModelRegistry:
    r = ModelRegistry()
    r.register(ModelSpec("gemma", s.gemma_model, "ollama", {"general", "summarize", "vision"},
                         {"general": 0.60, "code": 0.40, "reasoning": 0.45}, 8192, None, None, 2500))
    r.register(ModelSpec("qwen", s.qwen_model, "ollama", {"general", "code", "summarize"},
                         {"general": 0.62, "code": 0.85, "reasoning": 0.60}, 32768, None, None, 4000))
    r.register(ModelSpec("gemini", s.gemini_model, "gemini", {"general", "code", "reasoning", "summarize", "verify", "vision", "audio"},
                         {"general": 0.90, "code": 0.88, "reasoning": 0.95}, 1_000_000,
                         s.gemini_price_in, s.gemini_price_out, 1800))
    return r
