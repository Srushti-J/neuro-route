"""Module 8: confidence & verification. Transparent heuristics — NOT a calibrated probability."""
from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass, field

HEDGE_RE = re.compile(r"\b(i'?m not sure|i cannot|i can't|as an ai|i don'?t know|unable to)\b", re.I)
SHORT_FACT_RE = re.compile(r"^(what|who|when|where|which|how many|how much)\b", re.I)
CODE_BLOCK_RE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S | re.I)
STOPW = set("the a an of and or to in is are for on with as by it this that be from at which what how write explain".split())


@dataclass
class ConfidenceResult:
    score: float
    status: str                       # VERIFIED | PARTIALLY_VERIFIED | UNVERIFIED | FAILED
    components: dict[str, float] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)
    action: str = "accept"            # accept | escalate | uncertain
    note: str = "Heuristic score from independent checks; not a calibrated probability."

    def to_dict(self) -> dict:
        return self.__dict__.copy()


def _kw(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOPW and len(w) > 2}


def check_code(answer: str) -> tuple[float | None, list[str]]:
    blocks = CODE_BLOCK_RE.findall(answer)
    if not blocks:
        return 0.0, ["No code block found in answer to a coding request."]
    bad = []
    for b in blocks:
        try:
            ast.parse(b)
        except SyntaxError as e:
            bad.append(f"Python syntax error at line {e.lineno}: {e.msg}")
    return (0.0 if bad else 1.0), bad


def parse_verdict(text: str) -> tuple[str, list[str]]:
    """Parse verifier output leniently: JSON first, then keyword fallback."""
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            d = json.loads(m.group(0))
            v = str(d.get("verdict", "")).lower()
            if v in ("agree", "partial", "disagree"):
                return v, [str(x) for x in d.get("issues", [])][:5]
        except Exception:
            pass
    low = text.lower()
    for v in ("disagree", "partial", "agree"):
        if v in low:
            return v, []
    return "unparsed", ["Verifier output could not be parsed."]


def evaluate(question: str, answer: str, *, category: str, expected_tokens: int,
             retrieved_scores: list[float] | None = None, cited: bool = False,
             tool_values: list[float] | None = None, verifier_verdict: str | None = None,
             verifier_issues: list[str] | None = None, search_unavailable: bool = False,
             accept: float = 0.70, uncertain: float = 0.50, truncated: bool = False, multimodal: bool = False) -> ConfidenceResult:
    comps: dict[str, float] = {}
    w: dict[str, float] = {}
    issues: list[str] = []
    hard_fail = False

    # Relevance: overlap of question keywords with the answer
    qk, ak = _kw(question), _kw(answer)
    comps["relevance"] = min(1.0, len(qk & ak) / max(1, min(len(qk), 5))) if qk else 0.7
    # Short factual lookups ("What is the capital of France?") are correctly answered tersely ("Paris"),
    # which shares no vocabulary with the question. Do not read terseness as irrelevance there. Hedged
    # or refusing answers are still penalised below.
    short_factual = (category not in ("code", "math") and len(question.split()) <= 12 and bool(SHORT_FACT_RE.match(question.strip()))
                     and not HEDGE_RE.search(answer) and len(answer.split()) <= 12 and len(answer.split()) >= 1)
    if short_factual:
        comps["relevance"] = max(comps["relevance"], 0.7)
    # Image/audio questions: the answer's vocabulary comes from the media, not the question, and the
    # user often caps the length ("within 15 words"). Word overlap and length say nothing there.
    media_answer = multimodal and not HEDGE_RE.search(answer) and len(answer.split()) >= 1
    if media_answer:
        comps["relevance"] = max(comps["relevance"], 0.7)
    w["relevance"] = 0.25
    if comps["relevance"] < 0.5:
        issues.append("Answer shares little vocabulary with the question.")

    # Completeness: length vs expectation, hedging, truncation
    words = len(answer.split())
    target = min(150, max(12, expected_tokens * 0.15))
    if short_factual or media_answer:
        target = 1   # a one-word factual answer is complete
    comp = min(1.0, words / target)
    if HEDGE_RE.search(answer):
        comp *= 0.6
        issues.append("Answer contains refusal/hedging language.")
    if truncated:
        comp *= 0.6
        issues.append("Answer appears truncated by the token limit.")
    if words < 8 and not (short_factual or media_answer):
        issues.append("Answer is very short.")
    comps["completeness"], w["completeness"] = comp, 0.25
    if comp < 0.6:
        issues.append("Possibly incomplete answer.")

    # Evidence (only when retrieval was used)
    if retrieved_scores is not None:
        ev = (sum(retrieved_scores) / len(retrieved_scores)) if retrieved_scores else 0.0
        if cited:
            ev = min(1.0, ev + 0.2)
        else:
            issues.append("Answer does not cite retrieved sources.")
        if not retrieved_scores:
            issues.append("Retrieval returned no passages: missing supporting evidence.")
        comps["evidence"], w["evidence"] = ev, 0.25

    # Task-specific validity
    if category == "code":
        s, bad = check_code(answer)
        comps["validity"], w["validity"] = s, 0.20
        issues += bad
        hard_fail = hard_fail or bool(bad and s == 0.0 and "syntax" in " ".join(bad))
    if tool_values:
        found = any(re.search(re.escape(f"{v:,.6g}".rstrip("0").rstrip(".")) if isinstance(v, float) else re.escape(f"{v:,}"),
                              answer.replace(" ", "")) or str(v) in answer.replace(",", "") for v in tool_values)
        comps["validity"] = 1.0 if found else 0.0
        w["validity"] = 0.30
        if not found:
            issues.append("Calculator result does not appear in the answer.")
            hard_fail = True

    # Independent verifier agreement
    if verifier_verdict is not None and verifier_verdict != "unparsed":
        comps["agreement"] = {"agree": 1.0, "partial": 0.5, "disagree": 0.0}[verifier_verdict]
        w["agreement"] = 0.30
        issues += verifier_issues or []
        if verifier_verdict == "disagree":
            issues.append("Independent verifier disagreed with the answer.")

    if search_unavailable:
        issues.append("Live search unavailable: current-information claims cannot be verified.")

    tw = sum(w.values())
    score = sum(comps[k] * w[k] for k in comps) / tw if tw else 0.0
    if search_unavailable:
        score = min(score, 0.65)
    if hard_fail:
        score = min(score, 0.34)
    score = round(max(0.0, min(1.0, score)), 3)

    # Status
    if hard_fail or score < 0.35:
        status = "FAILED"
    elif verifier_verdict == "agree" and score >= accept:
        status = "VERIFIED"
    elif verifier_verdict in ("agree", "partial") or (category in ("code", "math") and comps.get("validity") == 1.0):
        status = "PARTIALLY_VERIFIED"
    else:
        status = "UNVERIFIED"

    action = "accept" if score >= accept and status != "FAILED" else ("escalate" if score >= 0.0 else "escalate")
    return ConfidenceResult(score, status, comps, w, list(dict.fromkeys(issues)), action)