"""Module: fixed vs NeuroRoute benchmark. Same queries, same budgets, same objective evaluator."""
from __future__ import annotations

import re
import statistics
from typing import Awaitable, Callable

from ..core.budget import Budget
from ..core.confidence import check_code
from .datasets import BENCH_DOC, BENCH_DOC_NAME, BENCHMARK


def score_answer(item: dict, answer: str) -> float:
    musts = item["must"]
    hit = sum(1 for m in musts if re.search(m, answer, re.I))
    q = hit / len(musts)
    if item.get("code"):
        s, bad = check_code(answer)
        q = q * (1.0 if not bad and s else 0.0)
    return round(q, 3)


def pct_change(fixed: float, new: float) -> float | None:
    """Positive = NeuroRoute improved on the metric where lower is better (latency/tokens/cost)."""
    return None if not fixed else round((fixed - new) / fixed * 100, 1)


def pct_gain(fixed: float, new: float) -> float | None:
    """Positive = NeuroRoute is higher (quality / success)."""
    return None if not fixed else round((new - fixed) / fixed * 100, 1)


def _agg(rows: list[dict]) -> dict:
    if not rows:
        return {}
    m = lambda k: statistics.fmean(r[k] for r in rows)
    return {"n": len(rows), "quality": round(m("quality"), 3), "latency_s": round(m("latency_s"), 3),
            "tokens": round(m("tokens"), 1), "cost_usd": round(m("cost_usd"), 6),
            "success_rate": round(sum(r["success"] for r in rows) / len(rows), 3),
            "escalation_rate": round(sum(1 for r in rows if r["escalated"]) / len(rows), 3),
            "verified_rate": round(sum(1 for r in rows if r["verification"] in ("VERIFIED", "PARTIALLY_VERIFIED")) / len(rows), 3)}


async def run_benchmark(engine, *, mode: str = "BALANCED", trials: int = 1, limit: int | None = None,
                        categories: list[str] | None = None, fixed_model: str = "gemini",
                        progress: Callable[[dict], Awaitable[None] | None] | None = None) -> dict:
    items = [i for i in BENCHMARK if not categories or i["category"] in categories][: limit or None]
    # Isolated retriever so the benchmark never touches the user's documents.
    from ..rag.retrieval import LexicalRetriever
    saved, engine.retriever = engine.retriever, LexicalRetriever()
    engine.retriever.add_document(BENCH_DOC_NAME, BENCH_DOC)
    opt, engine.optimizer = engine.optimizer, None   # benchmark must not pollute adaptive learning
    rows: list[dict] = []
    total = len(items) * trials * 2
    done = 0
    try:
        for item in items:
            for t in range(trials):
                for pipeline in ("fixed", "neuroroute"):
                    b = Budget(engine.s.max_tokens, engine.s.max_model_calls, engine.s.max_seconds,
                               engine.s.max_cost_usd, engine.s.max_escalations)
                    res = await engine.run(item["query"], mode, budget=b, fixed=(pipeline == "fixed"), fixed_model=fixed_model)
                    q = score_answer(item, res["answer"]) if res["model_calls"] else 0.0
                    bud = res["budget"]
                    rows.append({"id": item["id"], "category": item["category"], "trial": t, "pipeline": pipeline,
                                 "quality": q, "latency_s": res["latency_s"], "tokens": bud["total_tokens"],
                                 "tokens_estimated": bud["tokens_estimated"], "cost_usd": bud["api_cost_usd"],
                                 "success": q >= 0.99 and res["success"], "escalated": bool(res["escalations"]),
                                 "verification": (res["confidence"] or {}).get("status", "FAILED"),
                                 "models": res["models_used"], "confidence": (res["confidence"] or {}).get("score"),
                                 "request_id": res["request_id"]})
                    done += 1
                    if progress:
                        r = progress({"done": done, "total": total, "id": item["id"], "pipeline": pipeline})
                        if hasattr(r, "__await__"):
                            await r
    finally:
        engine.retriever, engine.optimizer = saved, opt

    fixed = [r for r in rows if r["pipeline"] == "fixed"]
    neuro = [r for r in rows if r["pipeline"] == "neuroroute"]
    fa, na = _agg(fixed), _agg(neuro)
    cats = sorted({r["category"] for r in rows})
    by_cat = {c: {"fixed": _agg([r for r in fixed if r["category"] == c]),
                  "neuroroute": _agg([r for r in neuro if r["category"] == c])} for c in cats}
    summary = {}
    if fa and na:
        summary = {"latency_reduction_pct": pct_change(fa["latency_s"], na["latency_s"]),
                   "token_reduction_pct": pct_change(fa["tokens"], na["tokens"]),
                   "cost_reduction_pct": pct_change(fa["cost_usd"], na["cost_usd"]),
                   "quality_change_pct": pct_gain(fa["quality"], na["quality"]),
                   "success_rate_change_pct": pct_gain(fa["success_rate"], na["success_rate"]),
                   "note": "Negative latency/token/cost reduction means NeuroRoute was worse on that metric."}
    return {"mode": mode, "trials": trials, "queries": len(items), "fixed_model": fixed_model,
            "fixed": fa, "neuroroute": na, "summary": summary, "by_category": by_cat, "rows": rows,
            "token_note": "Token counts are provider-reported where available; rows flag estimated counts."}
