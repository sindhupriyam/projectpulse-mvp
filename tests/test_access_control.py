"""Resource/action RBAC and record-level rules (Phase 2, part O: RBAC)."""

from __future__ import annotations

import dataclasses

import pytest
from test_identity_and_commands import StubRepo

from projectpulse.core.access_control import AccessControlService, Reason, View, public_denial_message
from projectpulse.models import Action, Classification, Summary

ALL_ACTIONS = tuple(Action)


# --------------------------------------------------------------------------- #
# Exhaustive sweep: every persona x every resource x every action
# --------------------------------------------------------------------------- #


def test_every_role_matches_the_matrix_on_its_home_project(repo, resolver, access):
    checked = 0
    for persona in repo.personas:
        ident = resolver.resolve(persona.id)
        for res in repo.permission_matrix.resources:
            granted = set(res.grants.get(ident.role_id, ()))
            for act in ALL_ACTIONS:
                d = access.check(ident, persona.project_id, res.id, act)
                assert d.allowed == (act in granted), (persona.id, res.id, act)
                assert d.reason is (Reason.ALLOWED if d.allowed else Reason.NO_GRANT)
                checked += 1
    assert checked == len(repo.personas) * len(repo.permission_matrix.resources) * len(ALL_ACTIONS)


def test_no_persona_has_any_grant_outside_its_memberships(repo, resolver, access):
    for persona in repo.personas:
        ident = resolver.resolve(persona.id)
        for pid in set(repo.project_ids()) - set(ident.authorised_project_ids):
            for res in repo.permission_matrix.resources:
                assert access.granted_actions(ident, pid, res.id) == frozenset()
                d = access.check(ident, pid, res.id, Action.READ_FULL)
                assert not d.allowed and d.reason in (Reason.NOT_A_MEMBER, Reason.ROLE_NOT_PROVISIONED)


def test_factory_lead_is_member_of_exactly_authorised_projects(resolver, access):
    helen = resolver.resolve("PER-PHX-FL")
    assert access.membership(helen, "PRJ-PHX").allowed and access.membership(helen, "PRJ-ATL").allowed
    assert access.membership(helen, "PRJ-ORN").reason is Reason.NOT_A_MEMBER


# --------------------------------------------------------------------------- #
# Unknown inputs and deny-by-default
# --------------------------------------------------------------------------- #


def test_unknown_action_and_resource(ident, access):
    karthik = ident("PER-PHX-DE")
    assert access.check(karthik, "PRJ-PHX", "sop.release", "delete").reason is Reason.UNKNOWN_ACTION
    assert access.check(karthik, "PRJ-PHX", "sop.release", "full_access").reason is Reason.UNKNOWN_ACTION
    assert access.check(karthik, "PRJ-PHX", "secrets.vault", "read_full").reason is Reason.UNKNOWN_RESOURCE
    assert access.granted_actions(karthik, "PRJ-PHX", "secrets.vault") == frozenset()


@pytest.mark.parametrize("project", [None, "", "PRJ-NOPE"])
def test_missing_or_unknown_project(ident, access, project):
    d = access.check(ident("PER-PHX-DE"), project, "sop.release", "read_full")
    assert not d.allowed and d.reason in (Reason.NO_PROJECT, Reason.UNKNOWN_PROJECT)


def test_no_identity_is_denied(access):
    assert not access.check(None, "PRJ-PHX", "project.overview", "read_full").allowed


def test_role_absent_from_resource_is_denied(ident, access):
    assert access.check(ident("PER-PHX-UX"), "PRJ-PHX", "export.check", "execute_check").reason is Reason.NO_GRANT
    assert access.check(ident("PER-PHX-PM"), "PRJ-PHX", "architecture", "read_full").reason is Reason.NO_GRANT


def test_denial_message_is_generic():
    msg = public_denial_message()
    for word in ("PRJ-", "SOP-", "ROLE-", "NOT_A_MEMBER", "NO_GRANT", "Atlas", "Orion"):
        assert word not in msg


# --------------------------------------------------------------------------- #
# Reads vs actions; requesting vs approving
# --------------------------------------------------------------------------- #


