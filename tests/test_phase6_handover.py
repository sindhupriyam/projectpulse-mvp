"""Phase 6: personalised handover package, role learning paths, KT processing,
intent routing, and the 15-step flagship demonstration."""

from __future__ import annotations

import json

import pytest

from conftest import GAP_QUESTION, ask, ctx, fresh_skill
from projectpulse.core.contracts import Intent, ResponseStatus
from projectpulse.core.session import PulseSession
from projectpulse.handover_facade import handover_kind
from projectpulse.services.handover import ROLE_PATHS, SECTIONS
from projectpulse.services.kt_analysis import extract, is_deferral, qa_pairs, unresolved_seqs


@pytest.fixture
def sk(tmp_path):
    return fresh_skill(tmp_path)


def _sections(resp) -> dict:
    return {s["key"]: s for s in resp.data["handover"]["sections"]}


# --------------------------------------------------------------------------- #
# KT transcript analysis (synthetic transcripts only)
# --------------------------------------------------------------------------- #

def test_kt_extraction_preserves_segment_ids_and_marks_unresolved(repo):
    t = repo.get("TR-PHX-KT-03")
    e = extract(t)
    assert all(x["segment"].startswith("TR-PHX-KT-03#seq") for x in e["walkthrough"] + e["gotchas"] + e["actions"])
    assert [q["question_segment"] for q in e["unresolved_questions"]] == ["TR-PHX-KT-03#seq8"]
    assert all(q["question_segment"] != "TR-PHX-KT-03#seq8" for q in e["qa"])     # no invented answer
    assert "no answer is recorded" in e["unresolved_questions"][0]["note"]
    assert {"WIKI-PHX-05", "POL-EXP-09"} <= set(e["recommended_reading"])
    assert unresolved_seqs(t) == {8, 9}


def test_qa_pairing_and_deferral_rule(repo):
    pairs = qa_pairs(repo.get("TR-PHX-KT-03"))
    assert [p["resolved"] for p in pairs] == [True, False]
    assert is_deferral("Let's take that offline.") and not is_deferral("Only in the EU, via the mapping table.")


@pytest.mark.parametrize("tid", [f"TR-PHX-KT-0{i}" for i in range(1, 10)])
def test_every_phoenix_transcript_extracts(repo, tid):
    e = extract(repo.get(tid))
    assert e["transcript_id"] == tid and e["objective"]


# --------------------------------------------------------------------------- #
# Package
# --------------------------------------------------------------------------- #

def test_package_has_all_fourteen_sections_for_karthik(sk):
    r = ask(sk, "I am new to this project. Where should I start?")
    assert r.status is ResponseStatus.SUCCESS and r.intent is Intent.HANDOVER and r.data["handover"]["kind"] == "PACKAGE"
    secs = _sections(r)
    assert [s[0] for s in SECTIONS] == list(secs)
    assert all(s["status"] == "AVAILABLE" for s in secs.values())
    gov = {g["approval_type"]: g for g in secs["governance"]["content"]}
    assert gov["CROSS_BORDER_EU_PII"]["approver"] == "Ananya Rao" and gov["CROSS_BORDER_EU_PII"]["sla_hours"] == 48
    assert gov["PRODUCTION_DEPLOYMENT"]["approver"] == "Vikram Menon" and gov["PRODUCTION_DEPLOYMENT"]["sla_hours"] == 24
    assert secs["checklist"]["content"]["checklist_id"] == "CHK-PHX-DE"
    assert "does not grant access" in secs["environment"]["content"]["note"]
    assert "Sprint 14" in secs["sprint"]["content"]["headline"]
    assert "not live" in secs["sprint"]["content"]["data_source"].lower()
    assert set(secs["citations"]["content"]) == {c.record_id for c in r.citations}
    assert r.data["recorded"] is False if "recorded" in r.data else True


@pytest.mark.parametrize("persona", ["PER-PHX-DE", "PER-PHX-FSD", "PER-PHX-UX", "PER-PHX-CO", "PER-PHX-PM",
                                     "PER-ATL-DE", "PER-ORN-UX"])
def test_every_package_citation_reopens_for_the_caller(sk, persona):
    i = sk._identities.resolve(persona)
    r = sk.handover_package(ctx(persona, i.home_project_id))
    assert r.status is ResponseStatus.SUCCESS
    for c in r.citations:
        assert c.project_id == i.home_project_id
        assert sk.open_citation(c.record_id, ctx(persona, i.home_project_id)).status is ResponseStatus.SUCCESS


