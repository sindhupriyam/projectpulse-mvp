"""Phase 4: chunk metadata integrity, authorised corpus construction, summary-only
restrictions, hidden-fixture exclusion and authorised relationship traversal."""

from __future__ import annotations

import pytest

from projectpulse.core.access_control import View
from projectpulse.core.retrieval import RetrievalService
from projectpulse.models import SOP, ArchitectureDoc, Classification, Policy, Summary, Transcript

PERSONAS = ["PER-PHX-DE", "PER-PHX-PO", "PER-PHX-PM", "PER-PHX-FL", "PER-PHX-DS", "PER-PHX-UX", "PER-PHX-CO",
            "PER-ATL-TL", "PER-ORN-FSD"]


@pytest.fixture(scope="module")
def svc(repo, access):
    return RetrievalService(repo, access)


def units_for(svc, ident, persona):
    who = ident(persona)
    return who, who.home_project_id, svc.authorised_units(who, who.home_project_id)


@pytest.mark.parametrize("persona", PERSONAS)
def test_chunk_metadata_is_complete_and_consistent(svc, repo, access, ident, persona):
    who, pid, units = units_for(svc, ident, persona)
    assert units
    keys = [u.key for u in units]
    assert len(keys) == len(set(keys))                                   # stable, unique chunk IDs
    for u in units:
        assert u.key.startswith(u.parent_id + "#") and u.parent_id == u.citation.record_id
        assert u.project_id == pid == u.citation.project_id
        assert u.source_system == u.citation.source_system.value and u.source_version == u.citation.version
        assert u.section == u.citation.section and u.access_resource
        if u.view is View.SUMMARY:
            assert u.classification == "SUMMARY" and u.related_ids == ()
            assert isinstance(repo.get(u.parent_id), Summary)
        else:
            rec = repo.get(u.parent_id)
            assert rec is not None and rec.project_id == pid
            assert access.record_access(who, pid, rec).view is u.view        # never wider than the record's view
            assert u.classification == rec.classification.value
            assert u.related_ids == (tuple(rec.related_ids) if u.view is View.FULL else ())


def test_chunk_ids_are_stable_across_builds(repo, access, ident):
    a = [u.key for u in RetrievalService(repo, access).authorised_units(ident("PER-PHX-TL"), "PRJ-PHX")]
    b = [u.key for u in RetrievalService(repo, access).authorised_units(ident("PER-PHX-TL"), "PRJ-PHX")]
    assert a == b


def test_section_aware_chunks(svc, repo, ident):
    _, _, units = units_for(svc, ident, "PER-PHX-TL")
    by_parent = {}
    for u in units:
        by_parent.setdefault(u.parent_id, []).append(u)
    for rid, us in by_parent.items():
        rec = repo.get(rid)
        if isinstance(rec, SOP):
            assert [u.section for u in us] == ["Purpose and scope", "Procedure"]
            assert all(s in us[1].text for s in rec.steps)
        elif isinstance(rec, Policy):
            assert [u.section for u in us] == ["Policy statement", "Requirements"]
        elif isinstance(rec, ArchitectureDoc):
            assert [u.section for u in us] == [s.heading for s in rec.sections]
        elif isinstance(rec, Transcript):
            assert len(us) == len(rec.segments)


@pytest.mark.parametrize("persona", PERSONAS + ["PER-PHX-TL", "PER-PHX-PA"])
def test_hidden_knowledge_gap_fixture_never_enters_the_corpus(svc, repo, ident, persona):
    _, pid, units = units_for(svc, ident, persona)
    fingerprints = {fp.lower() for p in repo.project_ids() for g in repo.knowledge_gap_fixtures(p)
                    for fp in g.answer_fingerprints}
    assert fingerprints
    for u in units:
        assert not u.parent_id.startswith("GAP-")
        assert not any(fp in u.text.lower() for fp in fingerprints), (u.key, fingerprints)


@pytest.mark.parametrize("persona", ["PER-PHX-DS", "PER-PHX-DL", "PER-PHX-PO", "PER-PHX-FL", "PER-PHX-CO"])
def test_summary_only_path_never_carries_raw_restricted_content(svc, repo, access, ident, persona):
    who, pid, units = units_for(svc, ident, persona)
    for u in units:
        if u.view is not View.SUMMARY:
            continue
        summary = repo.get(u.parent_id)
        parent = repo.get(summary.summarises_id)
        assert u.text == summary.text
        if parent.classification is Classification.RESTRICTED:
            assert parent.id not in u.identifiers and parent.id not in u.text
            for term in parent.access.restricted_terms:
                assert term.lower() not in u.text.lower()


# --------------------------------------------------------------------------- #
# Authorised relationship traversal
# --------------------------------------------------------------------------- #

