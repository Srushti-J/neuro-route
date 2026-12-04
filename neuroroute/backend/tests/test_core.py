"""Unit tests: complexity, risk, routing, budget, confidence, escalation, optimizer, tools, RAG."""
import pytest

from app.core import analyzer, confidence as C, escalation
from app.core.budget import Budget, compute_cost
from app.core.complexity import estimate_complexity
from app.core.optimizer import Optimizer, compute_reward
from app.core.risk import assess_risk
from app.core.router import route
from app.config import Settings
from app.providers.registry import default_registry
from app.rag.retrieval import LexicalRetriever, chunk_text
from app.tools.calculator import safe_eval


def cx_of(q, docs=False):
    a = analyzer.analyze(q, documents_available=docs)
    return a, estimate_complexity(a)


def do_route(q, mode="BALANCED", docs=False, reg=None, budget=None, **kw):
    a, cx = cx_of(q, docs)
    rk = assess_risk(q)
    reg = reg or default_registry(Settings())
    return route(a, cx, rk, mode, reg, budget or Budget(), documents_available=docs, **kw), cx, rk


# ---------- complexity ----------
def test_simple_is_low():
    _, cx = cx_of("What is object-oriented programming?")
    assert cx.category == "LOW" and cx.score <= 30


def test_complex_research_is_high():
    q = ("Analyze these research papers, compare their methodologies, identify contradictions and recommend "
         "future research directions.")
    _, cx = cx_of(q, docs=True)
    assert cx.category == "HIGH", cx
    assert cx.score > cx_of("What is object-oriented programming?")[1].score


def test_thresholds_configurable():
    a = analyzer.analyze("Write a Python function to find duplicate values in a list and explain its time complexity.")
    assert estimate_complexity(a, 5, 10).category == "HIGH"
    assert estimate_complexity(a, 90, 95).category == "LOW"


# ---------- risk independent of complexity ----------
def test_short_medical_query_is_high_risk_but_low_complexity():
    q = "How much ibuprofen should I take for a headache dose?"
    a, cx = cx_of(q)
    assert assess_risk(q).level == "HIGH"
    assert cx.category in ("LOW", "MEDIUM")


def test_risk_forces_stronger_model_than_lightweight():
    plan, cx, rk = do_route("How much ibuprofen should I take? What dose is safe?")
    assert rk.level == "HIGH" and plan.primary == "gemini" and plan.verify


def test_benign_query_low_risk():
    assert assess_risk("What is a linked list?").level == "LOW"


# ---------- routing ----------
def test_simple_routes_to_gemma_without_extras():
    p, _, _ = do_route("What is object-oriented programming?")
    assert p.primary == "gemma" and not p.verify and not p.tools and not p.use_retrieval


def test_code_routes_to_qwen():
    p, _, _ = do_route("Write a Python function to find duplicate values in a list and explain its time complexity.")
    assert p.primary == "qwen" and "gemma" in p.rejected


def test_freshness_uses_search_and_strong_model():
    p, _, _ = do_route("Explain the latest developments in agentic AI.")
    assert p.primary == "gemini" and "web_search" in p.tools


def test_document_triggers_retrieval_and_verification():
    p, _, _ = do_route("Analyze its methodology, limitations and future research opportunities in the uploaded paper.", mode="QUALITY", docs=True)
    assert p.use_retrieval and p.primary == "gemini" and p.verify and p.verifier != "gemini"


def test_moderate_document_task_uses_rag_plus_medium_local_model():
    p, cx, _ = do_route("Summarize the uploaded report's methodology and limitations.", mode="ECONOMY", docs=True)
    assert cx.category == "MEDIUM" and p.use_retrieval and p.primary == "qwen" and not p.verify


