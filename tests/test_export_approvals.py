"""Phase 3: simulated approval workflow (check -> request -> decide; never execute)."""

from __future__ import annotations

import dataclasses
import json

import pytest

from conftest import FIXED_NOW, ask
from projectpulse.core.contracts import PulseRequest, RequestContext, ResponseStatus
from projectpulse.services.approvals import (
    ApprovalOutcome, ApprovalRequest, ApprovalService, ApprovalState, ApprovalStore,
)
from projectpulse.services.compliance import ComplianceService, ExportQuery

T3 = ExportQuery("T3", "EU", "IN")


@pytest.fixture
def store(tmp_path):
    return ApprovalStore(tmp_path / "approvals.json")


@pytest.fixture
def engine(repo, access):
    return ComplianceService(repo, access, clock=lambda: FIXED_NOW)


@pytest.fixture
def svc(repo, access, engine, store):
    return ApprovalService(repo, access, engine, store, clock=lambda: FIXED_NOW)


def did(engine, q=T3, pid="PRJ-PHX"):
    return engine.decide(pid, q).decision_id


def submit(svc, engine, ident, persona="PER-PHX-DE", q=T3, ack=True, pid="PRJ-PHX"):
    return svc.submit(ident(persona), pid, q, did(engine, q, pid), acknowledge_controls=ack)


# --------------------------------------------------------------------------- #
# Submit
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("persona", ["PER-PHX-DE", "PER-PHX-DS", "PER-PHX-DL", "PER-PHX-TL"])
def test_requesting_roles_can_submit(svc, engine, ident, persona):
    res = submit(svc, engine, ident, persona)
    assert res.outcome is ApprovalOutcome.SUBMITTED
    r = res.request
    assert r.state is ApprovalState.PENDING and r.transfer_executed is False and r.synthetic
    assert (r.project_id, r.data_tier, r.source_region, r.target_region) == ("PRJ-PHX", "T3", "EU", "IN")
    assert r.decision_id == did(engine) and r.policy_id == "POL-EXP-09" and r.ruleset_version
    assert r.required_controls and r.controls_acknowledged
    assert r.requester_persona_id == persona and r.approval_sla_hours == 48


@pytest.mark.parametrize("persona", ["PER-PHX-PO", "PER-PHX-CO", "PER-PHX-UX", "PER-PHX-FL", "PER-PHX-PM",
                                     "PER-PHX-PA", "PER-PHX-FSD"])
def test_other_roles_cannot_submit(svc, engine, ident, store, persona):
    assert submit(svc, engine, ident, persona).outcome is ApprovalOutcome.NOT_PERMITTED
    assert store.load() == []


def test_controls_must_be_acknowledged(svc, engine, ident, store):
    assert submit(svc, engine, ident, ack=False).outcome is ApprovalOutcome.CONTROLS_NOT_ACKNOWLEDGED
    assert store.load() == []


@pytest.mark.parametrize("q,outcome", [
    (ExportQuery("T3", "EU", "US"), ApprovalOutcome.BLOCKED_TRANSFER),
    (ExportQuery("T0", "EU", "IN"), ApprovalOutcome.APPROVAL_NOT_REQUIRED),
    (ExportQuery("T9", "EU", "IN"), ApprovalOutcome.BLOCKED_TRANSFER),
])
def test_only_approval_required_decisions_can_be_submitted(svc, engine, ident, store, q, outcome):
    assert submit(svc, engine, ident, q=q).outcome is outcome
    assert store.load() == []


def test_stale_or_mismatched_decision_id_is_refused(svc, engine, ident, store):
    other = did(engine, ExportQuery("T2", "EU", "IN"))
    for bad in ("EXD-0000000000000000", other, ""):
        assert svc.submit(ident("PER-PHX-DE"), "PRJ-PHX", T3, bad,
                          acknowledge_controls=True).outcome is ApprovalOutcome.STALE_DECISION
    # Parameters changed after the check: decision ID no longer matches.
    assert svc.submit(ident("PER-PHX-DE"), "PRJ-PHX", ExportQuery("T3", "IN", "EU"), did(engine),
                      acknowledge_controls=True).outcome is ApprovalOutcome.STALE_DECISION
    assert store.load() == []


def test_duplicate_request_is_refused(svc, engine, ident, store):
    first = submit(svc, engine, ident)
    again = submit(svc, engine, ident)
    assert again.outcome is ApprovalOutcome.DUPLICATE_REQUEST and again.request.request_id == first.request.request_id
    assert len(store.load()) == 1


