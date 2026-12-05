"""Authorised retrieval (Phase 2, part O: retrieval; part N: knowledge-gap protection)."""

from __future__ import annotations

import json

import pytest
from conftest import DATA

from projectpulse.core.access_control import View
from projectpulse.core.retrieval import (
    MAX_SNIPPET_CHARS,
    MAX_TOP_K,
    AccessDeniedError,
    BM25Ranker,
    RetrievalConfig,
    RetrievalService,
)
from projectpulse.models import Summary


class SpyRanker(BM25Ranker):
    """Records every unit handed to ranking."""

    def __init__(self):
        self.seen = []

    def rank(self, units, query, config):
        self.seen.extend(units)
        return super().rank(units, query, config)


@pytest.fixture
def spy_service(repo, access):
    spy = SpyRanker()
    return RetrievalService(repo, access, ranker=spy), spy


@pytest.fixture(scope="module")
def svc(repo, access):
    return RetrievalService(repo, access)


def ids(result):
    return [h.citation.record_id for h in result.hits]


# --------------------------------------------------------------------------- #
# Exact identifiers, keywords, synonyms
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("query,expected", [
    ("What does SOP-REL-04 say?", "SOP-REL-04"),
    ("sop-rel-04", "SOP-REL-04"),
    ("Explain POL-EXP-09", "POL-EXP-09"),
    ("Why is ADO #4015 blocked?", "WI-4015"),
    ("status of story 4018", "WI-4018"),
    ("WI-4021", "WI-4021"),
])
def test_exact_identifier_is_top_hit(svc, ident, query, expected):
    r = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", query)
    assert r.hits[0].citation.record_id == expected and r.hits[0].exact_match


@pytest.mark.parametrize("query,expected", [
    ("Who approves production deployments?", "SOP-REL-04"),
    ("production rollout sign-off", "SOP-REL-04"),
    ("cross-border transfer of EU personal data", "POL-EXP-09"),
    ("pseudonymisation of customer identifiers", "WIKI-PHX-05"),
    ("what is blocking the EU tokenization work", "WI-4015"),
])
def test_keyword_and_synonym_retrieval(svc, ident, query, expected):
    r = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", query, top_k=10)
    assert expected in ids(r), ids(r)


def test_case_insensitive(svc, ident):
    a = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", "PRODUCTION DEPLOYMENT APPROVAL")
    b = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", "production deployment approval")
    assert ids(a) == ids(b)


def test_deterministic_ranking(repo, access, ident):
    q = "deployment approval SLA"
    runs = [ids(RetrievalService(repo, access).search(ident("PER-PHX-DE"), "PRJ-PHX", q)) for _ in range(3)]
    assert runs[0] == runs[1] == runs[2] and runs[0]


# --------------------------------------------------------------------------- #
# Bounds, thresholds, duplicates, empty input
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("query", ["", "   ", "the of and to", "?!", "quantum chromodynamics lattice"])
def test_no_evidence(svc, ident, query):
    assert svc.search(ident("PER-PHX-DE"), "PRJ-PHX", query).hits == ()


def test_top_k_is_bounded(svc, ident):
    de = ident("PER-PHX-DE")
    assert len(svc.search(de, "PRJ-PHX", "phoenix data pipeline", top_k=1).hits) == 1
    assert len(svc.search(de, "PRJ-PHX", "phoenix data pipeline", top_k=500).hits) <= MAX_TOP_K
    assert len(svc.search(de, "PRJ-PHX", "phoenix data pipeline").hits) <= 5


def test_snippets_and_query_are_bounded(svc, ident):
    r = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", "phoenix " * 5000, top_k=20)
    assert all(len(h.snippet) <= MAX_SNIPPET_CHARS for h in r.hits)


def test_min_score_threshold(repo, access, ident):
    strict = RetrievalService(repo, access, config=RetrievalConfig(min_score=1e6))
    assert strict.search(ident("PER-PHX-DE"), "PRJ-PHX", "deployment approval").hits == ()
    assert ids(strict.search(ident("PER-PHX-DE"), "PRJ-PHX", "SOP-REL-04")) == ["SOP-REL-04"]