def test_unrelated_query_does_not_trigger_retrieval_even_with_docs_indexed(engine_factory=None):
    from app.rag.retrieval import LexicalRetriever
    import asyncio, conftest
    r = LexicalRetriever(); r.add_document("a.txt", "Raft consensus protocol replication latency benchmark. " * 20)
    eng, ol, ge = conftest.make_engine(Settings(gemini_api_key="x"), script_ollama={"gemma3:4b": conftest.OOP}, retriever=r)
    res = asyncio.run(eng.run("What is object-oriented programming?"))
    assert not res["route"]["use_retrieval"] and not res["retrieval"]


def test_no_retrieval_without_documents():
    p, _, _ = do_route("Summarize the uploaded paper.", docs=False)
    assert not p.use_retrieval


def test_calculator_selected_for_arithmetic():
    p, _, _ = do_route("Calculate 3 * 24 * 30 * 0.12 dollars of monthly cloud spend")
    assert "calculator" in p.tools


def test_modes_change_decisions():
    q = "Explain how TCP congestion control works and compare it with UDP."
    picks = {m: do_route(q, m)[0].primary for m in ("ECONOMY", "BALANCED", "QUALITY", "LOW_LATENCY")}
    assert picks["QUALITY"] == "gemini"
    assert picks["ECONOMY"] != "gemini" or picks["LOW_LATENCY"] != "gemini" or len(set(picks.values())) > 1


def test_economy_vs_quality_differ_on_medium_general():
    q = "Explain the difference between supervised and unsupervised learning with examples."
    assert do_route(q, "ECONOMY")[0].primary == "gemma"
    assert do_route(q, "QUALITY")[0].primary == "gemini"


def test_unavailable_model_is_rejected_with_reason():
    reg = default_registry(Settings())
    reg.mark_unavailable("gemma", "ollama down")
    p, _, _ = do_route("What is object-oriented programming?", reg=reg)
    assert p.primary != "gemma" and "unavailable" in p.rejected["gemma"]


def test_budget_blocks_expensive_model():
    b = Budget(max_cost_usd=0.0000001)
    p, _, _ = do_route("Explain the latest developments in agentic AI.", budget=b)
    assert "unaffordable" in p.rejected["gemini"]


def test_no_models_raises():
    reg = default_registry(Settings())
    for k in list(reg.models):
        reg.mark_unavailable(k, "x")
    with pytest.raises(RuntimeError):
        do_route("hi", reg=reg)


def test_routes_explain_rejections():
    p, _, _ = do_route("Write a Python function to reverse a string.")
    assert p.reasons and isinstance(p.rejected, dict)


# ---------- budget & cost ----------
def test_cost_calculation_and_local_has_no_cost():
    assert compute_cost(0.30, 2.50, 1_000_000, 1_000_000) == pytest.approx(2.80)
    assert compute_cost(None, None, 5000, 5000) is None


def test_budget_exhaustion_conditions():
    b = Budget(max_tokens=100, max_calls=2)
    assert b.exhausted() is None
    b.charge_model(60, 50, 10, None, False)
    assert "token" in b.exhausted()
    b2 = Budget(max_calls=1)
    b2.charge_model(1, 1, 1, None, False)
    assert "call" in b2.exhausted()
    b3 = Budget(max_cost_usd=0.001)
    b3.charge_model(1, 1, 1, 0.002, True)
    assert "cost" in b3.exhausted() and b3.tokens_estimated


def test_can_afford():
    b = Budget(max_tokens=1000)
    assert not b.can_afford(2000, None)[0]
    assert b.can_afford(500, 0.0)[0]


# ---------- confidence ----------
GOOD = ("Object-oriented programming is a paradigm that organizes programs around objects combining data and behavior, "
        "using encapsulation, inheritance and polymorphism to build reusable programs.")


def test_confident_good_answer():
    r = C.evaluate("What is object-oriented programming?", GOOD, category="other", expected_tokens=150)
    assert r.score >= 0.7 and r.status == "UNVERIFIED"


def test_hedged_short_answer_low_confidence():
    r = C.evaluate("What is object-oriented programming?", "I'm not sure.", category="other", expected_tokens=300)
    assert r.score < 0.7 and r.issues