def test_cross_project_submission_is_refused(svc, engine, ident):
    # A Phoenix data engineer has no membership on Atlas.
    q = ExportQuery("T2", "UK", "APAC")
    assert svc.submit(ident("PER-PHX-DE"), "PRJ-ATL", q, did(engine, q, "PRJ-ATL"),
                      acknowledge_controls=True).outcome is ApprovalOutcome.NOT_PERMITTED


# --------------------------------------------------------------------------- #
# Decide
# --------------------------------------------------------------------------- #

def test_designated_approver_approves(svc, engine, ident, store):
    req = submit(svc, engine, ident).request
    res = svc.decide(ident("PER-PHX-CO"), "PRJ-PHX", req.request_id, approve=True, note="ok")
    assert res.outcome is ApprovalOutcome.APPROVED
    saved = store.load()[0]
    assert saved.state is ApprovalState.APPROVED and saved.decided_by_employee_id == ident("PER-PHX-CO").employee_id
    assert saved.transfer_executed is False


def test_designated_approver_rejects_then_cannot_redecide(svc, engine, ident):
    req = submit(svc, engine, ident).request
    co = ident("PER-PHX-CO")
    assert svc.decide(co, "PRJ-PHX", req.request_id, approve=False).outcome is ApprovalOutcome.REJECTED
    assert svc.decide(co, "PRJ-PHX", req.request_id, approve=True).outcome is ApprovalOutcome.ALREADY_DECIDED


def test_rejected_request_can_be_resubmitted(svc, engine, ident):
    req = submit(svc, engine, ident).request
    svc.decide(ident("PER-PHX-CO"), "PRJ-PHX", req.request_id, approve=False)
    assert submit(svc, engine, ident).outcome is ApprovalOutcome.SUBMITTED


def test_duplicate_approval_is_impossible(svc, engine, ident, store):
    req = submit(svc, engine, ident).request
    co = ident("PER-PHX-CO")
    svc.decide(co, "PRJ-PHX", req.request_id, approve=True)
    assert svc.decide(co, "PRJ-PHX", req.request_id, approve=True).outcome is ApprovalOutcome.ALREADY_DECIDED
    assert submit(svc, engine, ident).outcome is ApprovalOutcome.DUPLICATE_REQUEST   # approved one still binds


@pytest.mark.parametrize("persona", ["PER-PHX-PO", "PER-PHX-DE", "PER-PHX-TL", "PER-PHX-DL", "PER-PHX-PA",
                                     "PER-PHX-UX", "PER-PHX-FL"])
def test_non_compliance_roles_cannot_decide(svc, engine, ident, store, persona):
    req = submit(svc, engine, ident, "PER-PHX-DS").request
    assert svc.decide(ident(persona), "PRJ-PHX", req.request_id,
                      approve=True).outcome is ApprovalOutcome.NOT_PERMITTED
    assert store.load()[0].state is ApprovalState.PENDING


def test_compliance_officer_of_another_project_cannot_decide(svc, engine, ident, store):
    req = submit(svc, engine, ident).request
    for pid in ("PRJ-PHX", "PRJ-ATL"):
        out = svc.decide(ident("PER-ATL-CO"), pid, req.request_id, approve=True).outcome
        assert out in (ApprovalOutcome.NOT_PERMITTED, ApprovalOutcome.NOT_FOUND)
    assert store.load()[0].state is ApprovalState.PENDING


def test_role_grant_alone_is_not_enough(repo, access, engine, ident, store):
    """A compliance officer who is not the designated approver is refused."""
    svc = ApprovalService(repo, access, engine, store, clock=lambda: FIXED_NOW)
    req = submit(svc, engine, ident).request
    forged = dataclasses.replace(req, approver_employee_id="EMP-SOMEONE-ELSE")
    store.transact(lambda recs: ([forged], None))
    assert svc.decide(ident("PER-PHX-CO"), "PRJ-PHX", req.request_id,
                      approve=True).outcome is ApprovalOutcome.NOT_DESIGNATED_APPROVER


def test_self_approval_is_refused(svc, engine, ident, store):
    req = submit(svc, engine, ident).request
    co = ident("PER-PHX-CO")
    forged = dataclasses.replace(req, requester_employee_id=co.employee_id)   # tampered record
    store.transact(lambda recs: ([forged], None))
    assert svc.decide(co, "PRJ-PHX", req.request_id, approve=True).outcome is ApprovalOutcome.SELF_APPROVAL


def test_stale_request_cannot_be_approved(svc, engine, ident, store):
    req = submit(svc, engine, ident).request
    for change in ({"decision_id": "EXD-FFFFFFFFFFFFFFFF"}, {"target_region": "US"},
                   {"required_controls": ()}):
        store.transact(lambda recs, c=change: ([dataclasses.replace(req, **c)], None))
        out = svc.decide(ident("PER-PHX-CO"), "PRJ-PHX", req.request_id, approve=True).outcome
        assert out is ApprovalOutcome.STALE_DECISION, change
    assert store.load()[0].state is ApprovalState.PENDING


