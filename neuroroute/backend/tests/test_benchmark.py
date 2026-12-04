from conftest import run

from app.evaluation.benchmark_runner import pct_change, pct_gain, run_benchmark, score_answer
from app.evaluation.datasets import BENCHMARK


def test_dataset_size_and_coverage():
    assert len(BENCHMARK) >= 30
    assert {"general", "summarization", "code", "math", "document"} <= {i["category"] for i in BENCHMARK}
    assert len({i["id"] for i in BENCHMARK}) == len(BENCHMARK)


def test_percent_formulas():
    assert pct_change(10, 4) == 60.0          # ((fixed-new)/fixed)*100
    assert pct_change(10, 15) == -50.0        # honest negative when slower
    assert pct_gain(0.5, 0.75) == 50.0 and pct_change(0, 1) is None


def test_score_answer_code_requires_valid_syntax():
    item = next(i for i in BENCHMARK if i["id"] == "code2")
    assert score_answer(item, "```python\ndef rev(s):\n    return s[::-1]\n```") == 1.0
    assert score_answer(item, "```python\ndef rev(:\n```") == 0.0


def test_benchmark_runs_both_pipelines_with_mock(engine_factory):
    def gem(prompt):
        q = prompt.split("QUESTION:")[-1].strip()
        return f"Regarding '{q}': this is a thorough explanation covering the main points, definitions and details in sufficient depth. " * 3
    eng, ol, ge = engine_factory(script_ollama={"gemma3:4b": gem}, script_gemini={"gemini-2.5-flash": gem})
    res = run(run_benchmark(eng, limit=2, categories=["general"], trials=2))
    assert res["queries"] == 2 and len(res["rows"]) == 8
    assert {r["pipeline"] for r in res["rows"]} == {"fixed", "neuroroute"}
    assert res["fixed"]["n"] == res["neuroroute"]["n"] == 4
    assert res["neuroroute"]["cost_usd"] <= res["fixed"]["cost_usd"]   # gemma is local/free; fixed uses gemini
    assert "latency_reduction_pct" in res["summary"]
