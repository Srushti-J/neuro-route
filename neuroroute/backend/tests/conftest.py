import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.agents.workflows import Engine  # noqa: E402
from app.config import Settings  # noqa: E402
from app.core.optimizer import Optimizer  # noqa: E402
from app.providers.mock import MockProvider  # noqa: E402
from app.providers.registry import default_registry  # noqa: E402
from app.rag.retrieval import LexicalRetriever  # noqa: E402
from app.tools.registry import ToolRegistry  # noqa: E402

GOOD_VERDICT = '{"verdict":"agree","issues":[]}'
CODE_ANSWER = ("```python\ndef find_duplicates(items):\n    seen, dups = set(), set()\n    for x in items:\n"
               "        if x in seen:\n            dups.add(x)\n        seen.add(x)\n    return list(dups)\n```\n"
               "This function finds duplicate values in a list using a set. Time complexity is O(n) because each "
               "element is visited once; space complexity is O(n) for the auxiliary sets that store seen values.")
OOP = ("Object-oriented programming is a programming paradigm that organizes software around objects, which bundle "
       "data and behavior together. Its core ideas are encapsulation, inheritance, polymorphism and abstraction, "
       "which help structure programs into reusable, maintainable classes.")


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def settings():
    return Settings(gemini_api_key="x")


def make_engine(settings, script_ollama=None, script_gemini=None, fail=None, optimizer=None, retriever=None,
                tools=None, delay=0.0):
    reg = default_registry(settings)
    ol = MockProvider("ollama", script_ollama or {}, fail_models=fail or set(), delay=delay)
    ge = MockProvider("gemini", script_gemini or {}, delay=delay)
    return Engine(settings, reg, {"ollama": ol, "gemini": ge}, tools or ToolRegistry(),
                  retriever or LexicalRetriever(), optimizer), ol, ge


@pytest.fixture
def engine_factory(settings):
    def f(**kw):
        return make_engine(settings, **kw)
    return f
