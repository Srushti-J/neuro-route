"""FastAPI application. NOTE: written to spec but NOT executed in the build sandbox (fastapi not installable there).
Run `pytest` + the README smoke-test on your machine to verify."""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import uuid
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from .agents.workflows import Engine
from .config import Settings
from .core.budget import Budget
from .core.optimizer import Optimizer
from .evaluation.benchmark_runner import run_benchmark
from .providers.base import Attachment
from .providers.gemini import GeminiProvider
from .providers.mock import MockProvider
from .providers.ollama import OllamaProvider
from .providers.registry import default_registry
from .rag.retrieval import extract_text, make_retriever
from .tools.registry import ToolRegistry, WebSearchTool

S = Settings.from_env()
ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp", "image/gif", "audio/wav", "audio/x-wav", "audio/mpeg",
                "audio/mp3", "audio/ogg", "audio/flac", "audio/mp4", "audio/aac"}
STATE: dict = {"attachments": {}, "bench": None, "bench_progress": None, "tasks": {}, "bench_history": []}


class BudgetIn(BaseModel):
    max_tokens: int = Field(6000, ge=100, le=200_000)
    max_calls: int = Field(6, ge=1, le=20)
    max_seconds: float = Field(180, ge=5, le=900)
    max_cost_usd: float = Field(0.05, ge=0, le=50)


class InferenceIn(BaseModel):
    query: str = Field(..., min_length=1, max_length=8000)
    mode: Literal["ECONOMY", "BALANCED", "QUALITY", "LOW_LATENCY"] = "BALANCED"
    budget: BudgetIn | None = None
    wait: bool = True
    attachment_ids: list[str] = Field(default_factory=list, max_length=4)


class FeedbackIn(BaseModel):
    request_id: str
    score: Literal[-1, 1]


class BenchIn(BaseModel):
    mode: Literal["ECONOMY", "BALANCED", "QUALITY", "LOW_LATENCY"] = "BALANCED"
    trials: int = Field(1, ge=1, le=5)
    limit: int | None = Field(None, ge=1, le=100)
    categories: list[str] | None = None


def build_engine() -> Engine:
    reg = default_registry(S)
    if S.mock_mode:
        providers = {"ollama": MockProvider("ollama", {}), "gemini": MockProvider("gemini", {})}
    else:
        providers = {"ollama": OllamaProvider(S.ollama_base_url), "gemini": GeminiProvider(S.gemini_api_key, S.gemini_thinking_headroom)}
    return Engine(S, reg, providers, ToolRegistry(WebSearchTool(S.search_provider, S.search_api_key)),
                  make_retriever(), Optimizer(S.database_path, S.min_observations, S.adaptive_enabled))


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.engine = build_engine()
    app.state.health = await app.state.engine.refresh_health()
    yield


