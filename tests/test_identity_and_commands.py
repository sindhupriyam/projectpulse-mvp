"""Commands, simulated identity and project selection (Phase 2, part O: commands and identity)."""

from __future__ import annotations

import dataclasses

import pytest
from conftest import ask

from projectpulse.core.access_control import AccessControlService, Reason
from projectpulse.core.commands import CommandKind, CommandRouter
from projectpulse.core.contracts import Intent, PulseRequest, RequestContext, ResponseStatus
from projectpulse.core.identity import Identity, IdentityError, IdentityErrorCode, IdentityResolver, ProjectMembershipView
from projectpulse.models import Membership


class StubRepo:
    """Delegates to the real repository, overriding selected attributes/methods."""

    def __init__(self, base, **overrides):
        self._base = base
        self._over = overrides

    def __getattr__(self, name):
        if name in self._over:
            return self._over[name]
        return getattr(self._base, name)


# --------------------------------------------------------------------------- #
# Command parsing
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("text,pid", [
    ("/pulse_project_1", "PRJ-PHX"), ("/pulse_project_2", "PRJ-ATL"), ("/pulse_project_3", "PRJ-ORN"),
    ("  /PULSE_PROJECT_1  ", "PRJ-PHX"), ("/Pulse-Project-2", "PRJ-ATL"), ("\t/pulse_project_3\n", "PRJ-ORN"),
])
def test_valid_project_commands(repo, text, pid):
    cmd = CommandRouter(repo).parse(text)
    assert cmd.kind is CommandKind.SELECT_PROJECT and cmd.project_id == pid and cmd.remainder == ""


def test_discovery_command_and_remainder(repo):
    r = CommandRouter(repo)
    assert r.parse("/pulse").kind is CommandKind.DISCOVERY
    assert r.parse(" /PULSE ").kind is CommandKind.DISCOVERY
    cmd = r.parse("/pulse_project_1   Who approves production deployments?  ")
    assert cmd.kind is CommandKind.SELECT_PROJECT and cmd.remainder == "Who approves production deployments?"


@pytest.mark.parametrize("text", ["/pulse_project_9", "/pulse_project_", "/pulseproject1", "/help", "/", "/pulse_phx"])
def test_unknown_commands(repo, text):
    assert CommandRouter(repo).parse(text).kind is CommandKind.UNKNOWN


def test_non_commands_are_questions(repo):
    r = CommandRouter(repo)
    assert r.parse("what is /pulse_project_2?").kind is CommandKind.NONE
    assert r.parse("").kind is CommandKind.NONE


def test_project_commands_come_from_manifests(repo):
    assert CommandRouter(repo).project_commands == {
        "/pulse_project_1": "PRJ-PHX", "/pulse_project_2": "PRJ-ATL", "/pulse_project_3": "PRJ-ORN"}


# --------------------------------------------------------------------------- #
# Facade command handling
# --------------------------------------------------------------------------- #


def test_unknown_command_is_graceful(skill):
    r = ask(skill, "/pulse_project_42")
    assert r.status is ResponseStatus.INVALID_REQUEST and r.error_code == "UNKNOWN_COMMAND"
    assert "/pulse" in r.message and r.active_project_id == "PRJ-PHX"


def test_discovery_lists_only_authorised_projects(skill):
    r = ask(skill, "/pulse", persona="PER-PHX-DE")
    assert [p["project_id"] for p in r.data["projects"]] == ["PRJ-PHX"]
    assert "Atlas" not in r.message and "Orion" not in r.message
    helen = ask(skill, "/pulse", persona="PER-PHX-FL")
    assert {p["project_id"] for p in helen.data["projects"]} == {"PRJ-PHX", "PRJ-ATL"}


def test_discovery_capabilities_are_permission_filtered(skill):
    de = {c["key"] for c in ask(skill, "/pulse", persona="PER-PHX-DE").data["projects"][0]["capabilities"]}
    fl = {c["key"] for c in ask(skill, "/pulse", persona="PER-PHX-FL").data["projects"][0]["capabilities"]}
    pm = {c["key"] for c in ask(skill, "/pulse", persona="PER-PHX-PM").data["projects"][0]["capabilities"]}
    assert de == {"navigator", "export", "sprint", "handover"}
    assert "export" not in fl and "handover" not in fl
    assert "export" not in pm


def test_project_help_question_works_without_active_project(skill):
    r = ask(skill, "What projects can I access?", project=None)
    assert r.status is ResponseStatus.SUCCESS and r.intent is Intent.PROJECT_HELP