def test_reading_does_not_grant_actions(ident, access):
    de = ident("PER-PHX-DE")
    assert access.check(de, "PRJ-PHX", "export.policy", "read_full").allowed
    assert not access.check(de, "PRJ-PHX", "export.approval", "approve").allowed
    assert access.check(de, "PRJ-PHX", "env.prod", "read_full").allowed
    assert not access.check(de, "PRJ-PHX", "deployment.approval", "approve").allowed
    co = ident("PER-PHX-CO")
    assert access.check(co, "PRJ-PHX", "sop.data_handling", "read_full").allowed
    assert not access.check(co, "PRJ-PHX", "deployment.approval", "approve").allowed


def test_checking_is_not_approving(ident, access):
    for pid in ("PER-PHX-PO", "PER-PHX-DE", "PER-PHX-PA", "PER-PHX-TL"):
        i = ident(pid)
        assert access.check(i, "PRJ-PHX", "export.check", "execute_check").allowed
        assert not access.check(i, "PRJ-PHX", "export.approval", "approve").allowed


@pytest.mark.parametrize("resource,requesters,approvers", [
    ("export.approval", {"ROLE-DE", "ROLE-DS", "ROLE-DL", "ROLE-TL"}, {"ROLE-CO"}),
    ("deployment.approval", {"ROLE-DE", "ROLE-DS", "ROLE-FSD", "ROLE-DL"}, {"ROLE-TL"}),
])
def test_request_vs_approve(repo, resolver, access, resource, requesters, approvers):
    for persona in [p for p in repo.personas if p.project_id == "PRJ-PHX"]:
        i = resolver.resolve(persona.id)
        assert access.check(i, "PRJ-PHX", resource, "request_approval").allowed == (i.role_id in requesters)
        assert access.check(i, "PRJ-PHX", resource, "approve").allowed == (i.role_id in approvers)
    assert not requesters & approvers


def test_tech_lead_vs_architect(ident, access):
    tl, pa = ident("PER-PHX-TL"), ident("PER-PHX-PA")
    assert access.check(tl, "PRJ-PHX", "kb.entries", "approve_kb_update").allowed
    assert access.check(tl, "PRJ-PHX", "deployment.approval", "approve").allowed
    assert not access.check(pa, "PRJ-PHX", "kb.entries", "approve_kb_update").allowed
    assert not access.check(pa, "PRJ-PHX", "deployment.approval", "approve").allowed


def test_take_quiz_is_separate_from_reading_results(ident, access):
    pm = ident("PER-PHX-PM")
    assert not access.check(pm, "PRJ-PHX", "handover.quiz", "take_quiz").allowed
    assert access.check(pm, "PRJ-PHX", "handover.quiz_results", "read_direct_reports").allowed
    de = ident("PER-PHX-DE")
    assert access.check(de, "PRJ-PHX", "handover.quiz", "take_quiz").allowed
    assert not access.check(de, "PRJ-PHX", "handover.quiz_results", "read_aggregate").allowed


# --------------------------------------------------------------------------- #
# Record-level rules
# --------------------------------------------------------------------------- #


def test_read_own_enforces_ownership(repo, ident, access):
    karthik = ident("PER-PHX-DE")
    own = access.record_access(karthik, "PRJ-PHX", repo.get("OBP-PHX-KARTHIK-S"))
    other = access.record_access(karthik, "PRJ-PHX", repo.get("OBP-PHX-OLIVER-GRANT"))
    assert own.view is View.FULL
    assert other.view is View.NONE and other.reason is Reason.NOT_OWNER


def test_read_direct_reports_uses_manager_relationship(repo, ident, access):
    daniel = ident("PER-PHX-PM")
    for rid in ("OBP-PHX-KARTHIK-S", "OBP-PHX-OLIVER-GRANT"):
        assert access.record_access(daniel, "PRJ-PHX", repo.get(rid)).view is View.FULL
    # Re-point Oliver to another manager: Daniel loses access to that record only.
    emps = dict(repo.employees)
    emps["EMP-OLIVER-GRANT"] = dataclasses.replace(emps["EMP-OLIVER-GRANT"], manager_id="EMP-VIKRAM-MENON")
    acc = AccessControlService(StubRepo(repo, employees=emps))
    assert acc.record_access(daniel, "PRJ-PHX", repo.get("OBP-PHX-KARTHIK-S")).view is View.FULL
    lost = acc.record_access(daniel, "PRJ-PHX", repo.get("OBP-PHX-OLIVER-GRANT"))
    assert lost.view is View.NONE and lost.reason is Reason.NOT_DIRECT_REPORT


