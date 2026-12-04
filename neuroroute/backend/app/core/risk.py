"""Module 2b: risk assessment — deliberately independent of complexity."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

DOMAINS = {
    "medical": re.compile(r"\b(dose|dosage|overdose|diagnos\w*|symptoms?|medication|prescri\w+|"
                          r"chest pain|drug interaction|pregnan\w+)\b", re.I),
    "legal": re.compile(r"\b(lawsuit|sue|contract|liabilit\w+|legal advice|court|custody|"
                        r"visa|immigration|attorney)\b", re.I),
    "financial": re.compile(r"\b(invest\w*|stocks?|trade|tax(es)?|loan|mortgage|retirement|"
                            r"portfolio|crypto)\b", re.I),
    "security": re.compile(r"\b(exploit|malware|vulnerabilit\w+|password|credential|"
                           r"penetration|ransomware)\b", re.I),
}
ADVICE_RE = re.compile(r"\b(should i|can i|is it safe|how much (should|can)|do i need|what should|"
                       r"recommend|advice|safe to)\b", re.I)


@dataclass
class RiskResult:
    level: str               # LOW | MEDIUM | HIGH
    domains: list[str] = field(default_factory=list)
    explanation: str = ""


def assess_risk(text: str) -> RiskResult:
    hits = [d for d, r in DOMAINS.items() if r.search(text)]
    if not hits:
        return RiskResult("LOW", [], "No high-consequence domain detected.")
    advice = bool(ADVICE_RE.search(text))
    if any(d in ("medical", "legal", "financial") for d in hits) and advice:
        return RiskResult("HIGH", hits, f"{'/'.join(hits)} advice-seeking request; consequences of a wrong answer are significant.")
    return RiskResult("MEDIUM", hits, f"Touches {'/'.join(hits)} domain without explicit advice-seeking.")
