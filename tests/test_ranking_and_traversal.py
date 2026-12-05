"""Hybrid-RAG readiness contracts (interfaces only; no embedding model ships).

* Every ranking strategy (BM25, Semantic with an injected encoder, Hybrid RRF)
  sees ONLY authorised units, and RetrievalService drops anything a strategy
  returns that was not handed in (shared security boundary).
* ``related()`` traversal re-authorises every neighbour and never leaks
  unauthorised links.
"""

from __future__ import annotations

import dataclasses
import hashlib

import pytest

from projectpulse.core.access_control import View
from projectpulse.core.ranking import HybridRetriever, RankingStrategy, SemanticRetriever
from projectpulse.core.retrieval import AccessDeniedError, BM25Ranker, RetrievalService


class ToyEncoder:
    """Deterministic bag-of-hashed-words vectors (test-only; not a real model)."""

    DIM = 64

    def encode(self, texts):
        out = []
        for t in texts:
            v = [0.0] * self.DIM
            for w in t.lower().split():
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % self.DIM] += 1.0
            out.append(v)
        return out


class Spy:
    def __init__(self, inner):
        self.inner, self.seen = inner, []
        self.name = "spy"

    def rank(self, units, query, config):
        self.seen.extend(units)
        return self.inner.rank(units, query, config)


class Injector:
    """Malicious strategy: tries to inject or alter units."""

    name = "injector"

    def __init__(self, foreign):
        self.foreign = foreign

    def rank(self, units, query, config):
        forged = dataclasses.replace(units[0], text="FORGED " + units[0].text) if units else None
        out = [(u, 999.0, True) for u in self.foreign]
        if forged:
            out.append((forged, 998.0, True))
        return out + [(u, 1.0, False) for u in units]


def ids(result):
    return [h.citation.record_id for h in result.hits]


@pytest.mark.parametrize("make", [
    lambda: BM25Ranker(),
    lambda: SemanticRetriever(ToyEncoder()),
    lambda: HybridRetriever(),
    lambda: HybridRetriever([BM25Ranker(), SemanticRetriever(ToyEncoder())]),
])
def test_strategies_satisfy_protocol_and_find_exact_ids(repo, access, ident, make):
    strategy = make()
    assert isinstance(strategy, RankingStrategy)
    svc = RetrievalService(repo, access, ranker=strategy)
    r = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", "What does SOP-REL-04 say?")
    assert ids(r)[0] == "SOP-REL-04"
    assert ids(svc.search(ident("PER-PHX-DE"), "PRJ-PHX", "What does SOP-REL-04 say?")) == ids(r)  # deterministic


@pytest.mark.parametrize("make", [
    lambda inner: inner,
    lambda inner: HybridRetriever([inner, SemanticRetriever(ToyEncoder())]),
])
def test_strategies_only_see_authorised_units(repo, access, ident, make):
    spy = Spy(SemanticRetriever(ToyEncoder()))
    svc = RetrievalService(repo, access, ranker=make(spy))
    svc.search(ident("PER-PHX-PO"), "PRJ-PHX", "tokenisation salt key vault re-identification")
    assert spy.seen
    po = ident("PER-PHX-PO")
    from projectpulse.models import Summary
    for u in spy.seen:
        rec = repo.get(u.citation.record_id)
        assert rec.project_id == "PRJ-PHX"
        if isinstance(rec, Summary):          # authorised through its parent record
            assert u.view is View.SUMMARY
        else:
            assert access.record_access(po, "PRJ-PHX", rec).view is not View.NONE


def test_malicious_strategy_cannot_inject_units(repo, access, ident):
    atlas_units = RetrievalService(repo, access).authorised_units(ident("PER-ATL-DE"), "PRJ-ATL")
    for strategy in (Injector(atlas_units), HybridRetriever([Injector(atlas_units)])):
        svc = RetrievalService(repo, access, ranker=strategy)
        r = svc.search(ident("PER-PHX-PO"), "PRJ-PHX", "anything", top_k=20)
        for h in r.hits:
            assert repo.get(h.citation.record_id).project_id == "PRJ-PHX"
            assert not h.snippet.startswith("FORGED")


def test_semantic_retriever_requires_an_encoder():
    with pytest.raises(ValueError):
        SemanticRetriever(None)


def test_membership_is_checked_before_any_strategy_runs(repo, access, ident):
    spy = Spy(BM25Ranker())
    svc = RetrievalService(repo, access, ranker=spy)
    with pytest.raises(AccessDeniedError):
        svc.search(ident("PER-PHX-DE"), "PRJ-ATL", "forecast")
    assert spy.seen == []


def test_hybrid_rrf_rewards_agreement(repo, access, ident):
    units = RetrievalService(repo, access).authorised_units(ident("PER-PHX-DE"), "PRJ-PHX")
    from projectpulse.core.retrieval import RetrievalConfig
    fused = HybridRetriever([BM25Ranker(), BM25Ranker()]).rank(units, "deployment approval", RetrievalConfig())
    single = HybridRetriever([BM25Ranker()]).rank(units, "deployment approval", RetrievalConfig())
    assert [u.key for u, *_ in fused] == [u.key for u, *_ in single]
    assert fused[0][1] > single[0][1]


def test_no_embedding_dependencies_shipped():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    text = (root / "requirements.txt").read_text().lower() + (root / "pyproject.toml").read_text().lower()
    for dep in ("sentence-transformers", "faiss", "chromadb", "torch", "openai", "langchain"):
        assert dep not in text


# --------------------------------------------------------------------------- #
# Authorised relationship traversal
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def svc(repo, access):
    return RetrievalService(repo, access)


def test_traversal_skips_unauthorised_neighbours(svc, repo, ident):
    po = ident("PER-PHX-PO")
    hits = svc.related(po, "PRJ-PHX", "WI-4001")
    got = {h.citation.record_id for h in hits}
    assert "DC-PHX-01" not in got                      # NONE view: silently skipped
    for h in hits:
        assert h.view is not View.NONE


def test_summary_neighbours_contribute_summary_only(svc, ident):
    hits = svc.related(ident("PER-PHX-PO"), "PRJ-PHX", "SOP-GEN-03")
    assert hits
    assert all(h.view is View.SUMMARY for h in hits)


def test_traversal_cannot_start_from_unreadable_or_foreign_records(svc, ident):
    assert svc.related(ident("PER-PHX-PO"), "PRJ-PHX", "DC-PHX-01") == ()
    assert svc.related(ident("PER-PHX-DE"), "PRJ-ATL", "WI-4001") == ()
    assert svc.related(ident("PER-PHX-DE"), "PRJ-PHX", "NOPE-1") == ()
    assert svc.related(None, "PRJ-PHX", "WI-4001") == ()


def test_traversal_stays_in_project_and_is_bounded(svc, repo, ident):
    de = ident("PER-PHX-DE")
    deep = svc.related(de, "PRJ-PHX", "WI-4015", max_hops=99, limit=50)
    assert all(repo.get(h.citation.record_id).project_id == "PRJ-PHX" for h in deep)
    assert len(svc.related(de, "PRJ-PHX", "WI-4015", max_hops=3, limit=2)) <= 2
    assert {h.citation.record_id for h in deep} == {h.citation.record_id
                                                     for h in svc.related(de, "PRJ-PHX", "WI-4015", max_hops=3,
                                                                          limit=50)}