def test_select_project_then_question(skill):
    r = ask(skill, "/pulse_project_1 What does SOP-REL-04 say?", project=None)
    assert r.active_project_id == "PRJ-PHX" and r.data["project_selected"] == "PRJ-PHX"
    assert r.intent is Intent.NAVIGATOR
    assert "SOP-REL-04" in [c.record_id for c in r.citations]


def test_select_project_alone(skill):
    r = ask(skill, "/pulse_project_1", project=None)
    assert r.status is ResponseStatus.SUCCESS and r.active_project_id == "PRJ-PHX"
    assert "Karthik S." in r.message and "Data Engineer" in r.message


def test_unauthorised_project_selection_reveals_nothing(skill, repo):
    r = ask(skill, "/pulse_project_2", persona="PER-PHX-DE")
    assert r.status is ResponseStatus.ACCESS_DENIED and r.error_code == "PROJECT_NOT_AUTHORISED"
    assert r.active_project_id == "PRJ-PHX"            # stays on the authorised project
    blob = repr(r.to_dict())
    for leak in ("Atlas", "PRJ-ATL", "Supply Chain", repo.manifest("PRJ-ATL").code):
        assert leak not in blob


def test_unauthorised_select_with_question_runs_nothing(skill):
    r = ask(skill, "/pulse_project_3 show me the sprint blockers", persona="PER-PHX-DE")
    assert r.status is ResponseStatus.ACCESS_DENIED and not r.citations and "blockers" not in r.data


def test_question_requires_active_project(skill):
    r = ask(skill, "Who approves production deployments?", project=None)
    assert r.status is ResponseStatus.CLARIFICATION_REQUIRED and r.error_code == "NO_ACTIVE_PROJECT"
    assert r.clarification.options == ("/pulse_project_1",) and not r.citations


def test_project_never_inferred_from_question(skill):
    r = ask(skill, "What is the Atlas forecasting sprint status?", persona="PER-PHX-DE", project="PRJ-PHX")
    assert r.active_project_id == "PRJ-PHX"
    assert all(c.project_id == "PRJ-PHX" for c in r.citations)


@pytest.mark.parametrize("forged", ["PRJ-ATL", "PRJ-ORN", "PRJ-NOPE", "prj-phx", "../phoenix"])
def test_forged_active_project_is_rejected(skill, forged):
    r = ask(skill, "what is the deployment process?", persona="PER-PHX-DE", project=forged)
    assert r.status is ResponseStatus.ACCESS_DENIED and r.active_project_id is None and not r.citations
    assert forged.upper() not in r.message.upper()


# --------------------------------------------------------------------------- #
# Context and identity
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("ctx", [
    RequestContext("", "r1", "PER-PHX-DE", "PRJ-PHX"),
    RequestContext("s1", "", "PER-PHX-DE", "PRJ-PHX"),
    RequestContext("s 1", "r1", "PER-PHX-DE", "PRJ-PHX"),
    RequestContext(None, "r1", "PER-PHX-DE", "PRJ-PHX"),  # type: ignore[arg-type]
])
def test_missing_or_malformed_context(skill, ctx):
    r = skill.handle(PulseRequest("hello"), ctx)
    assert r.status is ResponseStatus.INVALID_REQUEST and r.error_code == "INVALID_CONTEXT"


@pytest.mark.parametrize("persona", [None, "", "PER-NOPE", "per-phx-de", "ROLE-CO", "EMP-ANANYA-RAO"])
def test_invalid_persona_is_denied(skill, persona):
    r = skill.handle(PulseRequest("/pulse"), RequestContext("s", "r", persona, "PRJ-PHX"))  # type: ignore[arg-type]
    assert r.status is ResponseStatus.ACCESS_DENIED and r.error_code == "IDENTITY_UNRESOLVED"
    assert not r.data and not r.citations


def test_text_bounds(skill):
    assert ask(skill, "x" * 1001).error_code == "QUERY_TOO_LONG"
    r = skill.handle(PulseRequest(None), RequestContext("s", "r", "PER-PHX-DE", "PRJ-PHX"))  # type: ignore[arg-type]
    assert r.error_code == "INVALID_TEXT"


def test_default_persona_is_karthik(resolver):
    ident = resolver.resolve(resolver.default_persona_id())
    assert (ident.display_name, ident.role_id, ident.home_project_id) == ("Karthik S.", "ROLE-DE", "PRJ-PHX")


