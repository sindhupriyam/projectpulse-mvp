"""Positive checks on the real synthetic dataset: validity, volumes, the
preserved Phoenix Sprint 14 scenario, interconnected cross-source chains,
isolation, and the knowledge-gap fixture."""

from __future__ import annotations

import pytest

from projectpulse.data.repository import KnowledgeRepository
from projectpulse.data.validation import validate_dataset
from projectpulse.models import ExportDecision, ReleaseStatus, WorkItemState


@pytest.fixture(scope="module")
def repo() -> KnowledgeRepository:
    return KnowledgeRepository.load()


def test_dataset_is_valid(data_root):
    report = validate_dataset(data_root)
    assert report.ok, "\n".join(str(i) for i in report.issues)


# --------------------------------------------------------------------------- #
# Volumes (Phoenix targets from the Phase 1 brief)
# --------------------------------------------------------------------------- #

PHX_TARGETS = {
    "raci": (20, 25), "sops": (12, 15), "policies": (6, 8), "work_items": (30, 40), "transcripts": (8, 10),
    "architecture_docs": (8, 10), "decision_records": (5, 8), "risks_issues": (8, 12), "incidents": (5, 8),
    "data_contracts": (4, 6), "releases": (5, 8), "onboarding_checklists": (5, 8), "glossary": (25, 40),
    "kb_entries": (10, 15),
}


@pytest.mark.parametrize("collection", sorted(PHX_TARGETS))
def test_phoenix_volume(repo, collection):
    lo, hi = PHX_TARGETS[collection]
    n = len(repo.collection("PRJ-PHX", collection))
    assert lo <= n <= hi, f"{collection}: {n} not in [{lo}, {hi}]"


def test_phoenix_team_and_roles(repo):
    assert 15 <= len(repo.manifest("PRJ-PHX").memberships) <= 20
    assert len(repo.roles) == 11


def test_phoenix_work_items_span_three_sprints(repo):
    sprints = {w.sprint_id for w in repo.collection("PRJ-PHX", "work_items")}
    assert sprints == {"SPR-PHX-12", "SPR-PHX-13", "SPR-PHX-14"}


@pytest.mark.parametrize("pid", ["PRJ-PHX", "PRJ-ATL", "PRJ-ORN"])
def test_export_matrix_complete(repo, pid):
    m = repo.manifest(pid)
    rules = repo.collection(pid, "export_rules")
    assert len(rules) == len(m.data_tiers) * len(m.regions) ** 2
    decisions = {r.decision for r in rules}
    assert decisions == {ExportDecision.ALLOWED, ExportDecision.APPROVAL_REQUIRED, ExportDecision.BLOCKED}


# --------------------------------------------------------------------------- #
# Preserved CLAUDE.md demo scenario
# --------------------------------------------------------------------------- #

def test_sprint14_scenario(repo):
    g = repo.get
    assert repo.manifest("PRJ-PHX").current_sprint_id == "SPR-PHX-14"
    w12, w15, w18, w21 = g("WI-4012"), g("WI-4015"), g("WI-4018"), g("WI-4021")
    assert (w12.assignee_id, w12.state) == ("EMP-PRIYA-NAIR", WorkItemState.IN_PROGRESS)
    assert (w15.assignee_id, w15.state) == ("EMP-PRIYA-NAIR", WorkItemState.BLOCKED)
    assert "compliance sign-off" in w15.blocked_reason and "EU PII tokenisation" in w15.blocked_reason
    assert (w18.assignee_id, w18.state, w18.blocked_by) == ("EMP-RAHUL-SHARMA", WorkItemState.BLOCKED, ("WI-4015",))
    assert (w21.assignee_id, w21.state) == ("EMP-RAHUL-SHARMA", WorkItemState.DONE)
    assert all(w.sprint_id == "SPR-PHX-14" for w in (w12, w15, w18, w21))


def test_governance_scenario(repo):
    sop = repo.get("SOP-REL-04")
    assert (sop.approver_id, sop.sla_hours) == ("EMP-VIKRAM-MENON", 24)
    pol = repo.get("POL-EXP-09")
    assert (pol.approver_id, pol.sla_hours) == ("EMP-ANANYA-RAO", 48)
    roles = {m.employee_id: m.role_id for m in repo.manifest("PRJ-PHX").memberships}
    assert roles["EMP-VIKRAM-MENON"] == "ROLE-TL"
    assert roles["EMP-ANANYA-RAO"] == "ROLE-CO"
    assert roles["EMP-KARTHIK-S"] == "ROLE-DE"
    assert roles["EMP-PRIYA-NAIR"] == "ROLE-DE"
    assert roles["EMP-RAHUL-SHARMA"] == "ROLE-DS"


def test_default_persona_is_karthik_de_phoenix(repo):
    (default,) = [p for p in repo.personas if p.is_default]
    assert (default.employee_id, default.role_id, default.project_id) == ("EMP-KARTHIK-S", "ROLE-DE", "PRJ-PHX")


# --------------------------------------------------------------------------- #
# Interconnected cross-source scenarios
# --------------------------------------------------------------------------- #

