"""Execution engine: runs the dynamic pipeline and emits real events.

`agents/graph.py` exposes the same node functions as a LangGraph StateGraph; this module is the
tested reference implementation (LangGraph is not installable in the build sandbox).
"""
from __future__ import annotations

import asyncio
import re
import time
import uuid
from typing import Awaitable, Callable

from ..config import Settings
from ..core import analyzer, confidence as conf_mod, escalation
from ..core.budget import Budget, compute_cost
from ..core.complexity import estimate_complexity
from ..core.planner import ExecGraph, GraphNode, plan_graph
from ..core.risk import assess_risk
from ..core.router import MAX_TOKENS_BY_COMPLEXITY, route
from ..providers.base import Attachment, GenResult, Provider, ProviderError
from ..providers.registry import ModelRegistry
from ..rag.retrieval import LexicalRetriever
from ..tools.registry import ToolRegistry

EventCb = Callable[[dict], Awaitable[None] | None]

SYSTEM = "You are a precise, concise assistant. If you are unsure, say so explicitly instead of guessing."
CITE_SYS = SYSTEM + " Answer ONLY from the numbered context passages and cite them like [1], [2]. If the context is insufficient, say so."
VERIFY_SYS = ("You are an independent verifier. Judge whether the ANSWER correctly and completely addresses the QUESTION"
              " (and is consistent with any CONTEXT). Reply ONLY with JSON: "
              '{"verdict":"agree|partial|disagree","issues":["..."]}')


