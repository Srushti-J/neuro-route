"""Module 4: execution graph. Planned from the RoutePlan, then mutated by real execution events."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

STATUSES = ("PENDING", "RUNNING", "COMPLETED", "FAILED", "SKIPPED")


@dataclass
class GraphNode:
    id: str
    component: str
    kind: str                      # input|complexity|route|retrieval|tool|model|validate|verify|confidence|escalation|final
    status: str = "PENDING"
    detail: str = ""
    started: float | None = None
    duration_ms: float | None = None
    meta: dict = field(default_factory=dict)


class ExecGraph:
    def __init__(self) -> None:
        self.nodes: dict[str, GraphNode] = {}
        self.edges: list[tuple[str, str]] = []

    def add(self, node: GraphNode, after: list[str] | None = None) -> GraphNode:
        self.nodes[node.id] = node
        for p in after or []:
            self.edges.append((p, node.id))
        return node

    def start(self, nid: str, detail: str = "") -> None:
        n = self.nodes[nid]
        n.status, n.started = "RUNNING", time.monotonic()
        if detail:
            n.detail = detail

    def finish(self, nid: str, status: str = "COMPLETED", detail: str = "", **meta) -> None:
        n = self.nodes[nid]
        n.status = status
        if n.started is not None:
            n.duration_ms = round((time.monotonic() - n.started) * 1000, 1)
        if detail:
            n.detail = detail
        n.meta.update(meta)

    def skip(self, nid: str, why: str) -> None:
        self.nodes[nid].status, self.nodes[nid].detail = "SKIPPED", why

    def to_dict(self) -> dict:
        return {"nodes": [{"id": n.id, "component": n.component, "kind": n.kind, "status": n.status,
                           "detail": n.detail, "duration_ms": n.duration_ms, "meta": n.meta}
                          for n in self.nodes.values()],
                "edges": [list(e) for e in self.edges]}


def plan_graph(route, model_label, modalities: list[str] | None = None) -> ExecGraph:
    """Build the *planned* graph from the route decision. `model_label(key)` -> 'provider/model'."""
    g = ExecGraph()
    g.add(GraphNode("input", "Input Analyzer", "input", "COMPLETED"))
    prev = "input"
    if modalities:
        g.add(GraphNode("modality", f"Multimodal Input ({', '.join(modalities)})", "input", "COMPLETED"), ["input"])
        prev = "modality"
    g.add(GraphNode("complexity", "Complexity + Risk Estimator", "complexity", "COMPLETED"), [prev])
    g.add(GraphNode("route", "Dynamic Router", "route", "COMPLETED", route.pathway), ["complexity"])
    pre = ["route"]
    branch_ids: list[str] = []
    if route.use_retrieval:
        g.add(GraphNode("retrieval", "RAG Engine", "retrieval"), ["route"])
        branch_ids.append("retrieval")
    for t in route.tools:
        g.add(GraphNode(f"tool_{t}", f"Tool: {t}", "tool"), ["route"])
        branch_ids.append(f"tool_{t}")
    pre = branch_ids or pre
    g.add(GraphNode("generate_1", model_label(route.primary), "model"), pre)
    last = "generate_1"
    if route.primary and route.task_kind == "code":
        g.add(GraphNode("validate", "Code Validator (static)", "validate"), [last])
        last = "validate"
    if route.verify:
        g.add(GraphNode("verify", f"Verifier: {model_label(route.verifier) if route.verifier else 'deterministic'}", "verify"), [last])
        last = "verify"
    g.add(GraphNode("confidence_1", "Confidence Engine", "confidence"), [last])
    g.add(GraphNode("final", "Final Answer", "final"), ["confidence_1"])
    return g
