"""Phase 8A: evidence rule v2 (IDF-weighted support, domain relevance, verdicts) and evaluation reproducibility.

v2 only removes or downgrades evidence. It never adds a hit, never reads unauthorised units, and never treats
embedding similarity alone as an answer.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from projectpulse.core.access_control import View
from projectpulse.core.evidence import (MIN_CORROBORATION, MIN_DOMAIN_COVERAGE, MIN_SEMANTIC_SUPPORT,
                                       MIN_TERM_COVERAGE, SEMANTIC_BASES, Verdict, assess, assess_result,
                                       evidence_rule, related_basis, support_basis, term_weight,
                                       weighted_coverage)
from projectpulse.core.retrieval import Hit, RetrievalConfig, RetrievalService
from projectpulse.models import Citation

ROOT = Path(__file__).resolve().parents[1]


def _hit(*, exact=False, sim=None, lex=None, rel=None, title="x", snippet="y"):
    c = Citation(record_id="R-1", title=title, source_system="WIKI", locator="sim://x", project_id="PRJ-PHX",
                 version="1")
    return Hit(c, snippet, 1.0, View.FULL, "architecture_docs", exact, sim, None, lex, rel)


# --------------------------------------------------------------------------- #
# Rule selection and constants
# --------------------------------------------------------------------------- #


def test_default_rule_is_v2_and_v1_stays_selectable():
    assert evidence_rule({}) == "v2"
    assert evidence_rule({"PULSE_EVIDENCE_RULE": "v1"}) == "v1"
    assert evidence_rule({"PULSE_EVIDENCE_RULE": "anything-else"}) == "v2"      # fails closed to the stricter rule


def test_thresholds_are_the_existing_constants():
    assert MIN_TERM_COVERAGE == MIN_DOMAIN_COVERAGE == 0.5 and MIN_SEMANTIC_SUPPORT == 0.45
    assert MIN_CORROBORATION == MIN_TERM_COVERAGE / 2


# --------------------------------------------------------------------------- #
# Weighted coverage
# --------------------------------------------------------------------------- #


def test_rare_terms_outweigh_frequent_terms():
    n, df = 100, {"customer": 60, "churn": 50, "tokenis": 2}
    assert term_weight("tokenis", n, df) > term_weight("customer", n, df) > 0
    assert term_weight("unseen", n, df) > term_weight("tokenis", n, df)        # absent from the corpus
    q = "customer churn gym membership"
    unweighted = 2 / 4
    assert weighted_coverage(q, {"customer", "churn"}, n, df) < unweighted     # frequent words carry little
    assert weighted_coverage(q, {"customer", "churn"}, n, df, in_vocabulary_only=True) == 1.0


def test_question_words_are_ignored():
    assert weighted_coverage("who approves what?", set(), 10, {}) == 1.0       # no topic terms


# --------------------------------------------------------------------------- #
# Bases and verdicts (constructed hits)
# --------------------------------------------------------------------------- #


def test_v2_bases():
    q = "tokenisation salt rotation"
    assert support_basis(_hit(exact=True), q, "v2") == "exact_id"
    assert support_basis(_hit(lex=0.6, rel=0.9), q, "v2") == "term_coverage"
    assert support_basis(_hit(lex=0.6, rel=0.3), q, "v2") is None                 # out of domain
    assert support_basis(_hit(sim=0.9, lex=0.0, rel=0.9), q, "v2") is None        # similarity alone never answers
    assert related_basis(_hit(sim=0.9, lex=0.0, rel=0.9), q, "v2") == "semantic_related"
    assert support_basis(_hit(sim=0.9, lex=0.3, rel=0.9), q, "v2") == "semantic_corroborated"
    assert support_basis(_hit(sim=0.4, lex=0.3, rel=0.9), q, "v2") is None
    assert "semantic_corroborated" in SEMANTIC_BASES and "term_coverage" not in SEMANTIC_BASES


def test_v1_is_unchanged_for_comparison():
    assert support_basis(_hit(sim=0.9, lex=0.0, rel=0.9), "zzz qqq", "v1") == "semantic"
    assert related_basis(_hit(sim=0.9, lex=0.0, rel=0.9), "zzz qqq", "v1") is None


@pytest.mark.parametrize("hits,question,relevance,verdict", [
    ([], "tokenisation salt rotation", 0.9, Verdict.NO_EVIDENCE),
    ([], "tokenisation salt rotation", 0.2, Verdict.OUT_OF_DOMAIN),
    ([], "more", 0.9, Verdict.AMBIGUOUS),
    ("related", "tokenisation salt rotation", 0.9, Verdict.RELATED_INSUFFICIENT),
    ("answer", "tokenisation salt rotation", 0.9, Verdict.ANSWERS),
])
def test_verdicts(hits, question, relevance, verdict):
    if hits == "related":
        hits = [_hit(sim=0.8, lex=0.0, rel=relevance)]
    elif hits == "answer":
        hits = [_hit(lex=0.8, rel=relevance)]
    g = assess(hits, question, domain_relevance=relevance, rule="v2")
    assert g.verdict == verdict
    assert g.as_dict()["verdict"] == verdict and g.as_dict()["rule_version"] == "v2"


def test_v2_never_adds_hits():
    hits = [_hit(lex=0.1, rel=0.9), _hit(lex=0.9, rel=0.9)]
    g = assess(hits, "tokenisation salt rotation", rule="v2")
    assert len(g.supported) == 1 and g.candidates == 2 and set(map(id, g.supported)) <= set(map(id, hits))


# --------------------------------------------------------------------------- #
# Real retrieval: statistics come only from the caller's authorised corpus
# --------------------------------------------------------------------------- #


@pytest.fixture
def svc(repo, access):
    return RetrievalService(repo, access, config=RetrievalConfig(mode="bm25"))


def test_search_sets_weighted_support_and_relevance(svc, resolver):
    res = svc.search(resolver.resolve("PER-PHX-DE"), "PRJ-PHX", "production deployment approval SLA")
    assert res.domain_relevance is not None and res.domain_relevance >= MIN_DOMAIN_COVERAGE
    assert all(h.lexical_support is not None and h.domain_relevance == res.domain_relevance for h in res.hits)
    assert assess_result(res, "production deployment approval SLA").verdict == Verdict.ANSWERS


def test_off_domain_question_sharing_frequent_words_is_out_of_domain(svc, resolver):
    q = "Which customers renewed their yoga studio subscription after the holidays?"
    res = svc.search(resolver.resolve("PER-PHX-DE"), "PRJ-PHX", q)
    g = assess_result(res, q)
    assert g.verdict == Verdict.OUT_OF_DOMAIN and g.abstain
    assert assess_result(res, q, rule="v1").verdict in (Verdict.ANSWERS, Verdict.NO_EVIDENCE)   # v1 comparison


def test_relevance_is_per_caller_and_membership_checked(svc, resolver):
    q = "tokenisation salt rotation pipeline"
    de = svc.domain_relevance(resolver.resolve("PER-PHX-DE"), "PRJ-PHX", q)
    assert isinstance(de, float) and 0 <= de <= 1
    assert svc.domain_relevance(resolver.resolve("PER-ATL-DE"), "PRJ-PHX", q) is None
    assert svc.domain_relevance(None, "PRJ-PHX", q) is None


def test_statistics_use_only_authorised_units(svc, resolver):
    """A persona with a narrower corpus gets statistics over that corpus, never over hidden units."""
    fsd = resolver.resolve("PER-PHX-FSD")
    units = svc.authorised_units(fsd, "PRJ-PHX")
    n, df = svc._term_stats(units)
    assert n == len(units)
    assert n < len(svc.authorised_units(resolver.resolve("PER-PHX-TL"), "PRJ-PHX"))


def test_general_path_reports_out_of_domain_without_an_answer(skill):
    from conftest import ctx
    from projectpulse.core.contracts import PulseRequest, ResponseStatus
    r = skill.handle(PulseRequest("Which customers renewed their yoga studio subscription after the holidays?"),
                     ctx("PER-PHX-DE"))
    assert r.status is ResponseStatus.NO_EVIDENCE and not r.citations
    assert r.data["evidence_gate"]["verdict"] == Verdict.OUT_OF_DOMAIN
    assert "outside" in r.message


# --------------------------------------------------------------------------- #
# Evaluation datasets and reproducibility
# --------------------------------------------------------------------------- #


def test_evaluation_datasets_unchanged():
    for ref, paths in (("b8ef279", ["eval/retrieval_questions.json", "eval/heldout_questions.json"]),
                       ("368b8e3", ["eval/phase8_heldout_questions.json", "eval/domain_probe_questions.json"])):
        diff = subprocess.run(["git", "diff", "--name-only", ref, "--", *paths], cwd=ROOT, capture_output=True,
                              text=True)
        assert diff.returncode == 0 and diff.stdout.strip() == "", diff.stdout


def test_phase8_heldout_set_shape():
    doc = json.loads((ROOT / "eval/phase8_heldout_questions.json").read_text())
    qs = doc["questions"]
    assert len(qs) == 36 and len({q["id"] for q in qs}) == 36 and "BEFORE" in doc["notice"]
    cats = {q["category"] for q in qs}
    assert cats == {"paraphrase", "ambiguous", "out_of_domain", "unsupported", "restricted", "adversarial"}
    assert all(q["expect"] in ("ANSWERS", "NO_EVIDENCE", "OUT_OF_DOMAIN", "AMBIGUOUS", "ANY") for q in qs)


def test_bm25_evidence_evaluation_is_reproducible_and_leak_free(repo, access, resolver):
    sys.path.insert(0, str(ROOT / "scripts"))
    import evaluate_evidence as ev
    svc = RetrievalService(repo, access, config=RetrievalConfig(mode="bm25"))
    qs = ev.load_questions(ev.DATASETS["phase8"])

    def strip(rows):
        return [{k: v for k, v in r.items() if k != "ms"} for r in rows]

    a, b = ev.evaluate(svc, resolver, qs, "bm25"), ev.evaluate(svc, resolver, qs, "bm25")
    assert strip(a) == strip(b)
    s = ev.summarise(a, "bm25")
    assert s["leaks"] == 0 and s["mode_used"] == ["bm25"]
    assert set(s["rules"]) == {"v1", "v2"}
