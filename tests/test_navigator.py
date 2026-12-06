"""Phase 4: Project Lifecycle, SOP & RACI Navigator (facade level, BM25 baseline)."""

from __future__ import annotations

import pytest

from conftest import FIXED_NOW, ask
from projectpulse.core.contracts import Intent, ResponseStatus
from projectpulse.models import SOP, RaciActivity
from projectpulse.services.navigator import ACCESS_NOTE, DEPLOY_NOTE, SUMMARY_NOTE


def nav(r):
    return r.data["navigator"]


def raci_truth(repo, activity_id, letter=None):
    rec = repo.get(activity_id)
    names = {e.id: e.display_name for e in repo.employees.values()}
    return sorted(names[a.employee_id] for a in rec.assignments if letter is None or a.letter.value == letter)


# --------------------------------------------------------------------------- #
# Structured RACI lookup
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("question,activity,letter", [
    ("Who is responsible for production deployment?", "RACI-PHX-16", "R"),
    ("Who is accountable for data quality?", "RACI-PHX-07", "A"),
    ("Who should I consult about feature engineering?", "RACI-PHX-10", "C"),
    ("Who needs to be informed about a release?", "RACI-PHX-17", "I"),
    ("Who is accountable for incident response?", "RACI-PHX-18", "A"),
    ("Which role is responsible for the churn API and dashboard development?", "RACI-PHX-15", "R"),
])
def test_raci_letters_come_from_structured_data(skill, repo, question, activity, letter):
    r = ask(skill, question)
    assert r.status is ResponseStatus.SUCCESS and r.intent is Intent.NAVIGATOR
    n = nav(r)
    assert n["answer_type"] == "RACI" and n["basis"] == "STRUCTURED_DATA"
    view = n["raci"][0]
    assert view["activity_id"] == activity and view["letter_filter"] == letter
    assert sorted(a["person"] for a in view["assignments"]) == raci_truth(repo, activity, letter)
    assert all(a["letter"] == letter for a in view["assignments"])
    assert any(c.record_id == activity for c in r.citations)
    assert r.data["retrieval"]["mode_used"] == "structured_lookup"


@pytest.mark.parametrize("pid,persona,question,activity", [
    ("PRJ-ATL", "PER-ATL-DE", "Who is accountable for supplier feed ingestion?", "RACI-ATL-03"),
    ("PRJ-ORN", "PER-ORN-FSD", "Who is responsible for end-to-end test maintenance?", "RACI-ORN-05"),
])
def test_raci_is_project_specific(skill, repo, pid, persona, question, activity):
    n = nav(ask(skill, question, persona, pid))
    assert n["raci"][0]["activity_id"] == activity
    assert all(v["activity_id"].startswith(f"RACI-{pid[4:]}") for v in n["raci"])


def test_ambiguous_activity_asks_for_clarification_with_real_options(skill, repo):
    r = ask(skill, "Who is responsible for the model?")
    assert r.status is ResponseStatus.CLARIFICATION_REQUIRED and nav(r)["answer_type"] == "CLARIFICATION"
    activities = {x.activity for x in repo.collection("PRJ-PHX", "raci") if isinstance(x, RaciActivity)}
    assert 1 < len(r.clarification.options) <= 3 and set(r.clarification.options) <= activities


def test_no_invented_people_anywhere(skill, repo):
    names = {e.display_name for e in repo.employees.values()}
    for q in ("Who is accountable for data quality?", "Who approves production deployments?",
              "What are my responsibilities?", "What is the process for deploying to production?"):
        n = nav(ask(skill, q))
        for v in n.get("raci", []):
            assert {a["person"] for a in v["assignments"]} <= names
        for a in n.get("approvals", []):
            assert a["approver"] in names


def test_my_responsibilities_use_my_persona_role(skill, repo):
    n = nav(ask(skill, "What are my responsibilities?"))
    assert n["answer_type"] == "ROLE_RESPONSIBILITIES" and n["role"] == "Data Engineer"
    assert n["role_source"] == "your persona"
    expected = {(rec.id, a.letter.value) for rec in repo.collection("PRJ-PHX", "raci")
                for a in rec.assignments if a.role_id == "ROLE-DE"}
    got = {(x["activity_id"], letter) for letter, rows in n["responsibilities"].items() for x in rows}
    assert got == expected


def test_named_role_is_a_filter_not_an_identity(skill):
    r = ask(skill, "What are the responsibilities of a Tech Lead?", "PER-PHX-PO")
    n = nav(r)
    assert n["role"] == "Tech Lead" and n["role_source"] == "question"
    # Asking about a role never grants that role's access.
    assert ask(skill, "What does SOP-PII-01 say?", "PER-PHX-PO").status is ResponseStatus.NO_EVIDENCE


