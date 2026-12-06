"""Data-level checks that the permission matrix encodes the approved RBAC
decisions (A1-A13). Enforcement itself is Phase 2."""

from __future__ import annotations

import pytest

from projectpulse.data.repository import KnowledgeRepository
from projectpulse.models import Action, SummaryStrategy

ALL_ROLES = {f"ROLE-{c}" for c in ("DE", "DS", "FSD", "UX", "PA", "DL", "PO", "PM", "FL", "TL", "CO")}
OPEN_RESOURCES = {"project.overview", "raci", "escalation", "glossary"}


@pytest.fixture(scope="module")
def matrix():
    repo = KnowledgeRepository.load()
    return {r.id: r for r in repo.permission_matrix.resources}


@pytest.fixture(scope="module")
def roles():
    return KnowledgeRepository.load().roles


def holders(matrix, action):
    return {(res, role) for res, r in matrix.items() for role, acts in r.grants.items() if action in acts}


def test_eleven_roles_including_tl_and_co(roles):
    assert set(roles) == ALL_ROLES
    assert roles["ROLE-TL"].name == "Tech Lead" and roles["ROLE-CO"].name == "Compliance Officer"


def test_matrix_is_signed_off():
    m = KnowledgeRepository.load().permission_matrix
    assert (m.version, m.status) == ("1.1", "APPROVED")   # v1.1: Phase 6 update_own_onboarding_progress


def test_tech_lead_and_architect_are_distinct(matrix):
    pa = {(res, a) for res, r in matrix.items() for a in r.grants.get("ROLE-PA", ())}
    tl = {(res, a) for res, r in matrix.items() for a in r.grants.get("ROLE-TL", ())}
    assert pa != tl
    assert ("deployment.approval", Action.APPROVE) in tl and ("deployment.approval", Action.APPROVE) not in pa
    assert ("kb.entries", Action.APPROVE_KB_UPDATE) in tl and ("kb.entries", Action.APPROVE_KB_UPDATE) not in pa


def test_only_tech_lead_approves_deployments_and_kb(matrix):
    assert holders(matrix, Action.APPROVE_KB_UPDATE) == {("kb.entries", "ROLE-TL")}
    assert ("deployment.approval", "ROLE-TL") in holders(matrix, Action.APPROVE)


def test_only_compliance_officer_approves_transfers(matrix):
    approvers = {role for res, role in holders(matrix, Action.APPROVE) if res.startswith("export")}
    assert approvers == {"ROLE-CO"}


def test_product_owner_can_check_but_not_approve(matrix):
    po = {res: set(r.grants.get("ROLE-PO", ())) for res, r in matrix.items()}
    assert Action.EXECUTE_CHECK in po["export.check"]
    assert po["export.policy"] == {Action.READ_SUMMARY}
    assert not po["export.approval"]
    assert all(Action.APPROVE not in acts for acts in po.values())


def test_check_never_implies_approval(matrix):
    check = matrix["export.check"]
    assert all(set(a) == {Action.EXECUTE_CHECK} for a in check.grants.values())
    assert any("never grants" in n for n in check.notes)


def test_environment_sops_grant_reading_only(matrix):
    read_actions = {Action.READ_FULL, Action.READ_SUMMARY}
    for rid in ("env.nonprod", "env.prod"):
        for acts in matrix[rid].grants.values():
            assert set(acts) <= read_actions
        assert any("does not grant" in n for n in matrix[rid].notes)


def test_factory_lead_aggregate_only(matrix):
    for res, r in matrix.items():
        acts = set(r.grants.get("ROLE-FL", ()))
        if Action.READ_FULL in acts:
            assert res in OPEN_RESOURCES, res
    for res in ("handover.transcripts", "architecture.restricted", "sop.data_handling", "export.policy",
                "export.rules", "handover.quiz_results", "onboarding.progress", "kb.entries"):
        assert "ROLE-FL" not in matrix[res].grants, res
    assert set(matrix["sprint.items"].grants["ROLE-FL"]) == {Action.READ_AGGREGATE}
    assert set(matrix["portfolio.aggregate"].grants) == {"ROLE-FL"}


def test_people_manager_scope(matrix):
    pm = {res: set(r.grants.get("ROLE-PM", ())) for res, r in matrix.items()}
    assert pm["onboarding.progress"] == {Action.READ_DIRECT_REPORTS}
    assert pm["handover.quiz_results"] == {Action.READ_DIRECT_REPORTS}
    assert pm["knowledge_gap"] == {Action.READ_SUMMARY}
    assert pm["sprint.blockers"] == {Action.READ_SUMMARY}
    for res in ("sop.data_handling", "architecture.restricted", "architecture", "export.policy", "export.rules",
                "handover.transcripts", "env.prod", "data_contracts", "sop.engineering"):
        assert not pm[res], res