class Engine:
    def __init__(self, settings: Settings, registry: ModelRegistry, providers: dict[str, Provider],
                 tools: ToolRegistry, retriever: LexicalRetriever, optimizer=None):
        self.s, self.registry, self.providers = settings, registry, providers
        self.tools, self.retriever, self.optimizer = tools, retriever, optimizer
        self.sem = asyncio.Semaphore(4)       # global concurrency limit
        self.events: dict[str, list[dict]] = {}
        self.results: dict[str, dict] = {}

    # ---- health ----
    async def refresh_health(self) -> dict:
        out = {}
        for name, p in self.providers.items():
            h = await p.health()
            out[name] = h
            for m in self.registry.models.values():
                if m.provider != name:
                    continue
                if not h["ok"]:
                    self.registry.mark_unavailable(m.key, h["error"] or "unhealthy")
                elif name == "ollama" and h["models"] and not any(x.split(":")[0] == m.model_id.split(":")[0] and
                                                                  (":" not in m.model_id or x == m.model_id) for x in h["models"]):
                    self.registry.mark_unavailable(m.key, f"not installed (run: ollama pull {m.model_id})")
                else:
                    self.registry.mark_available(m.key)
        return out

    def label(self, key: str | None) -> str:
        if not key:
            return "none"
        m = self.registry.get(key)
        return f"{m.provider}/{m.model_id}"

    # ---- model call with budget + health bookkeeping ----
    async def _call(self, key: str, prompt: str, system: str, max_tokens: int, budget: Budget,
                    attachments: list[Attachment] | None = None) -> GenResult:
        halt = budget.exhausted()
        if halt:
            raise ProviderError("budget", halt, "budget")
        spec = self.registry.get(key)
        provider = self.providers[spec.provider]
        per_call = self.s.gemini_timeout_s if spec.provider == "gemini" else self.s.request_timeout_s
        timeout = min(per_call, max(1.0, budget.max_seconds - budget.elapsed_s))
        max_tokens = max(32, min(max_tokens, budget.remaining_tokens or 32))
        t0 = time.perf_counter()
        try:
            async with self.sem:
                r = await provider.generate(spec.model_id, prompt, system, max_tokens, timeout, attachments)
        except ProviderError as e:
            self.registry.record_call(key, (time.perf_counter() - t0) * 1000, False)
            if e.kind in ("unavailable", "missing_model", "auth"):
                self.registry.mark_unavailable(key, e.message)
            raise
        self.registry.record_call(key, r.latency_ms, True)
        budget.charge_model(r.input_tokens, r.output_tokens, r.latency_ms,
                            compute_cost(spec.price_in, spec.price_out, r.input_tokens, r.output_tokens),
                            r.tokens_estimated)
        return r

    async def run(self, question: str, mode: str = "BALANCED", *, request_id: str | None = None,
                  budget: Budget | None = None, fixed: bool = False, fixed_model: str = "gemini",
                  on_event: EventCb | None = None, attachments: list[Attachment] | None = None) -> dict:
        rid = request_id or uuid.uuid4().hex[:12]
        evs: list[dict] = self.events.setdefault(rid, [])
        t_start = time.monotonic()

        async def emit(type_: str, node: str | None = None, **data):
            ev = {"seq": len(evs) + 1, "ts": time.time(), "type": type_, "node": node, "data": data}
            evs.append(ev)
            if on_event:
                r = on_event(ev)
                if asyncio.iscoroutine(r):
                    await r

        budget = budget or Budget(self.s.max_tokens, self.s.max_model_calls, self.s.max_seconds,
                                  self.s.max_cost_usd, self.s.max_escalations)
        attachments = attachments or []
        modalities = sorted({a.kind for a in attachments if a.kind in ("image", "audio")})
        await emit("request_accepted", None, question=question, mode=mode, pipeline="fixed" if fixed else "neuroroute",
                   modalities=modalities)

        # ---- analysis ----
        await emit("complexity_analysis_started", "complexity")
        docs = self.retriever.documents()
        # Retrieval is only "useful" if the query explicitly refers to a document OR actually matches indexed content.
        probe = self.retriever.search(question, k=1) if docs else []
        doc_relevant = bool(docs) and (bool(analyzer.DOC_RE.search(question) or analyzer.DOC_HINT_RE.search(question))
                                       or (bool(probe) and probe[0].score >= 0.55))
        a = analyzer.analyze(question, documents_available=doc_relevant, modalities=set(modalities))
        modal_caps = {"vision" if m == "image" else m for m in modalities}   # capability names
        cx = estimate_complexity(a, self.s.complexity_low_max, self.s.complexity_medium_max)
        risk = assess_risk(question)
        await emit("complexity_analysis_completed", "complexity", score=cx.score, complexity=cx.category,
                   risk=risk.level, category=a.category, explanation=cx.explanation)

        # ---- routing ----
        try:
            fm = None
            if fixed:
                cand = self.registry.get(fixed_model)
                capable = [m for m in self.registry.available() if modal_caps <= m.capabilities]
                fm = fixed_model if (cand.available and modal_caps <= cand.capabilities) else (
                    max(capable, key=lambda m: m.quality["reasoning"]).key if capable else None)
            plan = route(a, cx, risk, mode, self.registry, budget, search_available=self.tools.search_available,
                         documents_available=doc_relevant,
                         advisor=self.optimizer if (self.optimizer and self.optimizer.enabled and not fixed) else None,
                         force_model=fm)
        except Exception as e:
            await emit("execution_failed", "route", error=str(e))
            res = self._failure(rid, question, mode, a, cx, risk, str(e), budget, fixed)
            self.results[rid] = res
            return res
        if fixed:
            plan.verify, plan.verifier = False, None
            plan.reasons.append("Fixed pipeline: no verification stage, no escalation, no adaptive routing.")

        graph = plan_graph(plan, self.label, modalities)
        ctx_key = {"category": a.category, "complexity": cx.category, "risk": risk.level, "mode": mode}
        await emit("route_selected", "route", plan=plan.to_dict(), graph=graph.to_dict())

        # ---- parallel pre-processing: retrieval + tools ----
        hits, tool_results = [], []

        async def do_retrieval():
            graph.start("retrieval")
            await emit("retrieval_started", "retrieval")
            t0 = time.perf_counter()
            h = self.retriever.search(question, k=4)
            budget.retrieval_ms += (time.perf_counter() - t0) * 1000
            graph.finish("retrieval", "COMPLETED", f"{len(h)} passages")
            await emit("retrieval_completed", "retrieval", passages=len(h),
                       scores=[x.score for x in h])
            return h

        async def do_tool(name):
            nid = f"tool_{name}"
            graph.start(nid)
            arg = a.math_expression if name == "calculator" else question
            r = await self.tools.run(name, arg or "")
            budget.tool_ms += r.duration_ms
            graph.finish(nid, "COMPLETED" if r.success else "FAILED", r.output[:80] or r.error[:80])
            await emit("tool_executed", nid, **r.to_dict())
            return r

        jobs = []
        if plan.use_retrieval:
            jobs.append(do_retrieval())
        jobs += [do_tool(t) for t in plan.tools]
        if jobs:
            outs = await asyncio.gather(*jobs)
            for o in outs:
                (hits.__iadd__(o) if isinstance(o, list) else tool_results.append(o))

        search_unavailable = any(t.tool == "web_search" and not t.success for t in tool_results)
        calc_values = [t.data["value"] for t in tool_results if t.tool == "calculator" and t.success]
        prompt, system = self._build_prompt(question, a, hits, tool_results, search_unavailable)

        # ---- generate → validate → verify → confidence loop with escalation ----
        attempts, escalations, tried = [], [], []
        model = plan.primary
        n = 1
        final_text, final_conf, termination = "", None, ""
        prev_node = "generate_1"
        while True:
            gid = f"generate_{n}"
            if n > 1 and gid not in graph.nodes:
                graph.add(GraphNode(gid, self.label(model), "model"), [f"escalation_{n-1}"])
            graph.start(gid, self.label(model))
            await emit("model_execution_started", gid, provider=self.registry.get(model).provider,
                       model=self.registry.get(model).model_id)
            try:
                gen = await self._call(model, prompt, system, plan.max_output_tokens, budget,
                                       attachments if modal_caps <= self.registry.get(model).capabilities else None)
            except ProviderError as e:
                graph.finish(gid, "FAILED", e.message)
                await emit("model_execution_failed", gid, error=e.message, kind=e.kind)
                attempts.append({"node": gid, "model": model, "ok": False, "error": e.message})
                tried.append(model)
                if e.kind == "budget":
                    termination = f"budget: {e.message}"
                    break
                alt = [m for m in self.registry.available() if m.key not in tried
                       and ("code" in m.capabilities or plan.task_kind != "code") and modal_caps <= m.capabilities]
                if alt and budget.retries < budget.max_retries:
                    budget.retries += 1
                    model = max(alt, key=lambda m: m.quality[plan.task_kind]).key
                    graph.add(GraphNode(f"escalation_{n}", f"Fallback → {self.label(model)}", "escalation", "COMPLETED",
                                        f"{e.message}"), [gid])
                    await emit("fallback_triggered", f"escalation_{n}", failed=tried[-1], next=model, reason=e.message)
                    escalations.append({"type": "fallback", "from": tried[-1], "to": model, "reason": e.message})
                    n += 1
                    continue
                termination = f"model failure with no fallback: {e.message}"
                break
            tried.append(model)
            graph.finish(gid, "COMPLETED", f"{gen.output_tokens} tokens", tokens=gen.output_tokens)
            await emit("model_execution_completed", gid, provider=gen.provider, model=gen.model,
                       input_tokens=gen.input_tokens, output_tokens=gen.output_tokens,
                       latency_ms=round(gen.latency_ms, 1), tokens_estimated=gen.tokens_estimated)
            attempts.append({"node": gid, "model": model, "provider": gen.provider, "model_id": gen.model, "ok": True,
                             "input_tokens": gen.input_tokens, "output_tokens": gen.output_tokens,
                             "latency_ms": round(gen.latency_ms, 1), "tokens_estimated": gen.tokens_estimated})
            text = gen.text
            last = gid
            suffix = "" if n == 1 else f"_{n}"

            if plan.task_kind == "code":
                vid = "validate" if n == 1 else f"validate_{n}"
                if vid not in graph.nodes:
                    graph.add(GraphNode(vid, "Code Validator (static)", "validate"), [last])
                graph.start(vid)
                sc, bad = conf_mod.check_code(text)
                graph.finish(vid, "COMPLETED" if not bad else "FAILED", "; ".join(bad) or "syntax ok")
                await emit("validation_completed", vid, ok=not bad, issues=bad)
                last = vid

            verdict, vissues = None, []
            if plan.verify and plan.verifier:
                vnode = "verify" if n == 1 else f"verify_{n}"
                if vnode not in graph.nodes:
                    graph.add(GraphNode(vnode, f"Verifier: {self.label(plan.verifier)}", "verify"), [last])
                vkey = plan.verifier if plan.verifier != model else next(
                    (m.key for m in self.registry.available() if m.key != model and modal_caps <= m.capabilities), None)
                if vkey and not budget.exhausted():
                    graph.start(vnode)
                    await emit("verification_started", vnode, verifier=vkey)
                    try:
                        ctxtxt = "\n".join(f"[{i+1}] {h.chunk.text[:300]}" for i, h in enumerate(hits))
                        vr = await self._call(vkey, f"QUESTION:\n{question}\n\nCONTEXT:\n{ctxtxt or '(none)'}\n\nANSWER:\n{text[:3000]}",
                                              VERIFY_SYS, 200, budget, attachments or None)
                        verdict, vissues = conf_mod.parse_verdict(vr.text)
                        graph.finish(vnode, "COMPLETED", f"verdict: {verdict}")
                        attempts.append({"node": vnode, "model": vkey, "provider": vr.provider, "model_id": vr.model,
                                         "ok": True, "role": "verifier", "input_tokens": vr.input_tokens,
                                         "output_tokens": vr.output_tokens, "latency_ms": round(vr.latency_ms, 1),
                                         "tokens_estimated": vr.tokens_estimated})
                        await emit("verification_completed", vnode, verdict=verdict, issues=vissues)
                    except ProviderError as e:
                        graph.finish(vnode, "FAILED", e.message)
                        await emit("verification_failed", vnode, error=e.message)
                        vissues = [f"Verifier unavailable: {e.message}"]
                else:
                    if vnode in graph.nodes:
                        graph.skip(vnode, "budget exhausted or no verifier available")
                    vissues = ["Verification skipped (budget/availability)."]
                last = vnode if vnode in graph.nodes else last

            cid = f"confidence_{n}"
            if cid not in graph.nodes:
                graph.add(GraphNode(cid, "Confidence Engine", "confidence"), [last])
            graph.start(cid)
            conf = conf_mod.evaluate(
                question, text, category=a.category if a.category in ("code", "math") else "other",
                expected_tokens=cx.estimated_tokens,
                retrieved_scores=[h.score for h in hits] if plan.use_retrieval else None,
                cited=bool(re.search(r"\[\d+\]", text)), tool_values=calc_values or None,
                verifier_verdict=verdict, verifier_issues=vissues, search_unavailable=search_unavailable,
                accept=self.s.accept_threshold, uncertain=self.s.uncertain_threshold,
                multimodal=bool(a.has_image or a.has_audio),
                truncated=(gen.finish_reason in ("MAX_TOKENS", "length") if gen.finish_reason is not None
                           else gen.output_tokens >= plan.max_output_tokens * 0.98))
            graph.finish(cid, "COMPLETED", f"{conf.score:.2f} {conf.status}", score=conf.score)
            await emit("confidence_evaluated", cid, **conf.to_dict())
            final_text, final_conf = text, conf

            if fixed:
                termination = "fixed pipeline: single pass"
                break
            dec = escalation.decide(conf, tried=tried, task_kind=plan.task_kind, registry=self.registry,
                                    budget=budget, escalations_done=len([e for e in escalations if e["type"] == "escalation"]),
                                    max_escalations=self.s.max_escalations, accept=self.s.accept_threshold,
                                    required=modal_caps)
            if dec.action == "accept":
                termination = f"accepted: {dec.reason}"
                break
            if dec.action == "terminate_uncertain":
                termination = f"terminated with uncertainty: {dec.reason}"
                break
            eid = f"escalation_{n}"
            graph.add(GraphNode(eid, f"Escalate → {self.label(dec.next_model)}", "escalation", "COMPLETED", dec.reason), [cid])
            await emit("escalation_triggered", eid, reason=dec.reason, from_model=model, to_model=dec.next_model,
                       confidence=conf.score)
            escalations.append({"type": "escalation", "from": model, "to": dec.next_model, "reason": dec.reason,
                                "confidence": conf.score})
            model = dec.next_model
            n += 1

        # ---- finalize ----
        success = final_conf is not None and final_conf.status != "FAILED" and final_conf.score >= self.s.uncertain_threshold
        answer = final_text
        if not final_text:
            answer = f"No answer could be produced. Reason: {termination}"
        elif final_conf and final_conf.score < self.s.accept_threshold and not fixed:
            answer += ("\n\n⚠ **Uncertainty notice:** NeuroRoute could not reach sufficient confidence "
                       f"({final_conf.score:.2f}). Issues: " + ("; ".join(final_conf.issues[:3]) or "low heuristic score") +
                       ". Treat this answer as unverified.")
        if search_unavailable:
            answer += "\n\nℹ Live web search is not configured, so current information could not be verified."
        graph.add(GraphNode("final", "Final Answer", "final"), [f"confidence_{n}" if f"confidence_{n}" in graph.nodes else "route"])
        graph.finish("final", "COMPLETED" if final_text else "FAILED", termination)

        used = [x for x in attempts if x.get("ok")]
        result = {
            "request_id": rid, "question": question, "pipeline": "fixed" if fixed else "neuroroute", "mode": mode,
            "answer": answer, "success": success, "accepted": termination.startswith("accepted"),
            "analysis": {"category": a.category, "modality": a.modality, "has_image": a.has_image, "has_audio": a.has_audio, "needs_freshness": a.needs_freshness,
                         "needs_math": a.needs_math, "has_document": a.has_document, "subtasks": a.subtasks,
                         "output_format": a.output_format, "intent": a.intent, "signals": a.signals},
            "complexity": {"score": cx.score, "category": cx.category, "explanation": cx.explanation,
                           "estimated_tokens": cx.estimated_tokens, "strategy": cx.strategy, "factors": cx.factors},
            "risk": {"level": risk.level, "domains": risk.domains, "explanation": risk.explanation},
            "route": plan.to_dict(), "graph": graph.to_dict(),
            "model_calls": attempts, "models_used": [f"{x['provider']}/{x['model_id']}" for x in used],
            "tools": [t.to_dict() for t in tool_results],
            "retrieval": [{"doc": h.chunk.doc, "chunk": h.chunk.index, "score": h.score, "text": h.chunk.text[:400]} for h in hits],
            "confidence": final_conf.to_dict() if final_conf else None,
            "escalations": escalations, "termination_reason": termination,
            "budget": budget.snapshot(), "latency_s": round(time.monotonic() - t_start, 3),
            "created_at": time.time(),
        }
        self.results[rid] = result
        if self.optimizer and not fixed and final_conf:
            self.optimizer.record(rid, ctx_key, tried[-1] if tried else plan.primary, plan.pathway, success,
                                  final_conf.status, result["latency_s"], budget.cost_usd,
                                  adaptive=bool(plan.optimizer_note and "overrode" in " ".join(plan.reasons)))
        await emit("execution_completed", "final", success=success, termination=termination,
                   latency_s=result["latency_s"], budget=result["budget"])
        return result

    def _failure(self, rid, q, mode, a, cx, risk, err, budget, fixed):
        return {"request_id": rid, "question": q, "pipeline": "fixed" if fixed else "neuroroute", "mode": mode,
                "answer": f"Request failed: {err}", "success": False,
                "complexity": {"score": cx.score, "category": cx.category, "explanation": cx.explanation},
                "risk": {"level": risk.level, "domains": risk.domains, "explanation": risk.explanation},
                "route": None, "graph": {"nodes": [], "edges": []}, "model_calls": [], "models_used": [], "tools": [],
                "retrieval": [], "confidence": None, "escalations": [], "termination_reason": f"failed: {err}",
                "budget": budget.snapshot(), "latency_s": 0.0, "created_at": time.time()}

    def _build_prompt(self, q, a, hits, tool_results, search_unavailable) -> tuple[str, str]:
        parts, system = [], SYSTEM
        if hits:
            system = CITE_SYS
            parts.append("CONTEXT:\n" + "\n".join(f"[{i+1}] ({h.chunk.doc}) {h.chunk.text}" for i, h in enumerate(hits)))
        for t in tool_results:
            if t.success:
                parts.append(f"TOOL RESULT ({t.tool}): {t.output}\nUse this exact computed value.")
            elif t.tool == "web_search":
                parts.append("NOTE: live web search is unavailable. State clearly that current information cannot be verified; "
                             "answer only from general knowledge and mark it as possibly outdated.")
        if a.has_image or a.has_audio:
            kinds = " and ".join(k for k, f in (("image(s)", a.has_image), ("audio clip(s)", a.has_audio)) if f)
            parts.append(f"The user attached {kinds}; base your answer on the attached media.")
        if a.category == "code":
            parts.append("Provide the code in a fenced ```python block, then a brief explanation.")
        parts.append(f"QUESTION: {q}")
        return "\n\n".join(parts), system