@pytest.mark.parametrize("persona", ["PER-PHX-UX", "PER-PHX-PM", "PER-PHX-PO"])
def test_onboarding_never_grants_transcript_access(sk, persona):
    r = sk.handover_package(ctx(persona))
    secs = _sections(r)
    assert secs["kt_sessions"]["status"] == "NOT_AVAILABLE" and secs["kt_sessions"]["content"] == []
    assert not any(c.record_id.startswith("TR-") for c in r.citations)
    kt = ask(sk, "Summarise the relevant KT sessions", persona=persona)
    assert not any(c.record_id.startswith("TR-") for c in kt.citations)
    assert "segment" not in json.dumps(kt.data).lower()


def test_compliance_officer_gets_only_presanitised_compliance_summaries(sk, repo):
    r = sk.handover_package(ctx("PER-PHX-CO"))
    kt = _sections(r)["kt_sessions"]["content"]
    assert kt and all(t["view"] == "SUMMARY" for t in kt)
    compliance_summaries = {t.access.summary_id for t in repo.collection("PRJ-PHX", "transcripts")
                            if t.access.resource == "handover.transcripts.compliance"}
    assert {t["record_id"] for t in kt} == compliance_summaries
    assert not any(c.record_id.startswith("TR-") for c in r.citations)


def test_fsd_gets_transcript_summaries_not_raw(sk):
    kt = _sections(sk.handover_package(ctx("PER-PHX-FSD")))["kt_sessions"]["content"]
    assert kt and all(t["view"] == "SUMMARY" and t["record_id"].startswith("SUM-") for t in kt)


def test_factory_lead_is_denied_project_onboarding_material(sk):
    """Factory Lead: cross-project aggregates only, never documents or transcripts."""
    for text in ("I am new to this project. Where should I start?", "Summarise the relevant KT sessions",
                 "Explain the data pipeline architecture", "What technical gotchas should I know?"):
        r = ask(sk, text, persona="PER-PHX-FL")
        assert r.status is ResponseStatus.ACCESS_DENIED and not r.citations and "handover" not in r.data
    assert sk.handover_package(ctx("PER-PHX-FL")).status is ResponseStatus.ACCESS_DENIED


def test_missing_information_is_reported_not_invented(sk):
    secs = _sections(sk.handover_package(ctx("PER-PHX-UX")))
    assert secs["kt_sessions"]["status"] == "NOT_AVAILABLE" and secs["kt_sessions"]["note"]
    steps = secs["learning"]["content"]
    assert any(s["status"] == "NOT_AVAILABLE" and s["material"] == [] and s["note"] for s in steps)


# --------------------------------------------------------------------------- #
# Learning paths
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("role,expected", [
    ("ROLE-DE", ["Ingestion", "Data contracts", "Data quality", "Environment access", "Operations", "Governance"]),
    ("ROLE-DS", ["Feature store", "Model development", "Training and evaluation", "Data dependencies", "Release"]),
    ("ROLE-FSD", ["Frontend and backend architecture", "API contracts", "Authentication", "Testing", "Release"]),
    ("ROLE-UX", ["Design workflow", "Interface architecture", "Responsibilities", "Handover and collaboration"]),
])
def test_role_learning_paths(role, expected):
    assert [s for s, _ in ROLE_PATHS[role]] == expected


@pytest.mark.parametrize("persona", ["PER-PHX-DE", "PER-PHX-DS", "PER-PHX-FSD", "PER-PHX-UX", "PER-PHX-CO",
                                     "PER-PHX-PM"])
def test_learning_path_material_is_authorised(sk, persona):
    r = ask(sk, "What should I learn first?", persona=persona)
    assert r.data["handover"]["kind"] == "LEARNING_PATH"
    i = sk._identities.resolve(persona)
    for step in r.data["handover"]["learning"]:
        for m in step["material"]:
            assert sk._retrieval.open(i, "PRJ-PHX", m["record_id"]) is not None
    assert r.data["retrieval"]["mode_used"] == "bm25"


# --------------------------------------------------------------------------- #
# Intent routing (the listed questions)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("text,kind", [
    ("I am new to this project. Where should I start?", "PACKAGE"),
    ("Prepare me for my first KT session", "KT_PREP"),
    ("Generate my Day-1 checklist", "CHECKLIST"),
    ("Explain the data pipeline architecture", "WALKTHROUGH"),
    ("What technical gotchas should I know?", "GOTCHAS"),
    ("Summarise the relevant KT sessions", "KT_SUMMARY"),
    ("Give me a readiness quiz", "QUIZ"),
    ("Show my onboarding progress", "PROGRESS"),
    ("Show my direct reports' onboarding progress", "PROGRESS_REPORTS"),
    ("What knowledge gaps remain unresolved?", "GAPS"),
])
def test_listed_questions_route_to_handover(sk, text, kind):
    assert handover_kind(text) == kind
    persona = "PER-PHX-PM" if kind == "PROGRESS_REPORTS" else "PER-PHX-DE"
    r = ask(sk, text, persona=persona)
    assert r.intent is Intent.HANDOVER and r.status is ResponseStatus.SUCCESS, (text, r.message)