def test_quiz_results_individual_exposure_minimised(matrix):
    g = matrix["handover.quiz_results"].grants
    assert all(Action.READ_FULL not in a for a in g.values())
    assert {r for r, a in g.items() if Action.READ_OWN in a} == {"ROLE-DE", "ROLE-DS", "ROLE-FSD", "ROLE-UX"}
    assert {r for r, a in g.items() if Action.READ_DIRECT_REPORTS in a} == {"ROLE-PM"}
    for lead in ("ROLE-TL", "ROLE-DL", "ROLE-PA"):
        assert set(g[lead]) == {Action.READ_AGGREGATE}


def test_summary_level_resources_use_sanitised_strategy(matrix):
    for res, r in matrix.items():
        if any(Action.READ_SUMMARY in a for a in r.grants.values()):
            assert r.summary_strategy in (SummaryStrategy.SUMMARY_RECORD, SummaryStrategy.FIELD_ALLOWLIST), res


def test_every_record_resource_exists(matrix):
    repo = KnowledgeRepository.load()
    for pid in repo.project_ids():
        for rec in [repo.manifest(pid), *repo.searchable_records(pid)]:
            assert rec.access.resource in matrix


def test_principles_state_deny_by_default_and_project_scope():
    text = " ".join(KnowledgeRepository.load().permission_matrix.principles).lower()
    assert "deny by default" in text and "project-scoped" in text
    assert "never retrieved and summarised by an llm" in text


# --------------------------------------------------------------------------- #
# Final sign-off decisions (Phase 2, A1-A7)
# --------------------------------------------------------------------------- #

def test_take_quiz_is_separate_from_reading_results(matrix):
    assert {res for res, _ in holders(matrix, Action.TAKE_QUIZ)} == {"handover.quiz"}
    assert all(Action.TAKE_QUIZ not in a for a in matrix["handover.quiz_results"].grants.values())


def test_architect_gets_aggregate_readiness_and_gap_statistics_only(matrix):
    assert set(matrix["handover.quiz_results"].grants["ROLE-PA"]) == {Action.READ_AGGREGATE}
    assert set(matrix["knowledge_gap"].grants["ROLE-PA"]) == {Action.SUBMIT_KNOWLEDGE_GAP, Action.READ_AGGREGATE}


def test_compliance_officer_reads_only_compliance_transcript_summaries(matrix):
    assert "ROLE-CO" not in matrix["handover.transcripts"].grants
    assert set(matrix["handover.transcripts.compliance"].grants["ROLE-CO"]) == {Action.READ_SUMMARY}
    repo = KnowledgeRepository.load()
    flagged = {t.id for pid in repo.project_ids() for t in repo.collection(pid, "transcripts")
               if t.access.resource == "handover.transcripts.compliance"}
    assert flagged == {"TR-PHX-KT-03", "TR-PHX-KT-09", "TR-ATL-KT-02"}


def test_request_approval_is_separate_from_approval(matrix):
    def with_action(res, action):
        return {r for r, a in matrix[res].grants.items() if action in a}
    assert with_action("export.approval", Action.REQUEST_APPROVAL) == {"ROLE-DE", "ROLE-DS", "ROLE-DL", "ROLE-TL"}
    assert with_action("deployment.approval", Action.REQUEST_APPROVAL) == {"ROLE-DE", "ROLE-DS", "ROLE-FSD", "ROLE-DL"}
    assert with_action("export.approval", Action.APPROVE) == {"ROLE-CO"}
    assert with_action("deployment.approval", Action.APPROVE) == {"ROLE-TL"}
    for res in ("export.approval", "deployment.approval"):
        for acts in matrix[res].grants.values():
            assert not {Action.REQUEST_APPROVAL, Action.APPROVE} <= set(acts)


def test_factory_lead_high_level_summaries_only(matrix):
    for res in ("sop.general", "sop.release", "policy.general"):
        assert set(matrix[res].grants["ROLE-FL"]) == {Action.READ_SUMMARY}


def test_people_manager_reads_checklist_templates(matrix):
    assert set(matrix["onboarding.checklists"].grants["ROLE-PM"]) == {Action.READ_FULL}
