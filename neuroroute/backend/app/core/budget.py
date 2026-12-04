"""Module 10: computational budget manager. Limits are enforced during execution."""
from __future__ import annotations

import time
from dataclasses import dataclass, field


def compute_cost(price_in: float | None, price_out: float | None, in_tok: int, out_tok: int) -> float | None:
    """USD cost from configurable per-1M pricing. Local models (price None) have NO monetary cost."""
    if price_in is None or price_out is None:
        return None
    return (in_tok * price_in + out_tok * price_out) / 1_000_000


@dataclass
class Budget:
    max_tokens: int = 6000
    max_calls: int = 6
    max_seconds: float = 180.0
    max_cost_usd: float = 0.05
    max_retries: int = 2

    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    retries: int = 0
    cost_usd: float = 0.0
    tokens_estimated: bool = False   # True if any usage figure was estimated, not provider-reported
    model_ms: float = 0.0
    retrieval_ms: float = 0.0
    tool_ms: float = 0.0
    started: float = field(default_factory=time.monotonic)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def elapsed_s(self) -> float:
        return time.monotonic() - self.started

    def charge_model(self, in_tok: int, out_tok: int, ms: float, cost: float | None, estimated: bool) -> None:
        self.input_tokens += in_tok
        self.output_tokens += out_tok
        self.calls += 1
        self.model_ms += ms
        self.cost_usd += cost or 0.0
        self.tokens_estimated = self.tokens_estimated or estimated

    def exhausted(self) -> str | None:
        """Returns a human-readable reason if any hard limit is hit, else None."""
        if self.calls >= self.max_calls:
            return f"model-call limit reached ({self.calls}/{self.max_calls})"
        if self.total_tokens >= self.max_tokens:
            return f"token budget exhausted ({self.total_tokens}/{self.max_tokens})"
        if self.elapsed_s >= self.max_seconds:
            return f"time limit reached ({self.elapsed_s:.1f}s/{self.max_seconds:.0f}s)"
        if self.cost_usd >= self.max_cost_usd:
            return f"cost limit reached (${self.cost_usd:.4f}/${self.max_cost_usd:.4f})"
        return None

    def can_afford(self, est_tokens: int, est_cost: float | None) -> tuple[bool, str]:
        if self.calls + 1 > self.max_calls:
            return False, "no model calls remaining"
        if self.total_tokens + est_tokens > self.max_tokens:
            return False, f"needs ~{est_tokens} tokens, only {self.remaining_tokens} remain"
        if est_cost is not None and self.cost_usd + est_cost > self.max_cost_usd:
            return False, f"estimated cost ${est_cost:.4f} exceeds remaining ${self.max_cost_usd - self.cost_usd:.4f}"
        return True, "ok"

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.total_tokens)

    @property
    def consumed_fraction(self) -> float:
        return max(self.total_tokens / max(1, self.max_tokens), self.calls / max(1, self.max_calls),
                   self.cost_usd / max(1e-9, self.max_cost_usd))

    def snapshot(self) -> dict:
        return {
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens, "tokens_estimated": self.tokens_estimated,
            "model_calls": self.calls, "model_ms": round(self.model_ms, 1),
            "retrieval_ms": round(self.retrieval_ms, 1), "tool_ms": round(self.tool_ms, 1),
            "total_latency_s": round(self.elapsed_s, 3), "api_cost_usd": round(self.cost_usd, 6),
            "limits": {"tokens": self.max_tokens, "calls": self.max_calls, "seconds": self.max_seconds,
                       "cost_usd": self.max_cost_usd},
            "remaining_tokens": self.remaining_tokens,
            "budget_consumed": round(min(1.0, self.consumed_fraction), 3),
        }
