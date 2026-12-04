"""Module 7: tool registry. Every call returns a ToolResult with timing and success info."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from .calculator import safe_eval


@dataclass
class ToolResult:
    tool: str
    input: str
    success: bool
    output: str = ""
    error: str = ""
    duration_ms: float = 0.0
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"tool": self.tool, "input": self.input, "success": self.success,
                "output_summary": self.output[:300], "error": self.error,
                "duration_ms": round(self.duration_ms, 2), "data": self.data}


async def calculator_tool(expr: str) -> ToolResult:
    t0 = time.perf_counter()
    try:
        v = safe_eval(expr)
        out = f"{expr} = {v:,.6g}" if isinstance(v, float) else f"{expr} = {v:,}"
        return ToolResult("calculator", expr, True, out, duration_ms=(time.perf_counter() - t0) * 1000, data={"value": v})
    except Exception as e:
        return ToolResult("calculator", expr, False, error=str(e), duration_ms=(time.perf_counter() - t0) * 1000)


class WebSearchTool:
    """Configurable provider (Tavily). Without credentials it reports unavailability instead of inventing results."""

    def __init__(self, provider: str = "", api_key: str | None = None):
        self.provider, self.api_key = provider, api_key

    @property
    def available(self) -> bool:
        return self.provider == "tavily" and bool(self.api_key)

    async def __call__(self, query: str) -> ToolResult:
        t0 = time.perf_counter()
        if not self.available:
            return ToolResult("web_search", query, False,
                              error="Live search is not configured (set SEARCH_PROVIDER=tavily and SEARCH_API_KEY). Current information cannot be verified.",
                              duration_ms=0.0)
        try:
            import httpx
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post("https://api.tavily.com/search",
                                 json={"api_key": self.api_key, "query": query, "max_results": 5})
            r.raise_for_status()
            res = r.json().get("results", [])
            text = "\n".join(f"[{i+1}] {x.get('title')} — {x.get('url')}\n{x.get('content','')[:400]}" for i, x in enumerate(res))
            return ToolResult("web_search", query, bool(res), text, "" if res else "no results",
                              (time.perf_counter() - t0) * 1000, {"results": res})
        except Exception as e:
            return ToolResult("web_search", query, False, error=str(e), duration_ms=(time.perf_counter() - t0) * 1000)


class ToolRegistry:
    def __init__(self, search: WebSearchTool | None = None):
        self.search = search or WebSearchTool()

    @property
    def search_available(self) -> bool:
        return self.search.available

    async def run(self, name: str, arg: str) -> ToolResult:
        if name == "calculator":
            return await calculator_tool(arg)
        if name == "web_search":
            return await self.search(arg)
        return ToolResult(name, arg, False, error=f"unknown tool '{name}'")
