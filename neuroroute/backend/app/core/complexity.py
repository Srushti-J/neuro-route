"""Module 2: hybrid complexity estimator (deterministic heuristics; optional model hint)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .analyzer import Analysis, VAGUE_RE

REASONING_RE = re.compile(r"\b(why|compare|contradict\w*|trade-?offs?|evaluate|design|optimi[sz]e|prove|derive|"
                          r"implications?|critique|limitations?|synthesi[sz]e|justify|recommend)\b", re.I)
TECH_RE = re.compile(r"\b(methodolog\w*|architecture|distributed|algorithm\w*|neural|transformer|"
                     r"statistic\w*|protocol|concurrency|complexity|database|cryptograph\w*)\b", re.I)
LONG_RE = re.compile(r"\b(detailed|comprehensive|in[- ]depth|essay|report|thorough|step[- ]by[- ]step)\b", re.I)


@dataclass
class ComplexityResult:
    score: int
    category: str            # LOW | MEDIUM | HIGH
    explanation: str
    estimated_tokens: int
    strategy: str
    factors: dict[str, float] = field(default_factory=dict)


def categorize(score: float, low_max: int = 30, medium_max: int = 65) -> str:
    return "LOW" if score <= low_max else "MEDIUM" if score <= medium_max else "HIGH"


def estimate_complexity(a: Analysis, low_max: int = 30, medium_max: int = 65,
                        model_hint: float | None = None) -> ComplexityResult:
    t = a.text
    f: dict[str, float] = {"base": 5.0}
    f["length"] = min(15.0, a.word_count / 6)
    f["subtasks"] = min(30.0, (a.subtasks - 1) * 10.0)
    f["reasoning"] = min(21.0, 7.0 * len(REASONING_RE.findall(t)))
    f["technical"] = 12.0 if (a.expects_code or TECH_RE.search(t)) else 0.0
    f["math"] = 10.0 if a.needs_math else 0.0
    f["multimodal"] = 10.0 if (a.has_image or a.has_audio) else 0.0
    f["document"] = 15.0 if a.has_document else 0.0
    f["external_info"] = 8.0 if a.needs_freshness else 0.0
    ambiguous = a.word_count < 8 and len(VAGUE_RE.findall(t)) >= 2
    f["ambiguity"] = 12.0 if ambiguous else 0.0
    f["expected_length"] = 8.0 if LONG_RE.search(t) else 0.0

    raw = sum(f.values())
    if model_hint is not None:  # optional lightweight-LLM classifier, blended 30%
        raw = 0.7 * raw + 0.3 * max(0.0, min(100.0, model_hint))
    score = int(round(max(0.0, min(100.0, raw))))
    cat = categorize(score, low_max, medium_max)

    top = sorted(((k, v) for k, v in f.items() if v > 0 and k != "base"), key=lambda kv: -kv[1])[:3]
    why = ", ".join(f"{k.replace('_', ' ')} (+{v:.0f})" for k, v in top) or "no significant complexity signals"
    est = int({"LOW": 250, "MEDIUM": 700, "HIGH": 1500}[cat] * (1.3 if a.output_format == "code" else 1.0))
    strategy = {"LOW": "single lightweight model, no extras",
                "MEDIUM": "capable model, add retrieval/tools only if required",
                "HIGH": "strong model with independent verification"}[cat]
    return ComplexityResult(score, cat, f"Score {score}/100 → {cat}. Main drivers: {why}.", est, strategy, f)