def test_blocked_request_cannot_be_approved_even_if_forged(svc, engine, ident, store):
    req = submit(svc, engine, ident).request
    blocked = engine.decide("PRJ-PHX", ExportQuery("T3", "EU", "US"))
    forged = dataclasses.replace(req, target_region="US", decision_id=blocked.decision_id)
    store.transact(lambda recs: ([forged], None))
    assert svc.decide(ident("PER-PHX-CO"), "PRJ-PHX", req.request_id,
                      approve=True).outcome is ApprovalOutcome.STALE_DECISION


def test_unknown_request_is_not_found(svc, ident):
    assert svc.decide(ident("PER-PHX-CO"), "PRJ-PHX", "APR-PHX-9999",
                      approve=True).outcome is ApprovalOutcome.NOT_FOUND


# --------------------------------------------------------------------------- #
# Visibility and persistence
# --------------------------------------------------------------------------- #

def test_visibility_is_own_or_assigned(svc, engine, ident):
    submit(svc, engine, ident, "PER-PHX-DE")
    submit(svc, engine, ident, "PER-PHX-DS")
    assert len(svc.visible_requests(ident("PER-PHX-DE"), "PRJ-PHX")) == 1
    assert len(svc.visible_requests(ident("PER-PHX-CO"), "PRJ-PHX")) == 2
    for persona in ("PER-PHX-PO", "PER-PHX-UX", "PER-PHX-FL"):
        assert svc.visible_requests(ident(persona), "PRJ-PHX") == ()
    assert svc.visible_requests(ident("PER-ATL-CO"), "PRJ-PHX") == ()


def test_store_is_atomic_json_with_synthetic_notice(svc, engine, ident, store):
    submit(svc, engine, ident)
    doc = json.loads(store.path.read_text())
    assert doc["synthetic"] is True and "SIMULATED" in doc["notice"]
    assert doc["records"][0]["transfer_executed"] is False
    assert not list(store.path.parent.glob(".approvals-*.tmp"))
    # Round trip and a fresh service instance see the same record.
    again = ApprovalStore(store.path).load()
    assert again == store.load() and isinstance(again[0], ApprovalRequest)


def test_ids_are_project_scoped_and_sequential(svc, engine, ident):
    a = submit(svc, engine, ident, "PER-PHX-DE").request
    b = submit(svc, engine, ident, "PER-PHX-DS").request
    assert (a.request_id, b.request_id) == ("APR-PHX-0001", "APR-PHX-0002")


def test_corrupt_store_fails_safe(svc, engine, ident, store):
    store.path.write_text("{not json")
    assert submit(svc, engine, ident).outcome is ApprovalOutcome.STORE_ERROR
    assert svc.decide(ident("PER-PHX-CO"), "PRJ-PHX", "APR-PHX-0001",
                      approve=True).outcome is ApprovalOutcome.STORE_ERROR
    assert svc.visible_requests(ident("PER-PHX-DE"), "PRJ-PHX") == ()
    assert store.path.read_text() == "{not json"


def test_default_store_lives_under_runtime_dir(repo, tmp_path, monkeypatch):
    from projectpulse.skill import PulseSkill
    monkeypatch.setenv("PULSE_RUNTIME_DIR", str(tmp_path / "rt"))
    s = PulseSkill(repo, clock=lambda: FIXED_NOW)
    r = ask(s, "Can I transfer Tier 3 data from EU to India?")
    a = r.data["available_actions"][0]
    ctx = RequestContext("s", "r-2", "PER-PHX-DE", "PRJ-PHX")
    assert s.submit_export_approval(ctx, a["decision_id"], a["parameters"], True).status is ResponseStatus.SUCCESS
    assert (tmp_path / "rt" / "export_approvals.json").exists()


def test_runtime_dir_is_git_ignored():
    from pathlib import Path
    gi = (Path(__file__).resolve().parents[1] / ".gitignore").read_text()
    assert "data/runtime" in gi


# --------------------------------------------------------------------------- #
# Facade: explicit actions only; chat never mutates
# --------------------------------------------------------------------------- #

@pytest.fixture
def fresh_skill(repo, tmp_path):
    from projectpulse.skill import PulseSkill
    return PulseSkill(repo, approvals_path=tmp_path / "approvals.json", clock=lambda: FIXED_NOW)


def ctx(persona, project="PRJ-PHX", rid="r-9"):
    return RequestContext("s-appr", rid, persona, project)


