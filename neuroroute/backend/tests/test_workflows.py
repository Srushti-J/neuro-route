"""Integration tests for the execution engine using MOCK providers (deterministic).
These do NOT demonstrate live Ollama/Gemini integration — see tests/live/ and README for that."""
from conftest import CODE_ANSWER, GOOD_VERDICT, OOP, run

from app.core.budget import Budget
from app.rag.retrieval import LexicalRetriever
from app.tools.registry import ToolRegistry, WebSearchTool


def kinds(res):
    return [n["kind"] for n in res["graph"]["nodes"] if n["status"] != "SKIPPED"]


def test_simple_request_single_cheap_model(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP})
    res = run(eng.run("What is object-oriented programming?"))
    assert res["models_used"] == ["ollama/gemma3:4b"] and not ge.calls
    assert res["route"]["pathway"] == "gemma" and res["confidence"]["score"] >= 0.7
    assert "verify" not in kinds(res) and res["budget"]["api_cost_usd"] == 0
    assert res["termination_reason"].startswith("accepted") and res["success"]


def test_coding_request_qwen_with_validation(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"qwen2.5-coder:7b": CODE_ANSWER})
    res = run(eng.run("Write a Python function to find duplicate values in a list and explain its time complexity."))
    assert res["models_used"] == ["ollama/qwen2.5-coder:7b"]
    assert "validate" in kinds(res) and res["confidence"]["status"] == "PARTIALLY_VERIFIED"


def test_tool_request_uses_calculator_deterministically(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": "The monthly spend works out to 259.2 dollars in total, computed from the hourly rate."})
    res = run(eng.run("Calculate the monthly cloud cost: 3 * 24 * 30 * 0.12 dollars"))
    t = res["tools"][0]
    assert t["tool"] == "calculator" and t["success"] and t["data"]["value"] == 259.2
    assert "TOOL RESULT" in (ol.calls + ge.calls)[0][1]


def test_wrong_number_is_caught_and_escalated(engine_factory):
    eng, ol, ge = engine_factory(
        script_ollama={"gemma3:4b": "The monthly spend is about 300 dollars based on typical cloud usage patterns here."},
        script_gemini={"gemini-2.5-flash": "The monthly spend is 259.2 dollars, computed as 3 * 24 * 30 * 0.12 for the whole month."})
    res = run(eng.run("Calculate the monthly cloud cost: 3 * 24 * 30 * 0.12 dollars"))
    assert res["escalations"] and res["escalations"][0]["type"] == "escalation"
    assert res["success"] and "259.2" in res["answer"]


def test_search_unavailable_is_reported_not_invented(engine_factory):
    eng, ol, ge = engine_factory(script_gemini={"gemini-2.5-flash": "Agentic AI latest developments include tool use, planning agents, and multi-agent orchestration frameworks across industry. " * 3})
    res = run(eng.run("Explain the latest developments in agentic AI."))
    assert res["tools"][0]["tool"] == "web_search" and not res["tools"][0]["success"]
    assert "cannot be verified" in res["answer"] or "not configured" in res["answer"]
    assert res["confidence"]["score"] <= 0.65


def test_document_rag_with_verification(engine_factory):
    r = LexicalRetriever()
    r.add_document("paper.txt", "The methodology uses randomized controlled trials. Limitations include small sample size. "
                                "Future research should examine larger cohorts and long term outcomes. " * 10)
    ans = ("The methodology relies on randomized controlled trials [1]. Limitations include a small sample size [1]. "
           "Future research should examine larger cohorts and long term outcomes [1][2].")
    eng, ol, ge = engine_factory(retriever=r, script_gemini={"gemini-2.5-flash": ans}, script_ollama={"qwen2.5-coder:7b": GOOD_VERDICT, "gemma3:4b": GOOD_VERDICT})
    res = run(eng.run("Analyze the uploaded paper's methodology, limitations and future research opportunities."))
    assert res["route"]["use_retrieval"] and res["retrieval"] and res["retrieval"][0]["doc"] == "paper.txt"
    assert any(c.get("role") == "verifier" for c in res["model_calls"])
    assert res["confidence"]["status"] == "VERIFIED"


def test_low_confidence_triggers_escalation_then_accepts(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": "I'm not sure.", "qwen2.5-coder:7b": "I'm not sure."},
                                 script_gemini={"gemini-2.5-flash": "Supervised learning trains on labeled data to predict outputs, while unsupervised learning finds structure in unlabeled data such as clusters, so the key difference is labels."})
    res = run(eng.run("Explain the difference between supervised and unsupervised learning.", mode="ECONOMY"))
    assert res["route"]["primary"] == "gemma"
    assert [e["type"] for e in res["escalations"]] == ["escalation", "escalation"]
    assert res["models_used"] == ["ollama/gemma3:4b", "ollama/qwen2.5-coder:7b", "gemini/gemini-2.5-flash"]
    ids = [n["id"] for n in res["graph"]["nodes"]]
    assert "escalation_2" in ids and "generate_3" in ids and ["escalation_2", "generate_3"] in res["graph"]["edges"]
    assert res["success"]


def test_unresolved_returns_explicit_uncertainty(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": "I'm not sure."}, script_gemini={"gemini-2.5-flash": "I don't know."})
    res = run(eng.run("Explain the difference between supervised and unsupervised learning.", mode="ECONOMY"))
    assert "Uncertainty notice" in res["answer"] and res["termination_reason"].startswith("terminated with uncertainty")
    assert not res["success"]


def test_model_unavailable_fallback_is_honest(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP}, script_gemini={"gemini-2.5-flash": OOP}, fail={"gemma3:4b"})
    res = run(eng.run("What is object-oriented programming?"))
    assert res["model_calls"][0]["ok"] is False
    assert res["escalations"][0]["type"] == "fallback"
    assert res["models_used"] and "gemma" not in res["models_used"][0]
    assert eng.registry.get("gemma").failures == 1


def test_missing_model_marked_unavailable(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP}, script_gemini={"gemini-2.5-flash": OOP})
    eng.registry.mark_unavailable("gemma", "not installed")
    res = run(eng.run("What is object-oriented programming?"))
    assert res["route"]["primary"] != "gemma" and "unavailable" in res["route"]["rejected"]["gemma"]