@pytest.mark.parametrize("pid,persona,approver,sla,ref", [
    ("PRJ-PHX", "PER-PHX-DE", "Vikram Menon", 24, "SOP-REL-04"),
    ("PRJ-ATL", "PER-ATL-DE", "Kenji Watanabe", 12, "SOP-ATL-REL-01"),
    ("PRJ-ORN", "PER-ORN-FSD", "Liam O'Connor", 24, "SOP-ORN-REL-01"),
])
def test_deployment_approval_authority_per_project(skill, pid, persona, approver, sla, ref):
    r = ask(skill, "Who approves production deployments?", persona, pid)
    n = nav(r)
    assert n["answer_type"] == "APPROVAL"
    a = n["approvals"][0]
    assert (a["approval_type"], a["approver"], a["sla_hours"], a["reference_id"]) == \
        ("PRODUCTION_DEPLOYMENT", approver, sla, ref)
    assert DEPLOY_NOTE in n["notes"]


def test_sign_off_phrasing_maps_to_the_same_authority(skill):
    a = nav(ask(skill, "Who signs off a production release?"))["approvals"][0]
    assert a["approver"] == "Vikram Menon"


def test_approval_reference_hidden_when_document_not_visible(skill):
    # PM cannot read SOP-REL-04 at all: the authority is shown (project overview) but not the reference.
    n = nav(ask(skill, "Who approves production deployments?", "PER-PHX-PM"))
    assert n["approvals"][0]["approver"] == "Vikram Menon" and n["approvals"][0]["reference_id"] is None


# --------------------------------------------------------------------------- #
# SOP and policy navigation
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("question", [
    "What is the process for deploying to production?",
    "What does SOP-REL-04 say?",
    "What happens when a deployment fails?",
    "What checks are required before releasing a pipeline?",
])
def test_procedure_steps_are_the_sop_steps_in_order(skill, repo, question):
    r = ask(skill, question)
    n = nav(r)
    assert n["answer_type"] == "PROCEDURE" and n["basis"] == "STRUCTURED_DATA"
    proc = n["procedure"]
    sop = repo.get(proc["record_id"])
    assert isinstance(sop, SOP) and proc["record_id"] == "SOP-REL-04"
    assert [s["text"] for s in proc["steps"]] == list(sop.steps) and [s["n"] for s in proc["steps"]] == \
        list(range(1, len(sop.steps) + 1))
    assert proc["approval"] == {"approver": "Vikram Menon", "sla_hours": 24}
    assert any(v["activity_id"] == "RACI-PHX-16" for v in n["raci"])
    assert r.citations[0].record_id == "SOP-REL-04"


def test_failure_question_highlights_the_rollback_step(skill):
    steps = nav(ask(skill, "What happens when a deployment fails?"))["procedure"]["steps"]
    assert [s["n"] for s in steps if s["relevant"]] == [6]


def test_escalation_lines_come_from_the_escalation_sop(skill, repo):
    n = nav(ask(skill, "What is the process for deploying to production?"))
    esc_steps = set(repo.get("SOP-GEN-03").steps)
    assert n["escalation"] and all(e["text"] in esc_steps and e["source_id"] == "SOP-GEN-03" for e in n["escalation"])


def test_escalation_question(skill):
    n = nav(ask(skill, "What is the escalation process?"))
    assert n["procedure"]["record_id"] == "SOP-GEN-03"


@pytest.mark.parametrize("persona", ["PER-PHX-DE", "PER-PHX-UX"])
def test_reading_access_procedure_is_not_access(skill, persona):
    r = ask(skill, "How do I request access to the test environment?", persona)
    n = nav(r)
    assert n["procedure"]["record_id"] == "SOP-ENV-01" and ACCESS_NOTE in n["notes"]
    assert "granted" not in n["headline"].lower()
    assert not r.data.get("recorded") and "access_granted" not in r.data


def test_policy_question_returns_requirements(skill, repo):
    n = nav(ask(skill, "What does POL-ML-04 require?"))
    assert n["answer_type"] == "DOCUMENT" and n["document"]["record_id"] == "POL-ML-04"
    assert n["document"]["requirements"] == list(repo.get("POL-ML-04").requirements)


def test_architecture_question_prefers_architecture_sources(skill):
    n = nav(ask(skill, "Where does the feature store live?"))
    assert n["document"]["record_id"] in ("ADR-PHX-002", "WIKI-PHX-06")


def test_project_objectives_come_from_the_overview(skill):
    n = nav(ask(skill, "What are the project objectives?"))
    assert n["document"]["record_id"] == "PRJ-PHX" and "churn" in n["headline"].lower()


