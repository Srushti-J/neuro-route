"""Module 9: escalation decisions. Pure function — executor applies it and records the event."""
from __future__ import annotations

from dataclasses import dataclass

from ..providers.registry import ModelRegistry
from .budget import Budget
from .confidence import ConfidenceResult


@dataclass
class EscalationDecision:
    action: str                 # accept | escalate | terminate_uncertain
    next_model: str | None
    reason: str


def decide(conf: ConfidenceResult, *, tried: list[str], task_kind: str, registry: ModelRegistry,
          budget: Budget, escalations_done: int, max_escalations: int, accept: float,
          est_tokens: int = 800, required: set[str] | None = None) -> EscalationDecision:
    if conf.score >= accept and conf.status != "FAILED":
        return EscalationDecision("accept", None, f"confidence {conf.score:.2f} ≥ {accept:.2f}")
    halt = budget.exhausted()
    if halt:
        return EscalationDecision("terminate_uncertain", None, f"cannot escalate: {halt}")
    if escalations_done >= max_escalations:
        return EscalationDecision("terminate_uncertain", None, f"escalation limit reached ({max_escalations})")
    cur_q = max((registry.models[k].quality[task_kind] for k in tried), default=0.0)
    stronger = [m for m in registry.available()
                if m.key not in tried and m.quality[task_kind] > cur_q and (required or set()) <= m.capabilities
                and budget.can_afford(est_tokens, m.est_cost(est_tokens, est_tokens))[0]]
    if not stronger:
        return EscalationDecision("terminate_uncertain", None, "no stronger, affordable model available")
    # cheapest of the stronger models that clears the bar, else the strongest
    nxt = min(stronger, key=lambda m: (m.est_cost(est_tokens, est_tokens) or 0, -m.quality[task_kind]))
    return EscalationDecision("escalate", nxt.key,
                              f"confidence {conf.score:.2f} < {accept:.2f} ({'; '.join(conf.issues[:2]) or 'low score'}) → {nxt.key}")