def test_personal_records_hidden_from_other_roles(repo, ident, access):
    for pid in ("PER-PHX-TL", "PER-PHX-DL", "PER-PHX-FL", "PER-PHX-CO"):
        assert access.record_access(ident(pid), "PRJ-PHX", repo.get("OBP-PHX-KARTHIK-S")).view is View.NONE


def test_summary_only_gets_summary_record(repo, ident, access):
    po = access.record_access(ident("PER-PHX-PO"), "PRJ-PHX", repo.get("SOP-REL-04"))
    assert po.view is View.SUMMARY and isinstance(po.summary, Summary)
    assert po.summary.summarises_id == "SOP-REL-04"
    dl = access.record_access(ident("PER-PHX-DL"), "PRJ-PHX", repo.get("WIKI-PHX-05"))
    assert dl.view is View.SUMMARY and dl.summary.id == "SUM-PHX-035"


def test_summary_records_are_never_directly_viewable(repo, ident, access):
    for pid in ("PER-PHX-DE", "PER-PHX-PO", "PER-PHX-TL"):
        assert access.record_access(ident(pid), "PRJ-PHX", repo.get("SUM-PHX-035")).view is View.NONE


def test_field_allowlist_view_and_restricted_exclusion(repo, ident, access):
    de = ident("PER-PHX-DE")
    risk = next(iter(repo.collection("PRJ-PHX", "risks_issues")))
    ra = access.record_access(de, "PRJ-PHX", risk)
    assert ra.view is View.FIELDS and ra.fields == access.resource("risks").summary_fields
    restricted = dataclasses.replace(risk, classification=Classification.RESTRICTED)
    assert access.record_access(de, "PRJ-PHX", restricted).view is View.NONE


def test_aggregate_only_never_yields_records(repo, ident, access):
    helen = ident("PER-PHX-FL")
    for cname in ("work_items", "incidents", "releases", "risks_issues", "transcripts", "architecture_docs",
                  "onboarding_progress", "kb_entries", "data_contracts", "export_rules"):
        for rec in repo.collection("PRJ-PHX", cname):
            assert access.record_access(helen, "PRJ-PHX", rec).view is View.NONE, rec.id


def test_people_manager_gets_no_restricted_technical_or_compliance_detail(repo, ident, access):
    pm = ident("PER-PHX-PM")
    for cname in ("architecture_docs", "transcripts", "data_contracts", "export_rules", "incidents"):
        for rec in repo.collection("PRJ-PHX", cname):
            assert access.record_access(pm, "PRJ-PHX", rec).view is View.NONE, rec.id
    for rec in repo.collection("PRJ-PHX", "policies"):
        assert access.record_access(pm, "PRJ-PHX", rec).view in (View.NONE, View.SUMMARY), rec.id
    for rec in repo.collection("PRJ-PHX", "onboarding_checklists"):
        assert access.record_access(pm, "PRJ-PHX", rec).view is View.FULL


def test_compliance_officer_sees_only_compliance_transcripts_as_summaries(repo, ident, access):
    co = ident("PER-PHX-CO")
    views = {t.id: access.record_access(co, "PRJ-PHX", t).view for t in repo.collection("PRJ-PHX", "transcripts")}
    assert {k for k, v in views.items() if v is not View.NONE} == {"TR-PHX-KT-03", "TR-PHX-KT-09"}
    assert {views["TR-PHX-KT-03"], views["TR-PHX-KT-09"]} == {View.SUMMARY}


def test_cross_project_record_is_denied(repo, ident, access):
    helen = ident("PER-PHX-FL")
    atlas_sop = next(iter(repo.collection("PRJ-ATL", "sops")))
    d = access.record_access(helen, "PRJ-PHX", atlas_sop)
    assert d.view is View.NONE and d.reason is Reason.CROSS_PROJECT
