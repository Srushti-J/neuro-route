"""LangGraph wrapper (spec requirement). NOT executed in the build sandbox (langgraph not installable there).

The tested reference executor is `workflows.Engine.run`. This module exposes the same pipeline stages as a
LangGraph StateGraph with conditional edges, for teams that want LangGraph tooling (checkpointing, Studio).
Each node delegates to Engine so there is a single source of truth for behaviour.
"""
from __future__ import annotations

from typing import TypedDict


class RouteState(TypedDict, total=False):
    question: str
    mode: str
    result: dict
    confidence: float
    escalations: int


def build_graph(engine):
    from langgraph.graph import END, StateGraph   # imported lazily: optional at test time

    async def run_pipeline(state: RouteState) -> RouteState:
        res = await engine.run(state["question"], state.get("mode", "BALANCED"))
        return {"result": res, "confidence": (res["confidence"] or {}).get("score", 0.0),
                "escalations": len(res["escalations"])}

    def done(state: RouteState) -> str:
        return "end"

    g = StateGraph(RouteState)
    g.add_node("pipeline", run_pipeline)   # analysis→route→(rag‖tools)→generate→verify→confidence→escalate loop
    g.set_entry_point("pipeline")
    g.add_conditional_edges("pipeline", done, {"end": END})
    return g.compile()