def test_real_cycle_is_traversed_once(svc, repo, ident):
    # SOP-REL-04 -> SOP-INC-01 -> SOP-REL-04 is a real cycle in the synthetic data.
    assert "SOP-REL-04" in repo.get("SOP-INC-01").related_ids
    hits = svc.related(ident("PER-PHX-TL"), "PRJ-PHX", "SOP-REL-04", max_hops=3, limit=50, reverse=True)
    ids = [h.citation.record_id for h in hits]
    assert len(ids) == len(set(ids)) and "SOP-REL-04" not in ids


def test_reverse_links_reach_raci_and_releases(svc, ident):
    tl = ident("PER-PHX-TL")
    forward = {h.citation.record_id for h in svc.related(tl, "PRJ-PHX", "SOP-REL-04")}
    both = {h.citation.record_id for h in svc.related(tl, "PRJ-PHX", "SOP-REL-04", reverse=True)}
    assert "RACI-PHX-16" not in forward and "RACI-PHX-16" in both          # RACI -> SOP link, followed backwards
    assert {"INC-PHX-2026-004", "WIKI-PHX-08"} <= both


def test_traversal_pairs_requested_in_phase_4(svc, ident):
    tl = ident("PER-PHX-TL")
    rel = lambda rid, **k: {h.citation.record_id for h in svc.related(tl, "PRJ-PHX", rid, reverse=True, **k)}  # noqa: E731
    assert "ADR-PHX-001" in rel("WIKI-PHX-01")                                # architecture doc -> ADR
    assert "KB-PHX-006" in rel("INC-PHX-2026-001")                            # incident -> KB entry
    assert "WIKI-PHX-02" in rel("DC-PHX-01")                                  # data contract -> architecture
    assert {"SOP-EXP-01", "SOP-PII-01"} <= rel("POL-EXP-09")                  # policy -> procedures
    assert "RACI-PHX-07" in rel("SOP-DQ-01")                                  # SOP -> RACI (reverse)


def test_collection_filter_and_bounds(svc, ident):
    tl = ident("PER-PHX-TL")
    raci = svc.related(tl, "PRJ-PHX", "SOP-REL-04", reverse=True, collections=("raci",))
    assert raci and all(h.collection == "raci" for h in raci)
    assert len(svc.related(tl, "PRJ-PHX", "WIKI-PHX-01", max_hops=3, limit=4, reverse=True)) <= 4
    hop1 = svc.related(tl, "PRJ-PHX", "WIKI-PHX-01", max_hops=1, limit=99)
    hop9 = svc.related(tl, "PRJ-PHX", "WIKI-PHX-01", max_hops=9, limit=99)
    hop3 = svc.related(tl, "PRJ-PHX", "WIKI-PHX-01", max_hops=3, limit=99)
    assert len(hop1) <= len(hop3) == len(hop9)                                # capped at 3 hops


@pytest.mark.parametrize("persona", ["PER-PHX-PO", "PER-PHX-UX", "PER-PHX-PM", "PER-PHX-FL"])
def test_traversal_never_discloses_restricted_neighbours(svc, repo, access, ident, persona):
    who = ident(persona)
    for start in ("POL-EXP-09", "ADR-PHX-004", "DC-PHX-04", "SOP-GEN-03", "SOP-EXP-01", "RACI-PHX-08"):
        rec = repo.get(start)
        if access.record_access(who, "PRJ-PHX", rec).view is not View.FULL:
            assert svc.related(who, "PRJ-PHX", start, reverse=True) == ()
            continue
        for h in svc.related(who, "PRJ-PHX", start, max_hops=3, reverse=True, limit=50):
            rid = h.citation.record_id
            assert h.citation.project_id == "PRJ-PHX"
            if h.view is View.SUMMARY:
                parent = repo.get(repo.get(rid).summarises_id)
                if parent.classification is Classification.RESTRICTED:
                    assert parent.id not in h.snippet and parent.id not in h.citation.title
            else:
                assert access.record_access(who, "PRJ-PHX", repo.get(rid)).view is h.view
            assert rid not in ("WIKI-PHX-05", "SOP-PII-01")                   # restricted raw records never appear


class _LinkRepo:
    """Real repository with one record's links rewritten (cross-project and self links)."""

    def __init__(self, real, rid, links):
        self._real, self._rid, self._links = real, rid, links

    def __getattr__(self, name):
        return getattr(self._real, name)

    def get(self, record_id):
        import dataclasses
        rec = self._real.get(record_id)
        return dataclasses.replace(rec, related_ids=self._links) if record_id == self._rid else rec


def test_cross_project_and_self_links_are_ignored(repo, access, ident):
    stub = _LinkRepo(repo, "SOP-GEN-01", ("SOP-GEN-01", "SOP-ATL-REL-01", "WIKI-ORN-01", "NOPE-1", "SOP-GEN-02"))
    s = RetrievalService(stub, access)
    ids = {h.citation.record_id for h in s.related(ident("PER-PHX-TL"), "PRJ-PHX", "SOP-GEN-01", max_hops=2)}
    assert "SOP-GEN-02" in ids
    assert not ids & {"SOP-GEN-01", "SOP-ATL-REL-01", "WIKI-ORN-01", "NOPE-1"}