app = FastAPI(title="NeuroRoute", version="1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def err(_: Request, exc: Exception):
    return JSONResponse({"error": {"type": type(exc).__name__, "message": str(exc)}}, status_code=500)


def eng(request: Request) -> Engine:
    return request.app.state.engine


def _budget(b: BudgetIn | None) -> Budget:
    b = b or BudgetIn()
    return Budget(b.max_tokens, b.max_calls, b.max_seconds, b.max_cost_usd, S.max_escalations)


async def _start(request: Request, body: InferenceIn, fixed: bool):
    e = eng(request)
    rid = uuid.uuid4().hex[:12]
    e.events[rid] = []
    atts = []
    for aid in body.attachment_ids:
        if aid not in STATE["attachments"]:
            raise HTTPException(404, f"unknown attachment_id {aid}")
        atts.append(STATE["attachments"][aid])
    coro = e.run(body.query, body.mode, request_id=rid, budget=_budget(body.budget), fixed=fixed, attachments=atts)
    if body.wait:
        return await coro
    STATE["tasks"][rid] = asyncio.create_task(coro)
    return {"request_id": rid, "status": "running"}


@app.post("/api/inference")
async def inference(request: Request, body: InferenceIn):
    return await _start(request, body, False)


@app.post("/api/inference/fixed")
async def inference_fixed(request: Request, body: InferenceIn):
    return await _start(request, body, True)


@app.get("/api/execution/{request_id}")
async def execution(request: Request, request_id: str):
    e = eng(request)
    if request_id in e.results:
        return {"status": "completed", **e.results[request_id]}
    if request_id in e.events:
        return {"status": "running", "request_id": request_id, "events": e.events[request_id]}
    raise HTTPException(404, "unknown request_id")


@app.get("/api/execution/{request_id}/events")
async def events(request: Request, request_id: str, after: int = 0):
    """SSE. Replays stored events after `after` (for reconnects), then follows live until completion."""
    e = eng(request)
    if request_id not in e.events:
        raise HTTPException(404, "unknown request_id")

    async def gen():
        cursor = after
        while True:
            evs = e.events[request_id]
            while cursor < len(evs):
                ev = evs[cursor]
                cursor += 1
                yield f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {json.dumps(ev)}\n\n"
                if ev["type"] in ("execution_completed", "execution_failed"):
                    return
            if await request.is_disconnected():
                return
            await asyncio.sleep(0.05)   # poll the in-memory event log (real events only)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/api/models")
async def models(request: Request):
    return [m.to_dict() for m in eng(request).registry.models.values()]


@app.get("/api/models/health")
async def models_health(request: Request):
    e = eng(request)
    h = await e.refresh_health()
    return {"providers": h, "models": {k: {"available": m.available, "reason": m.unavailable_reason}
                                       for k, m in e.registry.models.items()},
            "search": {"available": e.tools.search_available}}


class PrefIn(BaseModel):
    preferred: bool


@app.post("/api/models/{key}/preference")
async def model_pref(request: Request, key: str, body: PrefIn):
    e = eng(request)
    if key not in e.registry.models:
        raise HTTPException(404, "unknown model")
    e.registry.models[key].preferred = body.preferred
    return e.registry.models[key].to_dict()


@app.get("/api/routing/history")
async def routing_history(request: Request, limit: int = 50):
    rs = list(eng(request).results.values())[-limit:]
    return [{"request_id": r["request_id"], "question": r["question"][:120], "pipeline": r["pipeline"], "mode": r["mode"],
             "complexity": r["complexity"], "risk": r["risk"], "route": r["route"],
             "confidence": (r["confidence"] or {}).get("score"), "latency_s": r["latency_s"],
             "escalations": r["escalations"], "termination_reason": r["termination_reason"],
             "created_at": r.get("created_at"), "success": r["success"], "models_used": r["models_used"],
             "tokens": r["budget"]["total_tokens"], "cost_usd": r["budget"]["api_cost_usd"]} for r in reversed(rs)]


@app.post("/api/feedback")
async def feedback(request: Request, body: FeedbackIn):
    if not eng(request).optimizer.add_feedback(body.request_id, body.score):
        raise HTTPException(404, "no recorded observation for that request_id")
    return {"ok": True}


@app.post("/api/attachments/upload")
async def upload_attachment(file: UploadFile = File(...)):
    """Image/audio input for multimodal requests (kept in memory only, never written to disk)."""
    mime = (file.content_type or "").lower()
    if mime not in ALLOWED_MIME:
        raise HTTPException(415, f"unsupported media type '{mime}'. Allowed: PNG/JPEG/WEBP/GIF images, WAV/MP3/OGG/FLAC/AAC audio")
    data = await file.read()
    if len(data) > S.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"file exceeds {S.max_upload_mb} MB")
    if not data:
        raise HTTPException(422, "empty file")
    if len(STATE["attachments"]) >= 50:
        STATE["attachments"].pop(next(iter(STATE["attachments"])))
    aid = uuid.uuid4().hex[:12]
    att = Attachment(mime, data, os.path.basename(file.filename or "upload"))
    STATE["attachments"][aid] = att
    return {"attachment_id": aid, "kind": att.kind, "name": att.name, "bytes": len(data)}


@app.post("/api/documents/upload")
async def upload(request: Request, file: UploadFile = File(...)):
    data = await file.read()
    if len(data) > S.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"file exceeds {S.max_upload_mb} MB")
    try:
        text = extract_text(file.filename or "", data)
    except ValueError as ex:
        raise HTTPException(415, str(ex))
    if not text.strip():
        raise HTTPException(422, "no extractable text (scanned PDFs need OCR, which is not implemented)")
    name = os.path.basename(file.filename or "upload")
    n = eng(request).retriever.add_document(name, text)
    return {"document": name, "chunks": n, "characters": len(text), "retriever": eng(request).retriever.kind}


@app.get("/api/documents")
async def documents(request: Request):
    r = eng(request).retriever
    return {"retriever": r.kind, "documents": [{"name": k, "chunks": v} for k, v in r.documents().items()]}