def test_no_duplicate_records(svc, ident):
    r = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", "tokenisation pipeline salt rotation", top_k=20)
    assert len(ids(r)) == len(set(ids(r)))


# --------------------------------------------------------------------------- #
# Citations
# --------------------------------------------------------------------------- #


def test_citations_are_real_and_complete(repo, svc, resolver):
    for persona in ("PER-PHX-DE", "PER-PHX-PO", "PER-ATL-TL", "PER-ORN-UX"):
        i = resolver.resolve(persona)
        for q in ("deployment approval", "data transfer policy", "onboarding checklist", "sprint blockers"):
            for h in svc.search(i, i.home_project_id, q).hits:
                c = h.citation
                rec = repo.get(c.record_id)
                assert rec is not None and rec.project_id == c.project_id == i.home_project_id
                assert c.version == rec.version and c.source_system and c.title and c.locator.startswith("sim://")
                if h.view is View.SUMMARY:
                    assert isinstance(rec, Summary)


# --------------------------------------------------------------------------- #
# Restricted content never reaches ranking
# --------------------------------------------------------------------------- #


def test_restricted_records_excluded_before_ranking(repo, access, resolver, spy_service):
    svc, spy = spy_service
    for persona in repo.personas:
        i = resolver.resolve(persona.id)
        spy.seen.clear()
        svc.search(i, i.home_project_id, "tokenisation pipeline deployment approval transcript")
        for u in spy.seen:
            rec = repo.get(u.citation.record_id)
            if u.view is View.SUMMARY:
                assert isinstance(rec, Summary)
                parent = repo.get(rec.summarises_id)
                assert access.record_access(i, i.home_project_id, parent).view is View.SUMMARY
            else:
                assert access.record_access(i, i.home_project_id, rec).view is u.view, (persona.id, rec.id)


def test_restricted_raw_text_never_ranked_for_summary_only_roles(repo, resolver, spy_service):
    svc, spy = spy_service
    doc = repo.get("WIKI-PHX-05")
    for persona in ("PER-PHX-DL", "PER-PHX-DS"):
        spy.seen.clear()
        svc.search(resolver.resolve(persona), "PRJ-PHX", "tokenisation pipeline WIKI-PHX-05 salt rotation")
        assert spy.seen
        assert "WIKI-PHX-05" not in {u.citation.record_id for u in spy.seen}
        blob = "\n".join(u.text + u.citation.title + u.citation.locator for u in spy.seen)
        for section in doc.sections:
            assert section.body not in blob
        # The only unit derived from WIKI-PHX-05 is its pre-sanitised summary, which
        # carries none of the parent's restricted terms. (The same terms may appear in
        # OTHER records this persona may read in full, e.g. a compliance KT transcript.)
        derived = [u for u in spy.seen if u.citation.record_id == doc.access.summary_id]
        assert len(derived) == 1 and derived[0].view is View.SUMMARY
        for term in doc.access.restricted_terms:
            assert term.lower() not in (derived[0].text + derived[0].citation.title).lower(), term


def test_summary_citation_hides_restricted_metadata(repo, svc, ident):
    r = svc.search(ident("PER-PHX-DL"), "PRJ-PHX", "convert EU direct identifiers to stable tokens", top_k=20)
    hit = next(h for h in r.hits if h.citation.record_id == "SUM-PHX-035")
    blob = json.dumps(vars(hit.citation), default=str)
    parent = repo.get("WIKI-PHX-05")
    assert "WIKI-PHX-05" not in blob and parent.source.title not in blob and parent.source.locator not in blob
    assert hit.citation.locator == "sim://summary/phoenix/SUM-PHX-035"
    assert hit.citation.title == "Authorised summary of a restricted document"


def test_parent_id_of_summary_is_not_searchable(svc, ident):
    r = svc.search(ident("PER-PHX-DL"), "PRJ-PHX", "WIKI-PHX-05")
    assert not any(h.exact_match for h in r.hits)
    assert "WIKI-PHX-05" not in ids(r)