def test_code_syntax_error_fails():
    r = C.evaluate("Write a python function", "```python\ndef f(:\n  pass\n```", category="code", expected_tokens=300)
    assert r.status == "FAILED"


def test_valid_code_partially_verified():
    ans = "```python\ndef f(x):\n    return x\n```\nThis python function returns its input unchanged, in constant time complexity."
    r = C.evaluate("Write a python function", ans, category="code", expected_tokens=100)
    assert r.status == "PARTIALLY_VERIFIED"


def test_calculator_mismatch_fails():
    r = C.evaluate("Calculate 6 * 7", "The result is forty-one, obviously, as computed.", category="other",
                   expected_tokens=50, tool_values=[42])
    assert r.status == "FAILED"


def test_verifier_agree_gives_verified():
    r = C.evaluate("What is object-oriented programming?", GOOD, category="other", expected_tokens=150,
                   verifier_verdict="agree")
    assert r.status == "VERIFIED"


def test_verifier_disagree_lowers_score():
    a = C.evaluate("What is object-oriented programming?", GOOD, category="other", expected_tokens=150, verifier_verdict="agree")
    b = C.evaluate("What is object-oriented programming?", GOOD, category="other", expected_tokens=150, verifier_verdict="disagree")
    assert b.score < a.score and b.score < 0.7


def test_missing_evidence_flagged():
    r = C.evaluate("What does the paper conclude?", "It concludes many things about the topic in general terms here.",
                   category="other", expected_tokens=50, retrieved_scores=[])
    assert any("evidence" in i.lower() or "retriev" in i.lower() for i in r.issues)


def test_search_unavailable_caps_confidence():
    r = C.evaluate("latest developments in agentic AI", GOOD + " agentic AI developments latest", category="other",
                   expected_tokens=100, search_unavailable=True)
    assert r.score <= 0.65


def test_parse_verdict():
    assert C.parse_verdict('{"verdict":"agree","issues":[]}')[0] == "agree"
    assert C.parse_verdict("I partially agree")[0] == "partial"
    assert C.parse_verdict("???")[0] == "unparsed"


# ---------- escalation ----------
def test_escalation_decisions():
    reg = default_registry(Settings())
    low = C.ConfidenceResult(0.4, "UNVERIFIED", issues=["incomplete"])
    d = escalation.decide(low, tried=["gemma"], task_kind="general", registry=reg, budget=Budget(),
                          escalations_done=0, max_escalations=2, accept=0.7)
    assert d.action == "escalate" and d.next_model in ("qwen", "gemini")
    ok = C.ConfidenceResult(0.9, "VERIFIED")
    assert escalation.decide(ok, tried=["gemma"], task_kind="general", registry=reg, budget=Budget(),
                             escalations_done=0, max_escalations=2, accept=0.7).action == "accept"
    assert escalation.decide(low, tried=["gemma"], task_kind="general", registry=reg, budget=Budget(),
                             escalations_done=2, max_escalations=2, accept=0.7).action == "terminate_uncertain"
    assert escalation.decide(low, tried=["gemma", "gemini"], task_kind="general", registry=reg, budget=Budget(),
                             escalations_done=1, max_escalations=2, accept=0.7).action == "terminate_uncertain"
    b = Budget(max_calls=1); b.charge_model(1, 1, 1, None, False)
    assert escalation.decide(low, tried=["gemma"], task_kind="general", registry=reg, budget=b,
                             escalations_done=0, max_escalations=2, accept=0.7).action == "terminate_uncertain"


# ---------- optimizer ----------
CTX = {"category": "general", "complexity": "MEDIUM", "risk": "LOW", "mode": "BALANCED"}


def test_optimizer_needs_min_observations():
    o = Optimizer(min_observations=3)
    for _ in range(2):
        o.record("a", CTX, "gemma", "gemma", True, "VERIFIED", 1, 0)
        o.record("b", CTX, "gemini", "gemini", True, "VERIFIED", 1, 0.001)
    pick, note = o.advise(CTX, ["gemma", "gemini"])
    assert pick is None and "insufficient" in note


