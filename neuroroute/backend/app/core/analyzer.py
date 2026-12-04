"""Module 1: Input Processing Engine (text + document-aware)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CODE_RE = re.compile(
    r"\b(python|javascript|typescript|java|c\+\+|rust|golang|sql|function|class|algorithm|"
    r"code|script|debug|bug|regex|api|compile|refactor|unit test|time complexity|big-?o)\b", re.I)
MATH_RE = re.compile(r"\b(calculate|compute|sum|total|how much|expected|estimate the cost|percent|"
                     r"average|multiply|divide|integral|derivative|equation|solve)\b", re.I)
EXPR_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?(?:\s*[-+*/x×^%]\s*\(?\d[\d,]*(?:\.\d+)?\)?)+")
FRESH_RE = re.compile(r"\b(latest|current|currently|recent|recently|today|this (week|month|year)|news|"
                      r"now|up[- ]to[- ]date|2025|2026|new developments?|trending)\b", re.I)
SUMMARY_RE = re.compile(r"\b(summari[sz]e|tl;?dr|summary|condense)\b", re.I)
DOC_RE = re.compile(r"\b(document|paper|pdf|upload(ed)?|attached|the (file|report|article)|this (paper|text))\b", re.I)
TASK_VERBS = re.compile(r"\b(analy[sz]e|compare|identify|recommend|explain|evaluate|summari[sz]e|list|"
                        r"design|write|implement|critique|contrast|propose|assess|outline|derive|prove)\b", re.I)
DOC_HINT_RE = re.compile(r"\b(its|their|the authors?|the study|the paper)\b.*\b(methodolog\w*|limitations?|conclusions?|findings|results|abstract|contributions?)\b|"
                         r"\b(methodolog\w*|limitations?|findings|abstract)\b.*\b(of|in) (it|them)\b", re.I)
VAGUE_RE = re.compile(r"\b(something|stuff|whatever|somehow|things?|it|that|this|them)\b", re.I)
FORMAT_RE = {
    "code": re.compile(r"\b(function|code|script|snippet)\b", re.I),
    "table": re.compile(r"\btable\b", re.I),
    "list": re.compile(r"\b(list|bullet|steps)\b", re.I),
    "json": re.compile(r"\bjson\b", re.I),
}


@dataclass
class Analysis:
    text: str
    category: str            # code | math | document | research | summarization | general
    modality: str            # text | text+document
    needs_freshness: bool
    needs_math: bool
    has_document: bool
    expects_code: bool
    subtasks: int
    output_format: str
    intent: str
    math_expression: str | None = None
    has_image: bool = False
    has_audio: bool = False
    word_count: int = 0
    signals: list[str] = field(default_factory=list)


def extract_expression(text: str) -> str | None:
    m = EXPR_RE.search(text)
    if not m:
        return None
    return m.group(0).replace(",", "").replace("×", "*").replace("x", "*").replace("^", "**").strip()


def analyze(text: str, documents_available: bool = False, modalities: frozenset[str] | set[str] = frozenset()) -> Analysis:
    text = (text or "").strip()
    words = text.split()
    signals: list[str] = []

    expects_code = bool(CODE_RE.search(text))
    needs_math = bool(MATH_RE.search(text)) or extract_expression(text) is not None
    needs_fresh = bool(FRESH_RE.search(text))
    refs_doc = bool(DOC_RE.search(text)) or bool(DOC_HINT_RE.search(text))
    has_document = documents_available and (refs_doc or not (expects_code or needs_math))
    # An uploaded corpus only counts as "needed" if the query plausibly relates to it.
    if documents_available and not refs_doc and (expects_code or needs_fresh):
        has_document = False

    verbs = {m.group(1).lower()[:5] for m in TASK_VERBS.finditer(text)}
    subtasks = max(1, len(verbs))
    if re.search(r"\b\d\.\s|\n\s*[-*]\s", text):
        subtasks += len(re.findall(r"(?:^|\n)\s*(?:\d\.|[-*])\s", text))

    if has_document:
        category = "document"
    elif expects_code:
        category = "code"
    elif needs_math and extract_expression(text):
        category = "math"
    elif "image" in modalities:
        category = "vision"
    elif "audio" in modalities:
        category = "audio"
    elif needs_fresh:
        category = "research"
    elif SUMMARY_RE.search(text):
        category = "summarization"
    else:
        category = "general"

    has_image, has_audio = "image" in modalities, "audio" in modalities
    if has_image:
        signals.append("image attached → vision processing required")
    if has_audio:
        signals.append("audio attached → audio processing required")
    fmt = next((k for k, r in FORMAT_RE.items() if r.search(text)), "prose")
    if needs_fresh:
        signals.append("freshness-sensitive wording")
    if has_document:
        signals.append("references uploaded documents")
    if expects_code:
        signals.append("programming vocabulary")
    if needs_math:
        signals.append("numeric/quantitative wording")

    first = words[0].lower() if words else ""
    intent = {"what": "explain", "why": "explain", "how": "explain", "write": "generate",
              "explain": "explain", "analyze": "analyze", "analyse": "analyze",
              "compare": "analyze", "summarize": "summarize", "calculate": "compute"}.get(first, "answer")

    return Analysis(
        text=text, category=category,
        modality="+".join(["text"] + (["document"] if has_document else []) + (["image"] if has_image else []) + (["audio"] if has_audio else [])),
        needs_freshness=needs_fresh, needs_math=needs_math, has_document=has_document,
        expects_code=expects_code, subtasks=subtasks, output_format=fmt, intent=intent,
        math_expression=extract_expression(text), has_image=has_image, has_audio=has_audio, word_count=len(words), signals=signals,
    )
