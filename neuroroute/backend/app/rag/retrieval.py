"""Module 6: RAG. Chunking + pluggable retrievers.

`LexicalRetriever` (BM25, pure Python) is the dependency-free default and what the tests exercise.
`EmbeddingRetriever` (sentence-transformers + FAISS) is used automatically when those packages are installed.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass


@dataclass
class Chunk:
    doc: str
    index: int
    text: str


@dataclass
class Hit:
    chunk: Chunk
    score: float        # normalized 0..1 relevance


def chunk_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    out, i = [], 0
    while i < len(text):
        end = min(len(text), i + size)
        if end < len(text):
            cut = max(text.rfind(". ", i, end), text.rfind("\n", i, end))
            if cut > i + size // 2:
                end = cut + 1
        out.append(text[i:end].strip())
        if end >= len(text):
            break
        i = end - overlap
    return [c for c in out if c]


def extract_text(filename: str, data: bytes) -> str:
    if filename.lower().endswith(".pdf"):
        import fitz  # PyMuPDF
        with fitz.open(stream=data, filetype="pdf") as d:
            if d.page_count > 500:
                raise ValueError("PDF too large (>500 pages)")
            return "\n".join(p.get_text() for p in d)
    if filename.lower().endswith((".txt", ".md")):
        return data.decode("utf-8", errors="replace")
    raise ValueError("Unsupported file type (only PDF and TXT)")


_tok = re.compile(r"[a-z0-9]+")
STOP = set("the a an of and or to in is are was were for on with as by it this that be from at which what how".split())


def _terms(s: str) -> list[str]:
    return [t for t in _tok.findall(s.lower()) if t not in STOP and len(t) > 1]


class LexicalRetriever:
    kind = "bm25"

    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self._tf: list[Counter] = []
        self._df: Counter = Counter()

    def add_document(self, name: str, text: str) -> int:
        pieces = chunk_text(text)
        for i, p in enumerate(pieces):
            c = Chunk(name, i, p)
            tf = Counter(_terms(p))
            self.chunks.append(c)
            self._tf.append(tf)
            self._df.update(tf.keys())
        return len(pieces)

    def documents(self) -> dict[str, int]:
        d: dict[str, int] = {}
        for c in self.chunks:
            d[c.doc] = d.get(c.doc, 0) + 1
        return d

    def search(self, query: str, k: int = 4) -> list[Hit]:
        q = _terms(query)
        n = len(self.chunks)
        if not q or not n:
            return []
        avg = sum(sum(t.values()) for t in self._tf) / n or 1
        raw = []
        for c, tf in zip(self.chunks, self._tf):
            dl, s = sum(tf.values()), 0.0
            for w in set(q):
                if w in tf:
                    idf = math.log(1 + (n - self._df[w] + 0.5) / (self._df[w] + 0.5))
                    s += idf * tf[w] * 2.2 / (tf[w] + 1.2 * (0.25 + 0.75 * dl / avg))
            raw.append(s)
        top = sorted(range(n), key=lambda i: -raw[i])[:k]
        best = raw[top[0]] if top else 0
        if best <= 0:
            return []
        # Relevance is dominated by the fraction of distinct query terms matched, so an unrelated query that
        # merely has a top-ranked chunk cannot look highly relevant.
        hits = []
        for i in top:
            if raw[i] <= 0:
                continue
            cov = sum(1 for w in set(q) if w in self._tf[i]) / len(set(q))
            hits.append(Hit(self.chunks[i], round(0.8 * cov + 0.2 * raw[i] / best, 3)))
        return hits


class EmbeddingRetriever(LexicalRetriever):  # pragma: no cover - needs sentence-transformers + faiss
    kind = "embeddings"

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        super().__init__()
        from sentence_transformers import SentenceTransformer
        import faiss
        import numpy as np
        self._np, self._faiss = np, faiss
        self.model = SentenceTransformer(model_name)
        self.index = faiss.IndexFlatIP(self.model.get_sentence_embedding_dimension())

    def add_document(self, name: str, text: str) -> int:
        start = len(self.chunks)
        n = super().add_document(name, text)
        emb = self.model.encode([c.text for c in self.chunks[start:]], normalize_embeddings=True)
        self.index.add(self._np.asarray(emb, dtype="float32"))
        return n

    def search(self, query: str, k: int = 4) -> list[Hit]:
        if not self.chunks:
            return []
        q = self.model.encode([query], normalize_embeddings=True)
        sims, idx = self.index.search(self._np.asarray(q, dtype="float32"), min(k, len(self.chunks)))
        return [Hit(self.chunks[i], round(float(max(0.0, s)), 3)) for s, i in zip(sims[0], idx[0]) if i >= 0]


def make_retriever() -> LexicalRetriever:
    try:
        return EmbeddingRetriever()
    except Exception:
        return LexicalRetriever()