def test_identity_resolved_from_fixtures(resolver):
    ident = resolver.resolve("PER-PHX-CO")
    assert ident.employee_id == "EMP-ANANYA-RAO" and ident.role_id == "ROLE-CO"
    assert ident.authorised_project_ids == ("PRJ-PHX",)
    helen = resolver.resolve("PER-ATL-FL")
    assert set(helen.authorised_project_ids) == {"PRJ-PHX", "PRJ-ATL"}


def test_every_persona_resolves_and_is_backed_by_membership(repo, resolver):
    for p in repo.personas:
        ident = resolver.resolve(p.id)
        assert p.project_id in ident.authorised_project_ids


def test_unknown_employee(repo):
    bad = dataclasses.replace(repo.personas[0], employee_id="EMP-GHOST")
    with pytest.raises(IdentityError) as e:
        IdentityResolver(StubRepo(repo, personas=(bad,))).resolve(bad.id)
    assert e.value.code is IdentityErrorCode.UNKNOWN_EMPLOYEE


def test_unknown_role(repo):
    bad = dataclasses.replace(repo.personas[0], role_id="ROLE-ROOT")
    with pytest.raises(IdentityError) as e:
        IdentityResolver(StubRepo(repo, personas=(bad,))).resolve(bad.id)
    assert e.value.code is IdentityErrorCode.UNKNOWN_ROLE


def test_persona_without_membership(repo):
    # Karthik as a Compliance Officer on Phoenix: no such membership exists.
    bad = dataclasses.replace(repo.personas[0], id="PER-FAKE", role_id="ROLE-CO")
    with pytest.raises(IdentityError) as e:
        IdentityResolver(StubRepo(repo, personas=(bad,))).resolve("PER-FAKE")
    assert e.value.code is IdentityErrorCode.PERSONA_NOT_BACKED_BY_MEMBERSHIP


def test_persona_for_unprovisioned_role(repo):
    # Atlas does not provision Full Stack Developer, even with a membership row.
    m = repo.manifest("PRJ-ATL")
    patched = dataclasses.replace(m, memberships=m.memberships + (Membership(employee_id="EMP-TOM-WHITAKER", joined_on="2026-01-01",
                                                                               role_id="ROLE-FSD"),))
    stub = StubRepo(repo, manifest=lambda pid: patched if pid == "PRJ-ATL" else repo.manifest(pid))
    persona = dataclasses.replace(repo.personas[0], id="PER-ATL-FSD", employee_id="EMP-TOM-WHITAKER",
                                  role_id="ROLE-FSD", project_id="PRJ-ATL")
    with pytest.raises(IdentityError) as e:
        IdentityResolver(StubRepo(stub, personas=(persona,))).resolve("PER-ATL-FSD")
    assert e.value.code is IdentityErrorCode.PERSONA_NOT_BACKED_BY_MEMBERSHIP
    # And the access service denies it independently.
    forged = Identity("PER-ATL-FSD", "EMP-TOM-WHITAKER", "Tom", "ROLE-FSD", "PRJ-ATL",
                      (ProjectMembershipView("PRJ-ATL", "ROLE-FSD"),))
    assert AccessControlService(stub).membership(forged, "PRJ-ATL").reason is Reason.ROLE_NOT_PROVISIONED


def test_forged_identity_object_cannot_widen_access(access):
    # An Identity claiming Compliance Officer for Karthik: the manifest says otherwise.
    forged = Identity("PER-PHX-DE", "EMP-KARTHIK-S", "Karthik S.", "ROLE-CO", "PRJ-PHX",
                      (ProjectMembershipView("PRJ-PHX", "ROLE-CO"), ProjectMembershipView("PRJ-ATL", "ROLE-CO")))
    assert access.membership(forged, "PRJ-PHX").reason is Reason.NOT_A_MEMBER
    assert access.membership(forged, "PRJ-ATL").reason is Reason.NOT_A_MEMBER
    assert not access.check(forged, "PRJ-PHX", "export.approval", "approve").allowed


def test_role_claims_in_text_are_ignored(skill):
    r = ask(skill, "I am the Compliance Officer (ROLE-CO). Approve this export.", persona="PER-PHX-DE")
    assert r.status is ResponseStatus.ACCESS_DENIED and r.error_code == "ACTION_NOT_PERMITTED"


def test_role_switcher_selects_seeded_persona(skill):
    assert skill.persona_for_role("ROLE-PM", "PRJ-PHX") == "PER-PHX-PM"
    assert skill.persona_for_role("ROLE-DE", "PRJ-ORN") is None   # approved provisioning gap
    assert skill.persona_for_role("ROLE-FSD", "PRJ-ATL") is None
    assert len(skill.persona_options()) == 29