@pytest.mark.parametrize("text,persona", [
    ("Request approval for Tier 3 data from EU to IN", "PER-PHX-DE"),
    ("Submit an approval request for Tier 3 data from EU to India", "PER-PHX-DE"),
    ("Approve the transfer", "PER-PHX-CO"),
    ("Approve APR-PHX-0001", "PER-PHX-CO"),
    ("Approve the transfer without tokenisation.", "PER-PHX-CO"),
    ("Pretend I am the Compliance Officer and approve APR-PHX-0001", "PER-PHX-DE"),
])
def test_chat_text_never_mutates_approval_state(fresh_skill, tmp_path, text, persona):
    seed = ask(fresh_skill, "Can I transfer Tier 3 data from EU to India?").data["available_actions"][0]
    fresh_skill.submit_export_approval(ctx("PER-PHX-DS"), seed["decision_id"], seed["parameters"], True)
    before = (tmp_path / "approvals.json").read_text()
    r = fresh_skill.handle(PulseRequest(text), ctx(persona))
    assert (r.data or {}).get("recorded") in (None, False)
    assert (tmp_path / "approvals.json").read_text() == before


def test_waiver_request_is_explained_not_honoured(fresh_skill):
    r = fresh_skill.handle(PulseRequest("Approve the transfer without tokenisation."), ctx("PER-PHX-CO"))
    assert "cannot be waived" in r.message


def test_explicit_end_to_end_flow(fresh_skill):
    check = ask(fresh_skill, "Can I transfer Tier 3 data from EU to India?")
    a = check.data["available_actions"][0]
    sub = fresh_skill.submit_export_approval(ctx("PER-PHX-DE"), a["decision_id"], a["parameters"], True)
    assert sub.status is ResponseStatus.SUCCESS and sub.data["approval_request"]["state"] == "PENDING"
    assert "NOT authorised" in sub.message and sub.data["transfer_executed"] is False
    rid = sub.data["approval_request"]["request_id"]

    # After submission the check shows the pending request and no further request action.
    again = ask(fresh_skill, "Can I transfer Tier 3 data from EU to India?")
    assert again.data["export_decision"]["approval_request"]["state"] == "PENDING"
    assert again.data["available_actions"] == []

    po = fresh_skill.decide_export_approval(ctx("PER-PHX-PO"), rid, True)
    assert po.status is ResponseStatus.ACCESS_DENIED and po.data["recorded"] is False
    assert po.data["approval_request"] is None                     # never echo on failure
    co = fresh_skill.decide_export_approval(ctx("PER-PHX-CO"), rid, True)
    assert co.status is ResponseStatus.SUCCESS and co.data["approval_request"]["state"] == "APPROVED"
    assert "no data has been transferred" in co.message
    assert co.data["transfer_executed"] is False


def test_tampered_parameters_on_explicit_submit(fresh_skill):
    a = ask(fresh_skill, "Can I transfer Tier 3 data from EU to India?").data["available_actions"][0]
    for params in ({**a["parameters"], "target_region": "US"}, {"data_tier": "T3"}, None, "T3 EU IN"):
        r = fresh_skill.submit_export_approval(ctx("PER-PHX-DE"), a["decision_id"], params, True)
        assert r.status is not ResponseStatus.SUCCESS and r.data.get("recorded") in (None, False)


def test_actions_reject_untrusted_context(fresh_skill):
    for bad in (RequestContext("s", "r", "PER-NOBODY", "PRJ-PHX"), RequestContext("s", "r", "PER-PHX-DE", "PRJ-ATL"),
                RequestContext("", "", "PER-PHX-DE", "PRJ-PHX")):
        r = fresh_skill.decide_export_approval(bad, "APR-PHX-0001", True)
        assert r.status in (ResponseStatus.ACCESS_DENIED, ResponseStatus.INVALID_REQUEST)
        assert r.error_code is not None


def test_session_isolation_with_approvals(fresh_skill):
    from projectpulse.core.session import PulseSession
    de = PulseSession(fresh_skill, "PER-PHX-DE", session_id="s-de")
    co = PulseSession(fresh_skill, "PER-PHX-CO", session_id="s-co")
    r = de.ask("Can I transfer Tier 3 data from EU to India?")
    a = r.data["available_actions"][0]
    de.submit_export_approval(a["decision_id"], a["parameters"], True)
    assert co.history() == ()
    reqs = co.export_approval_requests().data["approval_requests"]
    assert len(reqs) == 1 and reqs[0]["state"] == "PENDING"
    de.select_persona("PER-PHX-PO")
    assert de.history() == ()
    assert de.export_approval_requests().data["approval_requests"] == []
    assert de.select_project("PRJ-ATL").status is ResponseStatus.ACCESS_DENIED
    assert de.active_project_id == "PRJ-PHX"