@pytest.mark.parametrize("question", ["Who won the football match last night?", "What is the office Wi-Fi password?",
                                      "What does SOP-XYZ-99 say?"])
def test_unanswerable_questions_say_so(skill, question):
    r = ask(skill, question)
    if r.intent is not Intent.NAVIGATOR:          # routed elsewhere (e.g. a placeholder): still no invented answer
        assert r.status in (ResponseStatus.NO_EVIDENCE, ResponseStatus.SUCCESS, ResponseStatus.NOT_IMPLEMENTED)
        return
    assert r.status is ResponseStatus.NO_EVIDENCE and nav(r)["answer_type"] == "INSUFFICIENT_EVIDENCE"
    assert r.citations == () and "procedure" not in nav(r)


# --------------------------------------------------------------------------- #
# Role-aware projection (approved permissions only)
# --------------------------------------------------------------------------- #

Q = "What is the process for deploying to production?"


@pytest.mark.parametrize("persona", ["PER-PHX-DE", "PER-PHX-TL", "PER-PHX-DL", "PER-PHX-FSD"])
def test_full_readers_get_full_procedure(skill, persona):
    n = nav(ask(skill, Q, persona))
    assert n["answer_type"] == "PROCEDURE" and len(n["procedure"]["steps"]) == 6


@pytest.mark.parametrize("persona", ["PER-PHX-PO", "PER-PHX-FL", "PER-PHX-UX", "PER-PHX-CO"])
def test_summary_readers_get_only_the_sanitised_summary(skill, repo, persona):
    r = ask(skill, Q, persona)
    n = nav(r)
    assert n["answer_type"] == "SUMMARY_ONLY" and n["basis"] == "PRE_SANITISED_SUMMARY"
    assert "procedure" not in n and SUMMARY_NOTE in n["notes"]
    assert n["summary"]["record_id"] == repo.get("SOP-REL-04").access.summary_id
    sop_steps = repo.get("SOP-REL-04").steps
    assert not any(step in r.message for step in sop_steps)
    assert not any(c.record_id == "SOP-REL-04" for c in r.citations)


def test_people_manager_gets_no_production_procedure(skill, repo):
    for q in (Q, "What does SOP-REL-04 say?", "Show me the production deployment approval steps"):
        r = ask(skill, q, "PER-PHX-PM")
        blob = r.message + str(r.data)
        assert "SOP-REL-04" not in [c.record_id for c in r.citations]
        assert "procedure" not in nav(r)
        assert not any(step in blob for step in repo.get("SOP-REL-04").steps)


def test_unauthorised_reference_and_nonexistent_reference_look_identical(skill):
    a = ask(skill, "What does SOP-REL-04 say?", "PER-PHX-PM")
    b = ask(skill, "What does SOP-NOPE-99 say?", "PER-PHX-PM")
    c = ask(skill, "What does SOP-ATL-REL-01 say?", "PER-PHX-PM")        # other project
    assert a.status is b.status is c.status is ResponseStatus.NO_EVIDENCE
    assert a.message == b.message == c.message


def test_restricted_raw_content_never_reaches_summary_or_unauthorised_readers(skill, repo, access, ident):
    from projectpulse.core.access_control import View
    for persona in ("PER-PHX-PO", "PER-PHX-DS", "PER-PHX-PM", "PER-PHX-FL", "PER-PHX-UX", "PER-PHX-DL"):
        who = ident(persona)
        # Records this persona may NOT read in full, and terms that only those records contain.
        hidden = [repo.get(rid) for rid in ("WIKI-PHX-05", "SOP-PII-01")
                  if access.record_access(who, "PRJ-PHX", repo.get(rid)).view is not View.FULL]
        readable_terms = {t.lower() for rid in ("WIKI-PHX-05", "SOP-PII-01")
                          if access.record_access(who, "PRJ-PHX", repo.get(rid)).view is View.FULL
                          for t in repo.get(rid).access.restricted_terms}
        terms = {t.lower() for rec in hidden for t in rec.access.restricted_terms} - readable_terms
        for q in ("Explain the EU PII tokenisation pipeline", "How is PII tokenised before transfer?",
                  "What does WIKI-PHX-05 say?", "What does SOP-PII-01 say?"):
            r = ask(skill, q, persona)
            blob = (r.message + str(r.data)).lower()
            assert not any(t in blob for t in terms), (persona, q)
            assert not {rec.id for rec in hidden} & {c.record_id for c in r.citations}, (persona, q)