def test_scenario_compliance_blocker_chain(repo):
    """ADO #4018 -> #4015 -> POL-EXP-09 -> Ananya Rao; KT, wiki, contract, checklist, KB all connect."""
    w18, w15 = repo.get("WI-4018"), repo.get("WI-4015")
    assert "WI-4015" in w18.blocked_by
    assert {"POL-EXP-09", "TR-PHX-KT-03", "WIKI-PHX-05", "DC-PHX-04", "EXR-PHX-T3-EU-IN"} <= set(w15.related_ids)
    rule = repo.get("EXR-PHX-T3-EU-IN")
    assert rule.decision is ExportDecision.APPROVAL_REQUIRED
    assert (rule.policy_id, rule.approver_id, rule.sla_hours) == ("POL-EXP-09", "EMP-ANANYA-RAO", 48)
    contract = repo.get("DC-PHX-01")
    assert {f.name for f in contract.fields if f.pii} == {"full_name", "email", "phone", "postcode"}
    kt = repo.get("TR-PHX-KT-03")
    assert any(s.kind.value == "GOTCHA" for s in kt.segments)
    assert any("WI-4015" in s.refs for s in kt.segments)
    chk = repo.get("CHK-PHX-DE")
    refs = {r for item in chk.items for r in item.refs}
    assert {"SOP-PII-01", "TR-PHX-KT-03", "POL-EXP-09"} <= refs
    kb = repo.get("KB-PHX-004")
    assert "POL-EXP-09" in kb.related_ids


def test_scenario_release_approval_chain(repo):
    rel = repo.get("REL-PHX-2026.12.1")
    assert rel.status is ReleaseStatus.PENDING_APPROVAL and rel.approved_by_id is None
    assert rel.approval_reference_id == "SOP-REL-04"
    assert "WI-4027" in rel.work_item_ids
    inc = repo.get("INC-PHX-2026-004")
    assert "SOP-REL-04" in inc.related_ids
    assert any("INC-PHX-2026-004" in s.refs for s in repo.get("TR-PHX-KT-07").segments)


def test_scenario_ingestion_gotcha_chain(repo):
    kt2 = repo.get("TR-PHX-KT-02")
    gotcha_refs = {r for s in kt2.segments if s.kind.value == "GOTCHA" for r in s.refs}
    assert {"SOP-ING-01", "KB-PHX-002", "INC-PHX-2026-001", "WI-4016"} <= gotcha_refs
    assert "INC-PHX-2026-001" in repo.get("KB-PHX-006").related_ids


def test_us_restricted_pii_always_blocked(repo):
    for r in repo.collection("PRJ-PHX", "export_rules"):
        if r.data_tier == "T3" and "US" in (r.source_region, r.target_region):
            assert r.decision is ExportDecision.BLOCKED, r.id


def test_no_rule_represents_an_approved_transfer(repo):
    for pid in repo.project_ids():
        for r in repo.collection(pid, "export_rules"):
            assert r.decision.value != "APPROVED"
            if r.decision is ExportDecision.APPROVAL_REQUIRED:
                assert r.approver_id and r.sla_hours


# --------------------------------------------------------------------------- #
# Isolation & provisioning
# --------------------------------------------------------------------------- #

def test_provisioning_gaps(repo):
    atl = set(repo.manifest("PRJ-ATL").provisioned_role_ids)
    orn = set(repo.manifest("PRJ-ORN").provisioned_role_ids)
    assert {"ROLE-FSD", "ROLE-UX"}.isdisjoint(atl)
    assert {"ROLE-DE", "ROLE-DS"}.isdisjoint(orn)
    assert len(repo.manifest("PRJ-PHX").provisioned_role_ids) == 11


def test_factory_lead_membership_is_explicit(repo):
    def members(pid):
        return {m.employee_id for m in repo.manifest(pid).memberships}
    assert "EMP-HELEN-BROOKS" in members("PRJ-PHX") and "EMP-HELEN-BROOKS" in members("PRJ-ATL")
    assert "EMP-HELEN-BROOKS" not in members("PRJ-ORN")


def test_projects_use_distinct_ids_and_people(repo):
    ids = {pid: {r.id for r in repo.searchable_records(pid)} for pid in repo.project_ids()}
    assert ids["PRJ-PHX"].isdisjoint(ids["PRJ-ATL"]) and ids["PRJ-ATL"].isdisjoint(ids["PRJ-ORN"])
    phx = {m.employee_id for m in repo.manifest("PRJ-PHX").memberships}
    orn = {m.employee_id for m in repo.manifest("PRJ-ORN").memberships}
    assert phx.isdisjoint(orn)


def test_every_record_is_synthetic_with_simulated_source(repo):
    for pid in repo.project_ids():
        for r in [repo.manifest(pid), *repo.searchable_records(pid)]:
            assert r.synthetic is True
            assert r.source.locator.startswith("sim://")


# --------------------------------------------------------------------------- #
# Knowledge gap
# --------------------------------------------------------------------------- #

def test_knowledge_gap_not_answerable_from_initial_kb(repo):
    (gap,) = repo.knowledge_gap_fixtures("PRJ-PHX")
    assert gap.expected_initial_result == "NO_KB_MATCH"
    assert repo.get(gap.proposed_kb_entry_id) is None
    assert gap.id not in {r.id for r in repo.searchable_records("PRJ-PHX")}
    corpus = " ".join(
        str(v) for r in repo.searchable_records("PRJ-PHX") for v in vars(r).values()
    ).lower()
    for fp in gap.answer_fingerprints:
        assert fp.lower() in gap.response.text.lower()
        assert fp.lower() not in corpus, fp


def test_knowledge_gap_context_exists(repo):
    (gap,) = repo.knowledge_gap_fixtures("PRJ-PHX")
    for rid in gap.context_record_ids:
        assert repo.get(rid) is not None and repo.get(rid).project_id == "PRJ-PHX"
    assert gap.routed_to_id == "EMP-VIKRAM-MENON"
    assert repo.knowledge_gap_fixtures("PRJ-ORN") == ()
