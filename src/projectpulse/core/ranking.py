"""Provider-neutral ranking strategies: hybrid-RAG readiness (Phase 3).

All strategies implement one protocol::

    RankingStrategy.rank(units, query, config) -> [(Unit, score, exact_match), ...]

The SECURITY BOUNDARY is outside the strategy, in ``RetrievalService``:

* a strategy receives only the AUTHORISED corpus for one identity and one
  project (membership and record-level views were resolved before ranking);
* whatever a strategy returns, the service keeps only the very ``Unit``
  objects it handed in (object identity), so a strategy cannot inject,
  alter or resurrect content;
* citations, views and snippets come from those units, not from the strategy.

Shipped strategies:

* ``BM25Ranker`` (``core/retrieval.py``): the default, lexical baseline.
* ``SemanticRetriever``: an extension point. It needs an injected
  ``Encoder`` (``encode(texts) -> vectors``). NO embedding model or ML dependency
  ships with ProjectPulse; constructing it without an encoder is an error.
* ``HybridRetriever``: fuses any strategies with Reciprocal Rank Fusion
  (score = sum 1 / (k + rank)), keeping exact-identifier matches first.

Exact identifier matches are computed the same way for every strategy
(``exact_matches``), so "SOP-REL-04" ranks first regardless of strategy.
"""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable, Sequence

from projectpulse.core.retrieval import EXACT_MATCH_BONUS, BM25Ranker, RetrievalConfig, Unit
from projectpulse.core.text import identifiers

Ranked = list[tuple[Unit, float, bool]]


@runtime_checkable
class RankingStrategy(Protocol):
    name: str

    def rank(self, units: list[Unit], query: str, config: RetrievalConfig) -> Ranked: ...


@runtime_checkable
class Encoder(Protocol):
    """Turns texts into dense vectors. Supplied by a future optional adapter."""

    def encode(self, texts: Sequence[str]) -> list[Sequence[float]]: ...


def exact_matches(units: Sequence[Unit], query: str) -> set[int]:
    """Indexes of units carrying an identifier named in the query."""
    q_ids = identifiers(query)
    return {i for i, u in enumerate(units) if q_ids & u.identifiers} if q_ids else set()


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class SemanticRetriever:
    """Cosine similarity over vectors from an injected encoder (extension point)."""

    name = "semantic"

    def __init__(self, encoder: Encoder, min_similarity: float = 0.2):
        if encoder is None:
            raise ValueError("SemanticRetriever requires an Encoder; none ships with ProjectPulse")
        self._encoder = encoder
        self._min = min_similarity

    def rank(self, units: list[Unit], query: str, config: RetrievalConfig) -> Ranked:
        if not units or not (query or "").strip():
            return []
        vectors = self._encoder.encode([query] + [u.text for u in units])
        q, docs = vectors[0], vectors[1:]
        exact = exact_matches(units, query)
        scored = []
        for i, (u, v) in enumerate(zip(units, docs)):
            sim = _cosine(q, v)
            is_exact = i in exact
            if is_exact or sim >= self._min:
                scored.append((u, sim + (EXACT_MATCH_BONUS if is_exact else 0.0), is_exact, i))
        scored.sort(key=lambda x: (-round(x[1], 9), x[0].citation.record_id, x[3]))
        return [(u, s, e) for u, s, e, _ in scored]


class HybridRetriever:
    """Reciprocal Rank Fusion of several strategies (default: BM25 only)."""

    name = "hybrid-rrf"

    def __init__(self, strategies: Sequence[RankingStrategy] | None = None, k: int = 60):
        self._strategies = tuple(strategies) if strategies else (BM25Ranker(),)
        self._k = k

    def rank(self, units: list[Unit], query: str, config: RetrievalConfig) -> Ranked:
        if not units:
            return []
        position = {id(u): i for i, u in enumerate(units)}
        fused: dict[int, float] = {}
        exact = exact_matches(units, query)
        for strategy in self._strategies:
            for rank, (u, _score, _e) in enumerate(strategy.rank(units, query, config), start=1):
                if id(u) in position:          # ignore anything not in the authorised input
                    fused[id(u)] = fused.get(id(u), 0.0) + 1.0 / (self._k + rank)
        out = []
        for uid, score in fused.items():
            i = position[uid]
            is_exact = i in exact
            out.append((units[i], score + (EXACT_MATCH_BONUS if is_exact else 0.0), is_exact, i))
        out.sort(key=lambda x: (-round(x[1], 12), x[0].citation.record_id, x[3]))
        return [(u, s, e) for u, s, e, _ in out]
