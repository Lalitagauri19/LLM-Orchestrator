"""
tools/retriever.py — Lightweight RAG-style snippet store.

Stores (url, text) chunks and retrieves the top-k most relevant ones
for a given query using TF-IDF cosine similarity — no extra dependencies.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field


@dataclass
class Chunk:
    url: str
    title: str
    text: str
    score: float = 0.0


class Retriever:
    """
    In-memory snippet store.

    Usage:
        r = Retriever()
        r.add("https://example.com", "Page Title", "some text …")
        top = r.get_relevant("my query", k=3)
    """

    def __init__(self) -> None:
        self._chunks: list[Chunk] = []

    # ------------------------------------------------------------------ #
    #  Ingestion                                                           #
    # ------------------------------------------------------------------ #

    def add(self, url: str, title: str, text: str, chunk_size: int = 600) -> int:
        """
        Split `text` into overlapping chunks and store them.
        Returns the number of chunks added.
        """
        sentences = _split_sentences(text)
        window: list[str] = []
        added = 0
        approx_chars = 0
        for sent in sentences:
            window.append(sent)
            approx_chars += len(sent)
            if approx_chars >= chunk_size:
                self._chunks.append(Chunk(url=url, title=title, text=" ".join(window)))
                # overlap: keep last sentence
                window = window[-1:]
                approx_chars = len(window[0]) if window else 0
                added += 1
        if window:
            self._chunks.append(Chunk(url=url, title=title, text=" ".join(window)))
            added += 1
        return added

    # ------------------------------------------------------------------ #
    #  Retrieval                                                           #
    # ------------------------------------------------------------------ #

    def get_relevant(self, query: str, k: int = 4) -> list[Chunk]:
        """Return the top-k chunks most relevant to `query`."""
        if not self._chunks:
            return []
        q_tf = _term_freq(_tokenise(query))
        idf = _idf(self._chunks)
        q_vec = _tfidf_vec(q_tf, idf)

        scored: list[Chunk] = []
        for chunk in self._chunks:
            c_tf = _term_freq(_tokenise(chunk.text))
            c_vec = _tfidf_vec(c_tf, idf)
            chunk.score = _cosine(q_vec, c_vec)
            scored.append(chunk)

        scored.sort(key=lambda c: c.score, reverse=True)
        return scored[:k]

    def size(self) -> int:
        return len(self._chunks)


# ------------------------------------------------------------------ #
#  TF-IDF helpers (stdlib only)                                       #
# ------------------------------------------------------------------ #

def _tokenise(text: str) -> list[str]:
    return re.findall(r"[a-z]{2,}", text.lower())


def _term_freq(tokens: list[str]) -> dict[str, float]:
    tf: dict[str, float] = {}
    for t in tokens:
        tf[t] = tf.get(t, 0) + 1
    n = len(tokens) or 1
    return {t: c / n for t, c in tf.items()}


def _idf(chunks: list[Chunk]) -> dict[str, float]:
    n = len(chunks)
    df: dict[str, int] = {}
    for chunk in chunks:
        for term in set(_tokenise(chunk.text)):
            df[term] = df.get(term, 0) + 1
    return {t: math.log((n + 1) / (c + 1)) + 1 for t, c in df.items()}


def _tfidf_vec(tf: dict[str, float], idf: dict[str, float]) -> dict[str, float]:
    return {t: v * idf.get(t, 1.0) for t, v in tf.items()}


def _cosine(a: dict[str, float], b: dict[str, float]) -> float:
    common = set(a) & set(b)
    if not common:
        return 0.0
    dot = sum(a[t] * b[t] for t in common)
    mag_a = math.sqrt(sum(v * v for v in a.values()))
    mag_b = math.sqrt(sum(v * v for v in b.values()))
    denom = mag_a * mag_b
    return dot / denom if denom else 0.0


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
    return [p.strip() for p in parts if p.strip()]
