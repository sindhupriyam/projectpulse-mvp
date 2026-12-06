"""Phase 4: the retrieval evaluation set is valid, and the BM25 baseline is measured (no model needed)."""

from __future__ import annotations

import pytest

from evaluate_retrieval import evaluate, load_questions, summarise
from projectpulse.core.access_control import View
from projectpulse.core.retrieval import RetrievalService

REQUIRED = {"exact_id", "keyword", "paraphrase", "synonym", "sop_procedure", "raci", "architecture", "ambiguous",
            "unanswerable", "restricted"}


@pytest.fixture(scope="module")
def questions():
    return load_questions()


def test_dataset_shape(questions):
    assert 40 <= len(questions) <= 60
    assert len({q["id"] for q in questions}) == len(questions)
    assert {q["category"] for q in questions} == REQUIRED
    assert {q["project_id"] for q in questions} == {"PRJ-PHX", "PRJ-ATL", "PRJ-ORN"}


def test_dataset_references_real_records_and_members(questions, repo, access, ident):
    for q in questions:
        who = ident(q["persona_id"])
        assert access.membership(who, q["project_id"]).allowed, q["id"]
        for rid in q["relevant"]:
            rec = repo.get(rid)
            assert rec is not None and rec.project_id == q["project_id"], (q["id"], rid)
        for rid in q["forbidden"]:
            rec = repo.get(rid)
            assert rec is not None, (q["id"], rid)
            # A forbidden record really is not fully readable by that persona in that project.
            assert rec.project_id != q["project_id"] or \
                access.record_access(who, q["project_id"], rec).view is not View.FULL, (q["id"], rid)
        if q["category"] == "unanswerable":
            assert q["expect_no_answer"] and not q["relevant"]


def test_bm25_baseline_is_measured_and_never_leaks(questions, repo, access, resolver):
    s = summarise(evaluate(RetrievalService(repo, access), resolver, questions, "bm25"))
    assert s["mode_used"] == ["bm25"] and s["leaks"] == 0
    # Floors set just below the measured Phase 4 baseline (hit@5 0.860, MRR 0.655): a regression guard.
    assert s["hit@5"] >= 0.83 and s["mrr"] >= 0.62
