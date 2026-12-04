"""Runs the fixed-vs-NeuroRoute benchmark against LIVE providers and writes a report.
Usage (from backend/, venv active, Ollama running, GEMINI_API_KEY set in .env or environment):
    python scripts/live_benchmark.py --trials 3 --mode BALANCED
Outputs reports/benchmark_<timestamp>.json and .md. Numbers are whatever the run measures - good or bad.
"""
import argparse, asyncio, json, os, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

def load_env():
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

load_env()
from app.config import Settings
from app.core.optimizer import Optimizer
from app.evaluation.benchmark_runner import run_benchmark
from app.providers.gemini import GeminiProvider
from app.providers.ollama import OllamaProvider
from app.providers.registry import default_registry
from app.rag.retrieval import make_retriever
from app.tools.registry import ToolRegistry, WebSearchTool
from app.agents.workflows import Engine


async def main(a):
    s = Settings.from_env()
    if s.mock_mode:
        sys.exit("MOCK_MODE=1 is set; refusing to produce benchmark numbers from canned responses.")
    eng = Engine(s, default_registry(s), {"ollama": OllamaProvider(s.ollama_base_url), "gemini": GeminiProvider(s.gemini_api_key, s.gemini_thinking_headroom)},
                 ToolRegistry(WebSearchTool(s.search_provider, s.search_api_key)), make_retriever(), Optimizer(":memory:"))
    health = await eng.refresh_health()
    avail = {k: m.available for k, m in eng.registry.models.items()}
    print("Model availability:", avail)
    if not avail.get("gemini"):
        sys.exit("Gemini unavailable -> the fixed baseline cannot run. Set GEMINI_API_KEY.")
    if not any(v for k, v in avail.items() if k != "gemini"):
        print("WARNING: no local model available; NeuroRoute will also use Gemini and show little difference.")

    def prog(p):
        print(f"  {p['done']}/{p['total']}  {p['id']} [{p['pipeline']}]", flush=True)

    res = await run_benchmark(eng, mode=a.mode, trials=a.trials, limit=a.limit, categories=a.categories, progress=prog)
    os.makedirs(os.path.join(ROOT, "reports"), exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = os.path.join(ROOT, "reports", f"benchmark_{stamp}")
    json.dump({"availability": avail, "health": health, "result": res}, open(base + ".json", "w"), indent=2, default=str)

    f, n, sm = res["fixed"], res["neuroroute"], res["summary"]
    md = [f"# NeuroRoute benchmark ({stamp})", f"Mode `{res['mode']}`, {res['queries']} queries x {res['trials']} trial(s), fixed model `{res['fixed_model']}`.",
          f"Model availability at run time: {avail}", "", "| Metric | Fixed | NeuroRoute | Change |", "|---|---|---|---|"]
    rows = [("Quality (0-1)", f["quality"], n["quality"], sm["quality_change_pct"]), ("Avg latency (s)", f["latency_s"], n["latency_s"], sm["latency_reduction_pct"]),
            ("Avg tokens", f["tokens"], n["tokens"], sm["token_reduction_pct"]), ("Avg API cost (USD)", f["cost_usd"], n["cost_usd"], sm["cost_reduction_pct"]),
            ("Task success", f["success_rate"], n["success_rate"], sm["success_rate_change_pct"])]
    for l, x, y, c in rows:
        md.append(f"| {l} | {x} | {y} | {'n/a' if c is None else f'{c:+.1f}%'} |")
    md += ["", f"Escalation rate (NeuroRoute): {n['escalation_rate']:.0%}. Verified/partial: fixed {f['verified_rate']:.0%}, NeuroRoute {n['verified_rate']:.0%}.",
           "", "Positive latency/token/cost change = NeuroRoute lower (better). Negative = NeuroRoute worse; reported as measured.", "", "## By category", "",
           "| Category | Quality F/N | Latency F/N (s) | Cost F/N (USD) |", "|---|---|---|---|"]
    for c, v in res["by_category"].items():
        md.append(f"| {c} | {v['fixed']['quality']}/{v['neuroroute']['quality']} | {v['fixed']['latency_s']}/{v['neuroroute']['latency_s']} | {v['fixed']['cost_usd']}/{v['neuroroute']['cost_usd']} |")
    open(base + ".md", "w", encoding="utf-8").write("\n".join(md) + "\n")
    print("\n".join(md))
    print(f"\nWrote {base}.json and .md")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="BALANCED", choices=["ECONOMY", "BALANCED", "QUALITY", "LOW_LATENCY"])
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--categories", nargs="*", default=None)
    asyncio.run(main(ap.parse_args()))