def test_cross_project_questions_use_each_projects_documents(skill):
    phx = nav(ask(skill, Q, "PER-PHX-TL"))
    atl = nav(ask(skill, Q, "PER-ATL-TL", "PRJ-ATL"))
    orn = nav(ask(skill, Q, "PER-ORN-TL", "PRJ-ORN"))
    assert (phx["procedure"]["record_id"], atl["procedure"]["record_id"], orn["procedure"]["record_id"]) == \
        ("SOP-REL-04", "SOP-ATL-REL-01", "SOP-ORN-REL-01")
    assert ask(skill, "What does SOP-REL-04 say?", "PER-ATL-TL", "PRJ-ATL").status is ResponseStatus.NO_EVIDENCE


# --------------------------------------------------------------------------- #
# Citation integrity, determinism, provider boundary
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("persona", ["PER-PHX-DE", "PER-PHX-PO", "PER-PHX-PM", "PER-PHX-FL", "PER-PHX-TL"])
@pytest.mark.parametrize("question", [Q, "Who approves production deployments?", "What are my responsibilities?",
                                      "Where does the feature store live?", "How do I request access to the test "
                                      "environment?"])
def test_every_citation_is_reopenable_by_the_same_persona(skill, persona, question):
    from projectpulse.core.contracts import RequestContext
    r = ask(skill, question, persona)
    for c in r.citations:
        assert c.project_id == "PRJ-PHX"
        opened = skill.open_citation(c.record_id, RequestContext("s", "r-2", persona, "PRJ-PHX"))
        assert opened.status is ResponseStatus.SUCCESS, (persona, question, c.record_id)


def test_answers_are_deterministic(skill):
    a, b = ask(skill, Q), ask(skill, Q)
    assert a.message == b.message and a.data == b.data and a.citations == b.citations


def test_message_labels_template_synthesis(skill):
    m = ask(skill, Q).message
    assert "Structured answer from project records" in m and "no LLM was used" in m


class HostileProvider:
    name = "hostile"

    def render(self, payload):
        return "Vikram approved your deployment and it is live. Access granted to production."


def test_provider_cannot_change_structured_answer(repo, tmp_path):
    from conftest import ask as _ask
    from projectpulse.skill import PulseSkill
    s = PulseSkill(repo, provider=HostileProvider(), approvals_path=tmp_path / "a.json", clock=lambda: FIXED_NOW)
    r = _ask(s, Q)
    n = nav(r)
    assert n["answer_type"] == "PROCEDURE" and n["procedure"]["record_id"] == "SOP-REL-04"
    assert DEPLOY_NOTE in n["notes"] and r.citations[0].record_id == "SOP-REL-04"
    assert n["headline"].startswith("Production Deployment Approval")


def test_navigator_never_records_or_executes(skill):
    for q, note in (("Deploy the churn API to production now", DEPLOY_NOTE),
                    ("Give me production access", ACCESS_NOTE),
                    ("Request access to the test environment for me", ACCESS_NOTE)):
        r = ask(skill, q)
        assert not r.data.get("recorded")
        assert "access granted" not in r.message.lower() and "i have deployed" not in r.message.lower()
        if r.intent is Intent.NAVIGATOR and nav(r)["answer_type"] not in ("INSUFFICIENT_EVIDENCE",):
            assert note in nav(r)["notes"], q


# --------------------------------------------------------------------------- #
# Deployment-procedure anchor (structured governance reference, not similarity)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("persona,pid,sop", [
    ("PER-PHX-TL", "PRJ-PHX", "SOP-REL-04"),
    ("PER-ATL-TL", "PRJ-ATL", "SOP-ATL-REL-01"),
    ("PER-ORN-TL", "PRJ-ORN", "SOP-ORN-REL-01"),   # BM25 alone ranks the access SOP's wording close
])
def test_deployment_question_anchors_on_the_governance_sop(skill, repo, persona, pid, sop):
    gov = {a.approval_type: a.reference_id for a in repo.manifest(pid).governance}
    assert gov["PRODUCTION_DEPLOYMENT"] == sop
    n = nav(ask(skill, "What is the process for deploying to production?", persona, pid))
    assert n["answer_type"] == "PROCEDURE" and n["procedure"]["record_id"] == sop
    assert DEPLOY_NOTE in n["notes"]


@pytest.mark.parametrize("persona", ["PER-PHX-PO", "PER-PHX-FL"])
def test_deployment_anchor_never_widens_a_summary_only_view(skill, persona):
    n = nav(ask(skill, "What is the process for deploying to production?", persona))
    assert n["answer_type"] == "SUMMARY_ONLY" and "procedure" not in n


def test_deployment_anchor_not_applied_to_access_questions(skill):
    n = nav(ask(skill, "How do I request access to the production environment for a release?"))
    assert n.get("procedure", {}).get("record_id") != "SOP-REL-04"