@app.get("/api/analytics/overview")
async def overview(request: Request):
    rs = [r for r in eng(request).results.values() if r["pipeline"] == "neuroroute"]
    if not rs:
        return {"empty": True, "message": "No executions yet — run a request in the Playground."}
    n = len(rs)
    by = lambda f: {k: sum(1 for r in rs if f(r) == k) for k in {f(r) for r in rs}}
    models_used = {}
    for r in rs:
        for m in r["models_used"]:
            models_used[m] = models_used.get(m, 0) + 1
    tools = {}
    for r in rs:
        for t in r["tools"]:
            tools[t["tool"]] = tools.get(t["tool"], 0) + 1
    confs = [r["confidence"]["score"] for r in rs if r["confidence"]]
    return {"empty": False, "total_requests": n,
            "avg_latency_s": round(sum(r["latency_s"] for r in rs) / n, 3),
            "avg_confidence": round(sum(confs) / len(confs), 3) if confs else None,
            "total_tokens": sum(r["budget"]["total_tokens"] for r in rs),
            "total_cost_usd": round(sum(r["budget"]["api_cost_usd"] for r in rs), 6),
            "success_rate": round(sum(r["success"] for r in rs) / n, 3),
            "escalation_rate": round(sum(1 for r in rs if any(e["type"] == "escalation" for e in r["escalations"])) / n, 3),
            "fallback_rate": round(sum(1 for r in rs if any(e["type"] == "fallback" for e in r["escalations"])) / n, 3),
            "verification_rate": round(sum(1 for r in rs if (r["confidence"] or {}).get("status") in ("VERIFIED", "PARTIALLY_VERIFIED")) / n, 3),
            "by_complexity": by(lambda r: r["complexity"]["category"]), "model_usage": models_used, "tool_usage": tools,
            "routing_distribution": by(lambda r: r["route"]["pathway"] if r["route"] else "failed"),
            "series": [{"request_id": r["request_id"], "created_at": r.get("created_at"), "latency_s": r["latency_s"], "tokens": r["budget"]["total_tokens"],
                        "cost_usd": r["budget"]["api_cost_usd"], "escalated": any(e["type"] == "escalation" for e in r["escalations"])} for r in rs]}


@app.get("/api/analytics/performance")
async def performance(request: Request):
    e = eng(request)
    return {"models": {k: {"avg_latency_ms": m.avg_latency_ms, "calls": m.calls, "failures": m.failures,
                           "reliability": m.reliability} for k, m in e.registry.models.items()}}


@app.post("/api/benchmark/run")
async def bench_run(request: Request, body: BenchIn):
    if STATE["bench_progress"] and STATE["bench_progress"].get("running"):
        raise HTTPException(409, "a benchmark is already running")
    e = eng(request)
    STATE["bench_progress"] = {"running": True, "done": 0, "total": 0}

    def prog(p):
        STATE["bench_progress"] = {"running": True, **p}

    async def job():
        try:
            STATE["bench"] = await run_benchmark(e, mode=body.mode, trials=body.trials, limit=body.limit,
                                                 categories=body.categories, progress=prog)
            import time as _t
            STATE["bench_history"].append({"ts": _t.time(), "mode": body.mode, "trials": body.trials,
                                           "queries": STATE["bench"]["queries"], "mock_mode": S.mock_mode,
                                           "fixed": STATE["bench"]["fixed"], "neuroroute": STATE["bench"]["neuroroute"],
                                           "summary": STATE["bench"]["summary"]})
        except Exception as ex:
            STATE["bench"] = {"error": str(ex)}
        finally:
            STATE["bench_progress"] = {**STATE["bench_progress"], "running": False}
    STATE["tasks"]["bench"] = asyncio.create_task(job())
    return {"status": "started"}


@app.get("/api/benchmark/results")
async def bench_results():
    return {"progress": STATE["bench_progress"], "results": STATE["bench"], "history": STATE["bench_history"],
            "mock_mode": S.mock_mode}


@app.get("/api/optimization/status")
async def opt_status(request: Request):
    return eng(request).optimizer.status()


@app.post("/api/optimization/enable")
async def opt_enable(request: Request):
    eng(request).optimizer.enabled = True
    return {"enabled": True}


@app.post("/api/optimization/disable")
async def opt_disable(request: Request):
    eng(request).optimizer.enabled = False
    return {"enabled": False}


@app.get("/api/health")
async def health(request: Request):
    e = eng(request)
    return {"status": "ok", "mock_mode": S.mock_mode,
            "providers": {k: {"available": m.available, "reason": m.unavailable_reason} for k, m in e.registry.models.items()},
            "search_configured": e.tools.search_available, "retriever": e.retriever.kind}