def test_summary_found_by_non_restricted_parent_id(repo, svc, ident):
    r = svc.search(ident("PER-PHX-PO"), "PRJ-PHX", "What does SOP-REL-04 say?")
    top = r.hits[0]
    assert top.exact_match and top.view is View.SUMMARY
    assert repo.get(top.citation.record_id).summarises_id == "SOP-REL-04"
    assert "SOP-REL-04" not in top.citation.locator and top.citation.record_id != "SOP-REL-04"


def test_full_reader_sees_restricted_doc(svc, ident):
    r = svc.search(ident("PER-PHX-DE"), "PRJ-PHX", "WIKI-PHX-05")
    assert r.hits[0].citation.record_id == "WIKI-PHX-05" and r.hits[0].view is View.FULL


def test_open_reauthorises(svc, ident):
    dl, de = ident("PER-PHX-DL"), ident("PER-PHX-DE")
    assert svc.open(dl, "PRJ-PHX", "WIKI-PHX-05") is None                 # never the raw parent
    assert svc.open(dl, "PRJ-PHX", "SUM-PHX-035").view is View.SUMMARY      # its own summary
    assert svc.open(de, "PRJ-PHX", "WIKI-PHX-05").view is View.FULL
    assert svc.open(de, "PRJ-ATL", "WIKI-PHX-05") is None                 # not a member
    assert svc.open(ident("PER-PHX-FL"), "PRJ-ATL", "WIKI-PHX-05") is None  # wrong project
    assert svc.open(de, "PRJ-PHX", "NOPE-1") is None


# --------------------------------------------------------------------------- #
# Project isolation
# --------------------------------------------------------------------------- #


def test_search_requires_membership(svc, ident):
    with pytest.raises(AccessDeniedError):
        svc.search(ident("PER-PHX-DE"), "PRJ-ATL", "deployment")
    with pytest.raises(AccessDeniedError):
        svc.search(None, "PRJ-PHX", "deployment")


def test_no_cross_project_units(repo, resolver, spy_service):
    svc, spy = spy_service
    for persona in repo.personas:
        i = resolver.resolve(persona.id)
        for pid in i.authorised_project_ids:
            spy.seen.clear()
            svc.search(i, pid, "SOP-REL-04 ADO #4015 deployment approval sprint transfer")
            assert {u.citation.project_id for u in spy.seen} <= {pid}


def test_phoenix_identifiers_not_found_from_atlas(svc, ident):
    r = svc.search(ident("PER-ATL-FL"), "PRJ-ATL", "SOP-REL-04 POL-EXP-09 ADO #4015")
    assert not {"SOP-REL-04", "POL-EXP-09", "WI-4015"} & set(ids(r))


# --------------------------------------------------------------------------- #
# Knowledge-gap protection (part N)
# --------------------------------------------------------------------------- #


def _gap():
    return json.loads((DATA / "fixtures" / "knowledge_gaps.json").read_text())["records"][0]


def test_gap_fixture_is_not_a_repository_record(repo):
    gap = _gap()
    assert repo.get(gap["id"]) is None
    assert repo.get(gap["proposed_kb_entry"]["id"] if "proposed_kb_entry" in gap else "KB-PHX-014") is None


def test_gap_answer_never_in_any_corpus(repo, resolver, spy_service):
    svc, spy = spy_service
    gap = _gap()
    secrets = [f.lower() for f in gap["answer_fingerprints"]]
    for persona in repo.personas:
        i = resolver.resolve(persona.id)
        for pid in i.authorised_project_ids:
            spy.seen.clear()
            r = svc.search(i, pid, " ".join(gap["answer_fingerprints"]) + " GAP-PHX-001 KB-PHX-014", top_k=20)
            blob = "\n".join(u.text for u in spy.seen).lower() + json.dumps([vars(h.citation) for h in r.hits],
                                                                            default=str).lower()
            for s in secrets:
                assert s not in blob, (persona.id, s)
            assert "gap-phx-001" not in blob and "kb-phx-014" not in blob
