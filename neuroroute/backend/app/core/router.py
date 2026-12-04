"""Module 3: dynamic routing engine. Explains every decision, including rejections."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..providers.registry import ModelRegistry, ModelSpec
from .analyzer import Analysis
from .budget import Budget
from .complexity import ComplexityResult
from .risk import RiskResult

MODES = ("ECONOMY", "BALANCED", "QUALITY", "LOW_LATENCY")
WEIGHTS = {  # (quality, latency, cost)
    "ECONOMY": (0.20, 0.20, 0.60),
    "BALANCED": (0.40, 0.30, 0.30),
    "QUALITY": (0.80, 0.10, 0.10),
    "LOW_LATENCY": (0.20, 0.60, 0.20),
}
MAX_TOKENS_BY_COMPLEXITY = {"LOW": 400, "MEDIUM": 900, "HIGH": 1800}


class Advisor(Protocol):
    def advise(self, ctx: dict, candidates: list[str]) -> tuple[str | None, str]: ...


@dataclass
class RoutePlan:
    primary: str
    verifier: str | None
    use_retrieval: bool
    tools: list[str]
    verify: bool
    mode: str
    task_kind: str
    max_output_tokens: int
    reasons: list[str] = field(default_factory=list)
    rejected: dict[str, str] = field(default_factory=dict)
    best_effort: bool = False
    optimizer_note: str = ""

    @property
    def pathway(self) -> str:
        parts = []
        if self.use_retrieval:
            parts.append("rag")
        parts += self.tools
        parts.append(self.primary)
        if self.verify:
            parts.append("verify:" + (self.verifier or "deterministic"))
        return ">".join(parts)

    def to_dict(self) -> dict:
        return {"primary": self.primary, "verifier": self.verifier, "use_retrieval": self.use_retrieval,
                "tools": self.tools, "verify": self.verify, "mode": self.mode, "task_kind": self.task_kind,
                "max_output_tokens": self.max_output_tokens, "reasons": self.reasons,
                "rejected": self.rejected, "pathway": self.pathway, "best_effort": self.best_effort,
                "optimizer_note": self.optimizer_note}


def task_kind_for(a: Analysis, cx: ComplexityResult) -> str:
    if a.category == "code":
        return "code"
    if cx.category == "HIGH" or (cx.category == "MEDIUM" and (a.has_document or a.needs_freshness)):
        return "reasoning"
    return "general"


def min_quality(a: Analysis, cx: ComplexityResult, risk: RiskResult, mode: str = "BALANCED") -> float:
    q = {"LOW": 0.45, "MEDIUM": 0.60, "HIGH": 0.80}[cx.category]
    if a.needs_freshness:
        q = max(q, 0.75)             # fresh-information synthesis needs a stronger model
    elif a.has_document:
        # Retrieval grounds the answer, so a medium local model can handle moderate, low-risk document tasks
        # (confidence gate + escalation backstop it). Complex/high-risk or QUALITY/LOW_LATENCY-agnostic cases keep the strong floor.
        relaxed = cx.category != "HIGH" and risk.level == "LOW" and mode in ("ECONOMY", "BALANCED")
        q = max(q, 0.60 if relaxed else 0.75)
    if risk.level == "HIGH":
        q = max(q, 0.80)
    elif risk.level == "MEDIUM":
        q += 0.10
    return min(q, 0.95)


def _est_tokens(cx: ComplexityResult, a: Analysis) -> tuple[int, int]:
    in_tok = 150 + a.word_count * 2 + (1200 if a.has_document else 0)
    return in_tok, cx.estimated_tokens


def route(a: Analysis, cx: ComplexityResult, risk: RiskResult, mode: str, registry: ModelRegistry,
          budget: Budget, *, search_available: bool = False, documents_available: bool = False,
          advisor: Advisor | None = None, force_model: str | None = None) -> RoutePlan:
    mode = mode if mode in MODES else "BALANCED"
    kind = task_kind_for(a, cx)
    modal_caps = ({"vision"} if a.has_image else set()) | ({"audio"} if a.has_audio else set())
    need_caps = {"code" if a.category == "code" else "general"} | modal_caps
    floor = min_quality(a, cx, risk, mode)
    in_tok, out_tok = _est_tokens(cx, a)
    reasons: list[str] = [f"Complexity {cx.category} ({cx.score}), risk {risk.level} → required {kind} quality ≥ {floor:.2f}."]
    rejected: dict[str, str] = {}

    eligible: list[ModelSpec] = []
    for m in registry.models.values():
        if not m.preferred:
            rejected[m.key] = "disabled by user preference"
        elif not m.available:
            rejected[m.key] = f"unavailable ({m.unavailable_reason or 'health check failed'})"
        elif not need_caps <= m.capabilities:
            rejected[m.key] = f"lacks {sorted(need_caps - m.capabilities)} capability"
        elif m.quality[kind] < floor:
            rejected[m.key] = f"{kind} quality {m.quality[kind]:.2f} below required {floor:.2f}"
        else:
            ok, why = budget.can_afford(in_tok + out_tok, m.est_cost(in_tok, out_tok))
            if ok:
                eligible.append(m)
            else:
                rejected[m.key] = f"unaffordable under budget: {why}"

    best_effort = False
    if force_model:  # used by the fixed-pipeline baseline
        chosen = registry.get(force_model)
        reasons.append(f"Model forced by fixed pipeline: {chosen.key}.")
    else:
        if not eligible:
            pool = [m for m in registry.available() if need_caps <= m.capabilities]
            if not pool and not modal_caps:
                pool = registry.available()
            if not pool:
                raise RuntimeError(f"No available model supports {sorted(need_caps)}. Start Ollama or configure GEMINI_API_KEY.")
            chosen = max(pool, key=lambda m: m.quality[kind])
            best_effort = True
            reasons.append(f"No model met the quality floor; using best available ({chosen.key}) and flagging best-effort.")
        else:
            wq, wl, wc = WEIGHTS[mode]
            max_lat = max(m.avg_latency_ms for m in eligible) or 1
            max_cost = max((m.est_cost(in_tok, out_tok) or 0) for m in eligible) or 1e-9
            scored = []
            for m in eligible:
                lat_s = 1 - m.avg_latency_ms / max_lat * 0.9
                c = m.est_cost(in_tok, out_tok) or 0.0
                cost_s = 1 - c / max_cost
                s = wq * m.quality[kind] + wl * lat_s + wc * cost_s
                scored.append((s * m.reliability, m))
            scored.sort(key=lambda t: -t[0])
            chosen = scored[0][1]
            reasons.append(f"{mode} weights (quality {wq}, latency {wl}, cost {wc}) ranked: "
                           + ", ".join(f"{m.key}={s:.2f}" for s, m in scored) + f" → {chosen.key}.")
            for s, m in scored[1:]:
                rejected[m.key] = f"eligible but outscored by {chosen.key} under {mode} ({s:.2f} < {scored[0][0]:.2f})"

    optimizer_note = ""
    if advisor and not force_model and eligible:
        ctx = {"category": a.category, "complexity": cx.category, "risk": risk.level, "mode": mode}
        pick, note = advisor.advise(ctx, [m.key for m in eligible])
        optimizer_note = note
        if pick and pick != chosen.key and pick in [m.key for m in eligible]:
            rejected[chosen.key] = f"replaced by historically better pathway {pick}"
            rejected.pop(pick, None)
            chosen = registry.get(pick)
            reasons.append(f"Adaptive policy overrode baseline: {note}")

    if modal_caps:
        reasons.append(f"Multimodal input: only models with {sorted(modal_caps)} capability are eligible.")
    use_retrieval = bool(a.has_document and documents_available)
    if use_retrieval:
        reasons.append("Retrieval activated: query refers to uploaded documents.")
    elif a.has_document:
        reasons.append("Document referenced but none indexed; retrieval skipped.")
    else:
        rejected["retrieval"] = "no document context needed"

    tools: list[str] = []
    if a.math_expression:
        tools.append("calculator")
        reasons.append(f"Calculator tool: deterministic arithmetic for '{a.math_expression}' (never delegated to an LLM).")
    if a.needs_freshness:
        tools.append("web_search")
        reasons.append("Web search: freshness-sensitive query" + ("" if search_available else " (search not configured; will be reported as unavailable, not invented)") + ".")
    if "calculator" not in tools:
        rejected["calculator"] = "no extractable arithmetic expression"
    if "web_search" not in tools:
        rejected["web_search"] = "query is not freshness-sensitive"

    verify = (risk.level == "HIGH" or cx.category == "HIGH"
              or (mode == "QUALITY" and cx.category != "LOW")
              or (a.has_document and mode != "ECONOMY"))
    verifier = None
    if verify:
        others = [m for m in registry.available() if m.key != chosen.key and modal_caps <= m.capabilities]
        pool = [m for m in others if m.quality["reasoning"] >= 0.6] or others
        verifier = max(pool, key=lambda m: m.quality["reasoning"]).key if pool else None
        why = "high risk" if risk.level == "HIGH" else "high complexity" if cx.category == "HIGH" else "grounded/quality-mode answer"
        reasons.append(f"Independent verification justified by {why}; verifier = {verifier or 'deterministic checks only (no second model available)'}.")
    else:
        reasons.append("Verification skipped: low stakes; deterministic checks + confidence gate only.")

    return RoutePlan(chosen.key, verifier, use_retrieval, tools, verify, mode, kind,
                     MAX_TOKENS_BY_COMPLEXITY[cx.category], reasons, rejected, best_effort, optimizer_note)
