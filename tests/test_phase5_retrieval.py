"""Phase 5 Part A: evidence gate, abstention, embedding-cache isolation, authorised warm-up,
held-out evaluation set and benchmark methodology. Fake encoder only; no model, no network."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import FIXED_NOW, ask
from projectpulse.core.contracts import RequestContext, ResponseStatus
from projectpulse.core.embeddings import CachedEncoder, EmbeddingCache
from projectpulse.core.evidence import (
    MIN_SEMANTIC_SUPPORT,
    QUESTION_WORDS,
    SCORE_KIND,
    assess,
    support_basis,
)
from projectpulse.core.ranking import unit_text
from projectpulse.core.retrieval import RetrievalConfig, RetrievalService
from projectpulse.services import navigator
from test_embeddings_and_modes import FakeEncoder

ROOT = Path(__file__).resolve().parents[1]


def svc(repo, access, encoder, mode="hybrid"):
    return RetrievalService(repo, access, config=RetrievalConfig(mode=mode), encoder=encoder)


# --------------------------------------------------------------------------- #
# Evidence gate
# --------------------------------------------------------------------------- #

class _Cit:
    def __init__(self, title):
        self.title = title
        self.record_id = "X-1"


class _Hit:
    def __init__(self, title, snippet="", exact=False, sim=None):
        self.citation, self.snippet, self.exact_match, self.semantic_similarity = _Cit(title), snippet, exact, sim


def test_gate_bases():
    # Phase 8: these assert the approved v1 rule, which stays selectable (PULSE_EVIDENCE_RULE=v1).
    # The v2 equivalents are in tests/test_phase8_evidence.py.
    assert support_basis(_Hit("anything", exact=True), "SOP-REL-04?", rule="v1") == "exact_id"
    assert support_basis(_Hit("Production deployment approvals"), "Who approves production deployment?",
                         rule="v1") == "term_coverage"
    assert support_basis(_Hit("Unrelated", sim=MIN_SEMANTIC_SUPPORT), "zzz qqq", rule="v1") == "semantic"
    assert support_basis(_Hit("Unrelated", sim=MIN_SEMANTIC_SUPPORT - 0.01), "zzz qqq", rule="v1") is None
    assert support_basis(_Hit("Last mile logistics"), "Who won the last football match?", rule="v1") is None


def test_gate_never_adds_hits():
    hits = [_Hit("Unrelated"), _Hit("Deployment", "production deployment")]
    g = assess(hits, "production deployment")
    assert g.candidates == 2 and len(g.supported) == 1 and not g.abstain
    assert assess([], "x").abstain


def test_navigator_shares_the_gate():
    assert navigator._GENERIC is QUESTION_WORDS
    import inspect
    assert "support_basis" in inspect.getsource(navigator.NavigatorService._supported)


def test_rrf_is_labelled_as_not_a_confidence():
    assert SCORE_KIND["hybrid"] == "rrf_rank_fusion_not_a_confidence"


@pytest.mark.parametrize("q", ["What is the football score tonight?", "Recommend a good pizza place",
                               "What was the last thing I did?", "Who won the election?"])
def test_off_topic_general_questions_abstain(skill, q):
    r = ask(skill, q)
    assert r.status is ResponseStatus.NO_EVIDENCE and not r.citations
    if "evidence_gate" in r.data:
        assert r.data["evidence_gate"]["abstained"]


def test_supported_general_answer_reports_score_kind_and_support(skill):
    r = ask(skill, "What does the data quality runbook say?")
    if r.status is ResponseStatus.SUCCESS and "hits" in r.data:
        for h in r.data["hits"]:
            assert h["score_kind"] in SCORE_KIND.values() and h["support"]


def test_semantic_basis_only_when_semantic_ran(repo, access, ident):
    """BM25 hits carry no cosine value, so the 'semantic' basis cannot apply when semantic did not run.
    (The fake encoder's hashed vectors collide, so its similarities are not meaningful for abstention.)"""
    s = svc(repo, access, CachedEncoder(FakeEncoder(), "fake"))
    q = "What is the capital of Australia?"
    bm = s.search(ident("PER-PHX-TL"), "PRJ-PHX", q, mode="bm25")
    assert bm.mode_used == "bm25" and all(h.semantic_similarity is None for h in bm.hits)
    assert "semantic" not in assess(bm.hits, q).bases
    hy = s.search(ident("PER-PHX-TL"), "PRJ-PHX", q, mode="hybrid")
    assert hy.mode_used == "hybrid" and all(h.semantic_similarity is not None for h in hy.hits)


# --------------------------------------------------------------------------- #
# Embedding cache: shared storage, isolated namespaces, queries never cached
# --------------------------------------------------------------------------- #

def test_empty_cache_is_shared_not_replaced():
    """Regression: an empty EmbeddingCache is falsy; ``cache or new`` silently made a new cache each time."""
    cache = EmbeddingCache("fake")
    assert len(cache) == 0
    enc = CachedEncoder(FakeEncoder(), "fake", cache=cache)
    assert enc.cache is cache and enc.scoped("PRJ-PHX").cache is cache


def test_scoped_namespaces_do_not_share_vectors():
    fake = FakeEncoder()
    base = CachedEncoder(fake, "fake")
    phx, atl = base.scoped("PRJ-PHX"), base.scoped("PRJ-ATL")
    phx.encode(["same text"])
    assert phx.cached(["same text"]) and not atl.cached(["same text"])
    atl.encode(["same text"])
    assert fake.seen == ["same text", "same text"]          # encoded once per project
    phx.encode(["same text"])
    assert len(fake.seen) == 2                               # served from cache


def test_queries_are_never_cached():
    fake = FakeEncoder()
    enc = CachedEncoder(fake, "fake").scoped("PRJ-PHX")
    enc.encode_query(["secret question"])
    assert not enc.cached(["secret question"]) and len(enc.cache) == 0


def test_data_version_change_is_a_cache_miss():
    fake = FakeEncoder()
    enc = CachedEncoder(fake, "fake").scoped("PRJ-PHX")
    enc.encode(["SOP v1 text"])
    assert not enc.cached(["SOP v2 text"])


def test_search_does_not_cache_query_text(repo, access, ident):
    fake = FakeEncoder()
    enc = CachedEncoder(fake, "fake")
    s = svc(repo, access, enc, mode="semantic")
    q = "an unusual probe question about zebras"
    s.search(ident("PER-PHX-DE"), "PRJ-PHX", q, mode="semantic")
    assert not enc.scoped("PRJ-PHX").cached([q])


# --------------------------------------------------------------------------- #
# Authorised warm-up and readiness
# --------------------------------------------------------------------------- #

def test_warm_up_embeds_only_the_authorised_corpus(repo, access, ident):
    fake = FakeEncoder()
    s = svc(repo, access, CachedEncoder(fake, "fake"), mode="semantic")
    who = ident("PER-PHX-PO")
    assert not s.semantic_ready(who, "PRJ-PHX")
    s.search(who, "PRJ-PHX", "warm up", mode="semantic")
    allowed = {unit_text(u) for u in s.authorised_units(who, "PRJ-PHX")}
    full = {unit_text(u) for u in s.authorised_units(ident("PER-PHX-TL"), "PRJ-PHX")}
    docs_seen = set(fake.seen) - {"warm up"}
    assert docs_seen and docs_seen <= allowed and docs_seen.isdisjoint(full - allowed)
    assert s.semantic_ready(who, "PRJ-PHX")


def test_readiness_is_per_project_and_requires_membership(repo, access, ident):
    s = svc(repo, access, CachedEncoder(FakeEncoder(), "fake"), mode="semantic")
    s.search(ident("PER-PHX-DE"), "PRJ-PHX", "warm", mode="semantic")
    assert s.semantic_ready(ident("PER-PHX-DE"), "PRJ-PHX")
    assert not s.semantic_ready(ident("PER-ATL-DE"), "PRJ-ATL")
    assert not s.semantic_ready(ident("PER-ATL-DE"), "PRJ-PHX")         # not a member


def test_bm25_mode_is_never_semantic_ready(repo, access, ident):
    s = RetrievalService(repo, access, config=RetrievalConfig(mode="bm25"), encoder=None)
    assert not s.semantic_ready(ident("PER-PHX-DE"), "PRJ-PHX")


def test_facade_prepare_and_ready(repo, tmp_path):
    from projectpulse.skill import PulseSkill
    sk = PulseSkill(repo, approvals_path=tmp_path / "a.json", clock=lambda: FIXED_NOW,
                    retrieval_config=RetrievalConfig(mode="hybrid"), encoder=CachedEncoder(FakeEncoder(), "f"))
    ctx = RequestContext("s", "r", "PER-PHX-DE", "PRJ-PHX")
    assert not sk.semantic_ready(ctx)
    out = sk.prepare_retrieval(ctx)
    assert sk.semantic_ready(ctx) and set(out) <= {"prepared", "units", "mode", "reason", "ms"}
    assert not sk.semantic_ready(RequestContext("s", "r", "PER-PHX-DE", "PRJ-ATL"))
    assert not sk.semantic_ready(RequestContext("s", "r", "PER-NOBODY", "PRJ-PHX"))


# --------------------------------------------------------------------------- #
# Evaluation datasets and benchmark methodology
# --------------------------------------------------------------------------- #

def test_original_dataset_preserved_and_heldout_is_separate():
    orig = json.loads((ROOT / "eval/retrieval_questions.json").read_text())
    held = json.loads((ROOT / "eval/heldout_questions.json").read_text())
    oq = orig["questions"] if isinstance(orig, dict) else orig
    hq = held["questions"]
    assert len(oq) == 55 and len(hq) == 24
    assert not {q["id"] for q in oq} & {q["id"] for q in hq}
    assert not {(q["persona_id"], q["question"].lower()) for q in oq} & \
        {(q["persona_id"], q["question"].lower()) for q in hq}
    shared = {q["question"].lower() for q in oq} & {q["question"].lower() for q in hq}
    # Only leak probes may reuse a question text (different persona); answerable questions are all new.
    assert all(q["category"] == "restricted" for q in hq if q["question"].lower() in shared)
    assert "HELD-OUT" in held["notice"] and "never used to tune" in held["notice"]


def test_heldout_references_real_authorised_records(repo, access, ident):
    from evaluate_retrieval import HELDOUT, load_questions
    for q in load_questions(HELDOUT):
        assert access.membership(ident(q["persona_id"]), q["project_id"]).allowed, q["id"]
        for rid in q["relevant"]:
            assert repo.get(rid) is not None and repo.get(rid).project_id == q["project_id"], (q["id"], rid)
    assert any(q["expect_no_answer"] for q in load_questions(HELDOUT))


def test_benchmark_rows_record_mode_used_and_gate(repo, access, resolver):
    from evaluate_retrieval import evaluate, load_questions, summarise
    s = RetrievalService(repo, access, config=RetrievalConfig(mode="bm25"))
    res = evaluate(s, resolver, load_questions()[:6], "hybrid")       # no encoder: falls back to BM25
    assert all(r["mode_used"] == "bm25" and r["mode_requested"] == "hybrid" for r in res["rows"])
    summ = summarise(res)
    assert summ["mode_mismatches"] == 6 and "gated_abstention" in summ and "false_abstention" in summ


def test_cold_start_uses_a_fresh_cache(repo, monkeypatch):
    import evaluate_retrieval as ev
    fake = FakeEncoder()
    shared = CachedEncoder(fake, "shared")
    shared.scoped("PRJ-PHX").encode(["pre-warmed"])
    cold = ev.cold_starts(RetrievalConfig(mode="semantic"), shared,
                          [{"project_id": "PRJ-ATL", "persona_id": "PER-ATL-DE"}])
    assert cold["PRJ-ATL"]["units"] > 0 and cold["PRJ-ATL"]["ms"] >= 0
    assert len(shared.cache) == 1                    # the measurement never touched the shared cache