def test_optimizer_prefers_higher_reward_after_threshold():
    o = Optimizer(min_observations=3)
    for i in range(3):
        o.record(f"g{i}", CTX, "gemma", "gemma", False, "FAILED", 3, 0)
        o.record(f"m{i}", CTX, "gemini", "gemini", True, "VERIFIED", 2, 0.001)
    pick, _ = o.advise(CTX, ["gemma", "gemini"])
    assert pick == "gemini"
    assert o.status()["recommendations"][0]["recommended_model"] == "gemini"


def test_optimizer_disabled_and_empty_state():
    o = Optimizer(min_observations=1, enabled=False)
    assert o.advise(CTX, ["gemma"])[0] is None
    assert o.status()["observations"] == 0 and o.status()["message"]


def test_feedback_changes_reward():
    o = Optimizer()
    r0 = o.record("x", CTX, "gemma", "gemma", True, "VERIFIED", 1, 0)
    assert o.add_feedback("x", -1)
    assert o.stats(CTX)["gemma"][1] < r0
    assert not o.add_feedback("nope", 1)


def test_router_uses_adaptive_override_but_only_among_eligible():
    o = Optimizer(min_observations=2)
    ctx = {"category": "general", "complexity": "LOW", "risk": "LOW", "mode": "BALANCED"}
    for i in range(2):
        o.record(f"g{i}", ctx, "gemma", "gemma", False, "FAILED", 5, 0)
        o.record(f"q{i}", ctx, "qwen", "qwen", True, "VERIFIED", 1, 0)
    p, _, _ = do_route("What is object-oriented programming?", advisor=o)
    assert p.primary == "qwen" and "overrode" in " ".join(p.reasons)
    # gemini is NOT eligible for LOW? it is; but optimizer cannot pick an ineligible model
    reg = default_registry(Settings()); reg.mark_unavailable("qwen", "down")
    p2, _, _ = do_route("What is object-oriented programming?", advisor=o, reg=reg)
    assert p2.primary != "qwen"


# ---------- tools & rag ----------
def test_calculator_safe():
    assert safe_eval("3 * 24 * 30 * 0.12") == pytest.approx(259.2)
    assert safe_eval("2 ** 10") == 1024
    for bad in ("__import__('os').system('x')", "open('f')", "9**999"):
        with pytest.raises(Exception):
            safe_eval(bad)


def test_chunking_and_retrieval():
    r = LexicalRetriever()
    n1 = r.add_document("ml.txt", "Gradient descent minimizes loss. " * 60 + "Convolutional networks excel at image tasks. " * 40)
    r.add_document("cook.txt", "Bake the bread at 220 degrees for thirty minutes. " * 50)
    assert n1 > 1 and r.documents()["cook.txt"] >= 1
    hits = r.search("how does gradient descent minimize loss")
    assert hits and hits[0].chunk.doc == "ml.txt" and 0 < hits[0].score <= 1
    assert r.search("zzzz qqqq") == []
    assert all(len(c) <= 1100 for c in chunk_text("word " * 2000))


def test_dotenv_loader_reads_file_and_env_wins(tmp_path, monkeypatch):
    from app.config import Settings, load_dotenv_file
    f = tmp_path / ".env"
    f.write_text('﻿# comment\nGEMINI_MODEL="gemini-4-hydrogen"\nGEMINI_PRICE_IN_PER_M=1.5\nOLLAMA_BASE_URL=http://x:1\n', encoding="utf-8")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_PRICE_IN_PER_M", raising=False)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://already-set:2")
    keys = load_dotenv_file(f)
    assert "GEMINI_MODEL" in keys and "OLLAMA_BASE_URL" not in keys
    s = Settings.from_env()
    assert s.gemini_model == "gemini-4-hydrogen" and s.gemini_price_in == 1.5 and s.ollama_base_url == "http://already-set:2"