def test_budget_exhaustion_stops_escalation(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": "I'm not sure."})
    res = run(eng.run("Explain the difference between supervised and unsupervised learning.", mode="ECONOMY",
                      budget=Budget(max_calls=1)))
    assert res["budget"]["model_calls"] == 1 and not ge.calls
    assert "limit" in res["termination_reason"]


def test_all_models_fail_reports_failure(engine_factory):
    eng, ol, ge = engine_factory(fail={"gemma3:4b", "qwen2.5-coder:7b"})
    eng.registry.mark_unavailable("gemini", "no key")
    res = run(eng.run("What is object-oriented programming?"))
    assert not res["success"] and res["answer"].startswith("No answer") or "failed" in res["termination_reason"]


def test_fixed_pipeline_always_uses_advanced_model(engine_factory):
    eng, ol, ge = engine_factory(script_gemini={"gemini-2.5-flash": OOP})
    res = run(eng.run("What is object-oriented programming?", fixed=True))
    assert res["pipeline"] == "fixed" and res["models_used"] == ["gemini/gemini-2.5-flash"] and not ol.calls
    assert not res["escalations"]


def test_events_match_real_activity(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP})
    seen = []
    res = run(eng.run("What is object-oriented programming?", on_event=seen.append))
    types = [e["type"] for e in seen]
    assert types[0] == "request_accepted" and types[-1] == "execution_completed"
    assert types.count("model_execution_started") == len(ol.calls) == 1
    assert [e["seq"] for e in seen] == list(range(1, len(seen) + 1))
    assert eng.events[res["request_id"]] == seen            # replay after reconnect


def test_graph_reflects_different_pathways(engine_factory):
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP, "qwen2.5-coder:7b": CODE_ANSWER})
    a = run(eng.run("What is object-oriented programming?"))
    b = run(eng.run("Write a Python function to find duplicate values in a list and explain its time complexity."))
    assert [n["id"] for n in a["graph"]["nodes"]] != [n["id"] for n in b["graph"]["nodes"]]


def test_optimizer_records_observation(engine_factory):
    from app.core.optimizer import Optimizer
    o = Optimizer()
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP}, optimizer=o)
    run(eng.run("What is object-oriented programming?"))
    assert o.status()["observations"] == 1


def test_cloud_calls_use_shorter_timeout(engine_factory):
    eng, ol, ge = engine_factory(script_gemini={"gemini-2.5-flash": OOP})
    seen = {}
    orig = ge.generate
    async def spy(model, prompt, system="", max_tokens=512, timeout=90.0, attachments=None):
        seen["t"] = timeout
        return await orig(model, prompt, system, max_tokens, timeout, attachments)
    ge.generate = spy
    run(eng.run("What is object-oriented programming?", fixed=True))
    assert seen["t"] == eng.s.gemini_timeout_s < eng.s.request_timeout_s


def test_provider_reported_truncation_lowers_confidence_and_flags_not_accepted(engine_factory):
    from app.providers.base import GenResult
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": OOP})
    orig = ol.generate
    async def cut(model, prompt, system="", max_tokens=512, timeout=90.0, attachments=None):
        r = await orig(model, prompt, system, max_tokens, timeout, attachments)
        r.finish_reason = "length"
        return r
    ol.generate = cut
    res = run(eng.run("What is object-oriented programming?", mode="ECONOMY"))
    assert any("truncated" in i for i in res["confidence"]["issues"]) or res["escalations"]
    assert "accepted" in res