def test_kt_prep_lists_reading_and_open_questions(sk):
    r = ask(sk, "Prepare me for my first KT session")
    h = r.data["handover"]
    assert h["recommended_reading"] and any(q["question_segment"] == "TR-PHX-KT-03#seq8"
                                            for q in h["unresolved_questions"])
    assert "synthetic" in r.message.lower() or "synthetic" in json.dumps(h)


def test_unresolved_gaps_view(sk):
    r = ask(sk, "What knowledge gaps remain unresolved?")
    assert r.data["unresolved_kt_questions"][0]["transcript_id"] == "TR-PHX-KT-03"
    ux = ask(sk, "What knowledge gaps remain unresolved?", persona="PER-PHX-UX")
    assert ux.data.get("unresolved_kt_questions") in ([], None)


# --------------------------------------------------------------------------- #
# Flagship demonstration (15 steps)
# --------------------------------------------------------------------------- #

def test_flagship_fifteen_step_demo(sk):
    karthik = PulseSession(sk, "PER-PHX-DE", session_id="demo-k")
    # 1. Karthik selects Phoenix
    sel = karthik.ask("/pulse_project_1")
    assert sel.status is ResponseStatus.SUCCESS and karthik.active_project_id == "PRJ-PHX"
    # 2-3. DE onboarding package: architecture walkthrough, gotchas, checklist
    pkg = karthik.handover_package()
    secs = _sections(pkg)
    assert secs["architecture"]["status"] == secs["gotchas"]["status"] == secs["checklist"]["status"] == "AVAILABLE"
    # 4. Quiz (explicit submission)
    quiz = karthik.readiness_quiz().data["quiz"]
    key = {q.question_id: q.key() for q in sk._quiz._questions(sk._identities.resolve("PER-PHX-DE"), "PRJ-PHX")}
    scored = karthik.submit_quiz(quiz["quiz_id"], key, confirm=True)
    assert scored.data["quiz_result"]["score"] == 3
    # 5-6. Salt-rotation question: insufficient evidence
    before = karthik.ask(GAP_QUESTION)
    assert before.status is ResponseStatus.NO_EVIDENCE and before.data["knowledge_gap"]["category"] == "KNOWLEDGE_GAP"
    # 7-8. Explicit submission, routed to Vikram
    sub = karthik.submit_knowledge_gap(GAP_QUESTION, confirm=True)
    req = sub.data["knowledge_gap_request"]
    assert req["expert"] == "Vikram Menon" and req["state"] == "AWAITING_EXPERT"
    # 9. Simulated fixture response arrives
    vikram = PulseSession(sk, "PER-PHX-TL", session_id="demo-v")
    vikram.select_project("PRJ-PHX")
    rsp = vikram.respond_to_knowledge_gap(req["request_id"], confirm=True)
    assert rsp.data["knowledge_gap_request"]["state"] == "PENDING_REVIEW"
    # 10. Still unavailable while pending
    pending = karthik.ask(GAP_QUESTION)
    assert pending.status is ResponseStatus.NO_EVIDENCE and "KB-PHX-014" not in json.dumps(pending.data)
    # 11. Reviewer approves (separate explicit action; simulated MVP single-approver exception)
    prop = rsp.data["knowledge_gap_request"]["proposal"]
    review = rsp.data["knowledge_gap_request"]["visibility_review"]
    assert review["allowed_role_ids"] == ["ROLE-DE", "ROLE-PA", "ROLE-TL"]
    ok = vikram.review_knowledge_gap(req["request_id"], approve=True, content_hash=prop["content_hash"],
                                     confirmed_role_ids=review["allowed_role_ids"], confirm=True)
    # 12. KB-PHX-014 available
    assert ok.data["outcome"] == "APPROVED" and ok.data["published_entry_id"] == "KB-PHX-014"
    # 13-14. Ask again: the answer cites KB-PHX-014
    after = karthik.ask(GAP_QUESTION)
    assert after.status is ResponseStatus.SUCCESS and after.citations[0].record_id == "KB-PHX-014"
    # 15. An unauthorised persona is denied
    tom = PulseSession(sk, "PER-PHX-FSD", session_id="demo-t")
    tom.select_project("PRJ-PHX")
    denied = tom.ask(GAP_QUESTION)
    assert not any(c.record_id == "KB-PHX-014" for c in denied.citations)
    assert tom.open_citation("KB-PHX-014").status is ResponseStatus.ACCESS_DENIED
