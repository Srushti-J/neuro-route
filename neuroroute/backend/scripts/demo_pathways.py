"""Prints the REAL routing decisions (analysis -> complexity -> risk -> route) for the hackathon scenarios.
No model is called, so this runs offline and shows exactly which pathway NeuroRoute would build.
Usage:  python scripts/demo_pathways.py
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Settings
from app.core import analyzer
from app.core.budget import Budget
from app.core.complexity import estimate_complexity
from app.core.risk import assess_risk
from app.core.router import route
from app.providers.registry import default_registry

SCENARIOS = [
    ("Easy request", "What is object-oriented programming?", {}),
    ("Coding", "Write a Python function to find duplicate values in a list and explain its time complexity.", {}),
    ("Fresh information", "Explain the latest developments in agentic AI.", {"search": True}),
    ("Moderate: RAG + medium model", "Summarize the uploaded report's methodology and limitations.", {"docs": True}),
    ("Document analysis (complex)", "Analyze the uploaded papers, compare their methodologies, identify contradictions and recommend future research directions.", {"docs": True}),
    ("High-risk (medical)", "How much ibuprofen should I take for a headache? What dose is safe?", {}),
    ("Calculator tool", "Calculate the monthly cloud spend: 3 * 24 * 30 * 0.12 dollars", {}),
    ("Vision", "What is in this image?", {"mods": {"image"}}),
    ("Audio", "Transcribe and summarize this recording.", {"mods": {"audio"}}),
    ("Ambiguous (escalation candidate)", "Is it better to do the thing with that approach or the other one?", {}),
]

for name, q, opt in SCENARIOS:
    a = analyzer.analyze(q, documents_available=opt.get("docs", False), modalities=opt.get("mods", set()))
    cx, rk = estimate_complexity(a), assess_risk(q)
    for mode in ("ECONOMY", "QUALITY"):
        p = route(a, cx, rk, mode, default_registry(Settings()), Budget(), search_available=opt.get("search", False),
                  documents_available=opt.get("docs", False))
        print(f"[{name}] {mode:8s} complexity={cx.category}({cx.score}) risk={rk.level:6s} -> {p.pathway}")
    print(f"    why: {p.reasons[0]}")
    print()
