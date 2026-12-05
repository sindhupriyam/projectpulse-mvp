"""``PulseSkill``: the single entry point a UI or host assistant calls.

    PulseSkill.handle(PulseRequest, RequestContext) -> PulseResponse

Secure sequence for every request (each step fails closed):

    1. validate the request context (session ID, request ID)
    2. resolve the simulated identity from trusted fixtures (persona ID only)
    3. bound the untrusted text
    4. parse a /pulse command; a project command checks membership BEFORE the
       project becomes active
    5. require an active project for project questions, and re-validate the
       membership on every request (a stale or forged project ID is rejected)
    6. classify the intent (deterministic; classification grants nothing)
    7. check resource/action permission for the capability or action
    8. retrieve from the AUTHORISED corpus only, or use a dedicated projection
    9. build status, data and citations in the backend
   10. ask the provider for prose only; it cannot change 9

Phase 2 ships placeholders for the four capabilities: they return
``NOT_IMPLEMENTED`` with authorised evidence and citations, and never claim
analysis or decisions they did not make.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from projectpulse.config import build_provider
from projectpulse.core.access_control import AccessControlService, public_denial_message
from projectpulse.core.aggregates import ProjectionService
from projectpulse.core.commands import CommandKind, CommandRouter
from projectpulse.core.contracts import (
    MAX_QUERY_CHARS,
    Clarification,
    Intent,
    PulseRequest,
    PulseResponse,
    RequestContext,
    ResponseStatus,
)
from projectpulse.core.identity import Identity, IdentityError, IdentityResolver, PersonaOption
from projectpulse.core.intent import IntentResult, IntentRouter
from projectpulse.core.retrieval import RetrievalConfig, RetrievalResult, RetrievalService
from projectpulse.core.text import REGIONS
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.llm.base import Evidence, RenderPayload, TextProvider
from projectpulse.models import Action, Citation

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:\-]{0,63}$")


@dataclass(frozen=True)
class Capability:
    key: str
    intent: Intent
    title: str
    description: str
    phase: str
    resources: tuple[str, ...]
    collections: tuple[str, ...]


CAPABILITIES: tuple[Capability, ...] = (
    Capability("navigator", Intent.NAVIGATOR, "Lifecycle, SOP & RACI Navigator",
               "Processes, roles and responsibilities, environment access and escalation, with citations.",
               "Phase 4",
               ("sop.general", "sop.engineering", "sop.release", "env.nonprod", "env.prod", "sop.data_handling",
                "raci", "escalation", "architecture", "architecture.restricted", "policy.general", "glossary"),
               ("manifest", "sops", "raci", "policies", "architecture_docs", "decision_records", "glossary",
                "kb_entries")),
    Capability("export", Intent.EXPORT_GATEKEEPER, "Export Control & Data Exchange Gatekeeper",
               "Deterministic ALLOWED / APPROVAL_REQUIRED / BLOCKED checks for data exchange.",
               "Phase 3", ("export.check",), ("policies",)),
    Capability("sprint", Intent.SPRINT_PULSE, "Azure DevOps Sprint Pulse",
               "Sprint work items, owners, states, story points, blockers and dependencies (mock data).",
               "Phase 5",
               ("sprint.items", "sprint.blockers", "sprint.calendar", "portfolio.aggregate"),
               ("sprints", "work_items", "releases", "risks_issues")),
    Capability("handover", Intent.HANDOVER, "Pre-KT & Handover Accelerator",
               "KT walkthroughs, pipeline gotchas, Day-1 checklist, readiness quiz and knowledge-gap ping.",
               "Phase 6",
               ("handover.transcripts", "handover.transcripts.compliance", "handover.walkthrough",
                "onboarding.checklists", "onboarding.progress", "handover.quiz", "knowledge_gap"),
               ("transcripts", "onboarding_checklists", "onboarding_progress", "kb_entries", "glossary",
                "architecture_docs", "incidents")),
)
_CAP_BY_INTENT = {c.intent: c for c in CAPABILITIES}

#: Action requests and the resource whose grant they need.
_ACTION_RESOURCES = {
    ("export.approval", Action.APPROVE), ("export.approval", Action.REQUEST_APPROVAL),
    ("deployment.approval", Action.APPROVE), ("deployment.approval", Action.REQUEST_APPROVAL),
    ("handover.quiz", Action.TAKE_QUIZ), ("knowledge_gap", Action.SUBMIT_KNOWLEDGE_GAP),
    ("kb.entries", Action.APPROVE_KB_UPDATE),
}
_ACTION_WORKFLOW = {
    "export.approval": ("Export approval workflow", "Phase 3"),
    "deployment.approval": ("Deployment approval workflow", "Phase 4"),
    "handover.quiz": ("Readiness quiz", "Phase 6"),
    "knowledge_gap": ("Knowledge-gap ping", "Phase 6"),
    "kb.entries": ("Knowledge-base approval", "Phase 6"),
}


class PulseSkill:
    def __init__(self, repo: KnowledgeRepository | None = None, provider: TextProvider | None = None,
                 retrieval_config: RetrievalConfig | None = None,
                 retrieval: RetrievalService | None = None):
        self._repo = repo or KnowledgeRepository.load()
        self._identities = IdentityResolver(self._repo)
        self._access = AccessControlService(self._repo)
        self._retrieval = retrieval or RetrievalService(self._repo, self._access, config=retrieval_config)
        self._projections = ProjectionService(self._repo, self._access)
        self._commands = CommandRouter(self._repo)
        self._intents = IntentRouter()
        self._provider = provider or build_provider()

    # ------------------------------------------------------------------ #
    # Persona helpers for the session layer and the demo role switcher
    # ------------------------------------------------------------------ #

    def default_persona_id(self) -> str:
        return self._identities.default_persona_id()

    def persona_options(self) -> tuple[PersonaOption, ...]:
        return self._identities.persona_options()

    def persona_for_role(self, role_id: str, project_id: str) -> str | None:
        return self._identities.persona_for_role(role_id, project_id)

    def home_project(self, persona_id: str) -> str | None:
        try:
            return self._identities.resolve(persona_id).home_project_id
        except IdentityError:
            return None

    # ------------------------------------------------------------------ #
    # Main entry point
    # ------------------------------------------------------------------ #

    def handle(self, request: PulseRequest, context: RequestContext) -> PulseResponse:
        rid = context.request_id if isinstance(getattr(context, "request_id", None), str) else ""
        # 1. context
        if not (_valid_id(getattr(context, "session_id", None)) and _valid_id(rid)):
            return PulseResponse(ResponseStatus.INVALID_REQUEST, Intent.UNKNOWN,
                                 "The request context is incomplete.", rid or "-", error_code="INVALID_CONTEXT")
        # 2. identity
        try:
            identity = self._identities.resolve(context.persona_id)
        except IdentityError:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.UNKNOWN,
                                 "Your demo persona could not be verified. Select a persona to continue.",
                                 rid, error_code="IDENTITY_UNRESOLVED")
        # 3. bounded, untrusted text
        text = request.text if isinstance(getattr(request, "text", None), str) else None
        if text is None:
            return self._invalid(rid, "INVALID_TEXT", "The message must be text.", context.active_project_id)
        if len(text) > MAX_QUERY_CHARS:
            return self._invalid(rid, "QUERY_TOO_LONG",
                                 f"Messages are limited to {MAX_QUERY_CHARS} characters.", context.active_project_id)

        # 4. commands
        cmd = self._commands.parse(text)
        if cmd.kind is CommandKind.DISCOVERY:
            return self._discovery(identity, rid, self._revalidated(identity, context.active_project_id))
        if cmd.kind is CommandKind.UNKNOWN:
            return PulseResponse(ResponseStatus.INVALID_REQUEST, Intent.PROJECT_HELP,
                                 "That command is not recognised. Type /pulse to see the commands you can use.",
                                 rid, self._revalidated(identity, context.active_project_id),
                                 follow_ups=("/pulse",), error_code="UNKNOWN_COMMAND")
        if cmd.kind is CommandKind.SELECT_PROJECT:
            if not self._access.membership(identity, cmd.project_id).allowed:
                return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.PROJECT_HELP, public_denial_message(),
                                     rid, self._revalidated(identity, context.active_project_id),
                                     follow_ups=("/pulse",), error_code="PROJECT_NOT_AUTHORISED")
            if not cmd.remainder:
                return self._project_selected(identity, cmd.project_id, rid)
            return self._question(identity, cmd.project_id, cmd.remainder, rid, selected=True)

        # 5-10. ordinary question
        return self._question(identity, context.active_project_id, cmd.remainder, rid, selected=False)

    def open_citation(self, record_id: str, context: RequestContext) -> PulseResponse:
        """Re-open a cited source, re-authorising against the CURRENT persona and project."""
        rid = context.request_id
        try:
            identity = self._identities.resolve(context.persona_id)
        except IdentityError:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.UNKNOWN, public_denial_message(), rid,
                                 error_code="IDENTITY_UNRESOLVED")
        project = context.active_project_id
        unit = None
        if isinstance(record_id, str) and _valid_id(record_id):
            unit = self._retrieval.open(identity, project, record_id)
        if unit is None:
            # Same answer for "does not exist", "other project" and "not allowed".
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.GENERAL_KNOWLEDGE,
                                 "That source is not available to your current persona and project.", rid,
                                 self._revalidated(identity, project), error_code="SOURCE_UNAVAILABLE")
        return PulseResponse(ResponseStatus.SUCCESS, Intent.GENERAL_KNOWLEDGE, unit.text, rid, project,
                             data={"view": unit.view.value}, citations=(unit.citation,))

    # ------------------------------------------------------------------ #
    # Steps 5-10
    # ------------------------------------------------------------------ #

    def _question(self, identity: Identity, project_id: str | None, text: str, rid: str, *,
                  selected: bool) -> PulseResponse:
        intent = self._intents.classify(text)
        if intent.intent is Intent.PROJECT_HELP and not intent.requested_action:
            return self._discovery(identity, rid, self._revalidated(identity, project_id))

        # 5. active project, re-validated every time
        if not project_id:
            return PulseResponse(
                ResponseStatus.CLARIFICATION_REQUIRED, intent.intent,
                "Select a project first. Type /pulse to see the projects available to you.", rid, None,
                clarification=Clarification("Which project should I use?", self._project_commands(identity)),
                error_code="NO_ACTIVE_PROJECT")
        if not self._access.membership(identity, project_id).allowed:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, intent.intent, public_denial_message(), rid, None,
                                 follow_ups=("/pulse",), error_code="PROJECT_NOT_AUTHORISED")

        resp = self._dispatch(identity, project_id, text, intent, rid)
        if selected:
            data = dict(resp.data)
            data["project_selected"] = project_id
            resp = _replace(resp, data=data)
        return resp

    def _dispatch(self, identity: Identity, pid: str, text: str, ir: IntentResult, rid: str) -> PulseResponse:
        # Explicit action requests are permission-checked first, independent of reads.
        if ir.requested_action is not None and ir.action_resource is not None:
            return self._action(identity, pid, ir, rid)

        if ir.intent is Intent.UNKNOWN:
            if ir.ambiguous:
                opts = tuple(_CAP_BY_INTENT[i].title for i in ir.candidates if i in _CAP_BY_INTENT)
                return PulseResponse(ResponseStatus.CLARIFICATION_REQUIRED, Intent.UNKNOWN,
                                     "Your question matches more than one capability. Which did you mean?", rid, pid,
                                     clarification=Clarification("Which capability should handle this?", opts),
                                     error_code="AMBIGUOUS_INTENT")
            return PulseResponse(ResponseStatus.CLARIFICATION_REQUIRED, Intent.UNKNOWN,
                                 f"What would you like to know about {self._repo.manifest(pid).name}?", rid, pid,
                                 clarification=Clarification("Ask about processes, sprint status, data exchange or "
                                                             "onboarding.", ()),
                                 error_code="EMPTY_QUESTION")

        if ir.intent is Intent.EXPORT_GATEKEEPER:
            return self._export(identity, pid, text, ir, rid)
        if ir.intent is Intent.SPRINT_PULSE:
            return self._sprint(identity, pid, text, ir, rid)
        if ir.intent in (Intent.NAVIGATOR, Intent.HANDOVER):
            cap = _CAP_BY_INTENT[ir.intent]
            result = self._retrieval.search(identity, pid, text, collections=cap.collections)
            return self._not_implemented(cap, pid, text, result, rid)
        # GENERAL_KNOWLEDGE
        result = self._retrieval.search(identity, pid, text)
        return self._evidence_response(Intent.GENERAL_KNOWLEDGE, pid, text, result, rid)

    # -- capabilities -------------------------------------------------- #

    def _action(self, identity: Identity, pid: str, ir: IntentResult, rid: str) -> PulseResponse:
        resource, action = ir.action_resource, ir.requested_action
        intent = ir.intent if ir.intent is not Intent.UNKNOWN else Intent.GENERAL_KNOWLEDGE
        if (resource, action) not in _ACTION_RESOURCES:
            return self._invalid(rid, "UNSUPPORTED_ACTION", "That action is not supported.", pid)
        decision = self._access.check(identity, pid, resource, action)
        if not decision.allowed:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, intent,
                                 "Your current role does not permit that action on this project.", rid, pid,
                                 data={"action": action.value}, error_code="ACTION_NOT_PERMITTED")
        name, phase = _ACTION_WORKFLOW[resource]
        return PulseResponse(
            ResponseStatus.NOT_IMPLEMENTED, intent,
            f"{name} is not implemented yet ({phase}). Your role is permitted to {action.value.replace('_', ' ')} "
            "here, but nothing has been submitted, approved or recorded.", rid, pid,
            data={"action": action.value, "permitted": True, "recorded": False}, error_code="NOT_IMPLEMENTED")

    def _export(self, identity: Identity, pid: str, text: str, ir: IntentResult, rid: str) -> PulseResponse:
        cap = _CAP_BY_INTENT[Intent.EXPORT_GATEKEEPER]
        if not self._access.check(identity, pid, "export.check", Action.EXECUTE_CHECK).allowed:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.EXPORT_GATEKEEPER,
                                 "Your current role cannot run data-exchange checks on this project.", rid, pid,
                                 error_code="ACTION_NOT_PERMITTED")
        result = self._retrieval.search(identity, pid, text, collections=cap.collections)
        resp = self._not_implemented(cap, pid, text, result, rid)
        data = dict(resp.data)
        data["parameters"] = _export_parameters(text)
        data["decision"] = None
        return _replace(resp, data=data)

    def _sprint(self, identity: Identity, pid: str, text: str, ir: IntentResult, rid: str) -> PulseResponse:
        cap = _CAP_BY_INTENT[Intent.SPRINT_PULSE]
        if ir.portfolio_scope:
            portfolio = self._projections.portfolio(identity)
            if portfolio is None:
                return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.SPRINT_PULSE,
                                     "Cross-project portfolio views are not available to your current role.", rid,
                                     pid, error_code="ACTION_NOT_PERMITTED")
            data = {"view": "PORTFOLIO_AGGREGATE",
                    "projects": [{"project_id": p.project_id, "project_name": p.project_name, **p.sections}
                                 for p in portfolio.projects]}
            facts = {p.project_name: _fmt_sections(p.sections) for p in portfolio.projects}
            msg = ("Aggregate portfolio view (counts only) for the projects you are authorised on:\n"
                   + self._provider.render(RenderPayload("facts", None, facts=facts)))
            return PulseResponse(ResponseStatus.SUCCESS, Intent.SPRINT_PULSE, msg, rid, pid, data=data)

        blockers = self._projections.blockers(identity, pid)
        result = self._retrieval.search(identity, pid, text, collections=cap.collections)
        resp = self._not_implemented(cap, pid, text, result, rid)
        data = dict(resp.data)
        if blockers is not None:
            data["blockers"] = {"level": blockers.level, "sprint": blockers.sprint,
                                "blocked_count": blockers.blocked_count, "items": [dict(i) for i in blockers.items]}
        else:
            aggregate = self._projections.project_aggregate(identity, pid)
            if aggregate is not None and "sprint" in aggregate.sections:
                data["sprint_aggregate"] = aggregate.sections["sprint"]
        return _replace(resp, data=data)

    # -- response builders ---------------------------------------------- #

    def _not_implemented(self, cap: Capability, pid: str, text: str, result: RetrievalResult,
                         rid: str) -> PulseResponse:
        payload = RenderPayload("not_implemented", self._repo.manifest(pid).name, capability=cap.title,
                                question=text, evidence=_evidence(result))
        return PulseResponse(ResponseStatus.NOT_IMPLEMENTED, cap.intent, self._provider.render(payload), rid, pid,
                             data={"capability": cap.key, "available_in": cap.phase,
                                   "evidence_count": len(result.hits)},
                             citations=_citations(result), error_code="NOT_IMPLEMENTED")

    def _evidence_response(self, intent: Intent, pid: str, text: str, result: RetrievalResult,
                           rid: str) -> PulseResponse:
        name = self._repo.manifest(pid).name
        if not result.hits:
            return PulseResponse(ResponseStatus.NO_EVIDENCE, intent,
                                 self._provider.render(RenderPayload("no_evidence", name, question=text)), rid, pid,
                                 data={"evidence_count": 0})
        payload = RenderPayload("evidence", name, question=text, evidence=_evidence(result))
        return PulseResponse(ResponseStatus.SUCCESS, intent, self._provider.render(payload), rid, pid,
                             data={"evidence_count": len(result.hits),
                                   "hits": [{"record_id": h.citation.record_id, "score": h.score,
                                             "view": h.view.value, "exact_match": h.exact_match}
                                            for h in result.hits]},
                             citations=_citations(result))

    def _discovery(self, identity: Identity, rid: str, active: str | None) -> PulseResponse:
        projects = []
        for pid in identity.authorised_project_ids:
            m = self._repo.manifest(pid)
            projects.append({"project_id": pid, "name": m.name, "command": m.command,
                             "role": self._repo.roles[identity.role_id].name,
                             "capabilities": self._capabilities(identity, pid)})
        lines = [f"{p['command']}: {p['name']} (as {p['role']})" for p in projects]
        msg = ("Projects available to " + identity.display_name + ":\n" + "\n".join(lines)
               + "\nType a project command, optionally followed by a question.") if projects else \
            "No projects are available to your current persona."
        return PulseResponse(ResponseStatus.SUCCESS, Intent.PROJECT_HELP, msg, rid, active,
                             data={"projects": projects}, follow_ups=tuple(p["command"] for p in projects))

    def _project_selected(self, identity: Identity, pid: str, rid: str) -> PulseResponse:
        m = self._repo.manifest(pid)
        caps = self._capabilities(identity, pid)
        msg = (f"Active project: {m.name} ({m.code}). You are working as "
               f"{identity.display_name}, {self._repo.roles[identity.role_id].name}. {m.disclaimer}")
        return PulseResponse(ResponseStatus.SUCCESS, Intent.PROJECT_HELP, msg, rid, pid,
                             data={"project_selected": pid, "project": {"name": m.name, "code": m.code,
                                                                         "description": m.description},
                                   "capabilities": caps},
                             follow_ups=tuple(f"Ask about: {c['title']}" for c in caps))

    def _capabilities(self, identity: Identity, pid: str) -> list[dict]:
        out = []
        for cap in CAPABILITIES:
            if any(self._access.granted_actions(identity, pid, r) for r in cap.resources):
                out.append({"key": cap.key, "title": cap.title, "description": cap.description,
                            "available_in": cap.phase})
        return out

    def _project_commands(self, identity: Identity) -> tuple[str, ...]:
        return tuple(self._repo.manifest(p).command for p in identity.authorised_project_ids)

    def _revalidated(self, identity: Identity, project_id: str | None) -> str | None:
        return project_id if project_id and self._access.membership(identity, project_id).allowed else None

    @staticmethod
    def _invalid(rid: str, code: str, message: str, project_id: str | None) -> PulseResponse:
        return PulseResponse(ResponseStatus.INVALID_REQUEST, Intent.UNKNOWN, message, rid or "-", None,
                             error_code=code)


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #


def _valid_id(value) -> bool:
    return isinstance(value, str) and bool(_ID_RE.match(value))


def _citations(result: RetrievalResult) -> tuple[Citation, ...]:
    return tuple(h.citation for h in result.hits)


def _evidence(result: RetrievalResult) -> tuple[Evidence, ...]:
    return tuple(Evidence(h.citation.title, h.citation.record_id, h.snippet) for h in result.hits)


def _replace(resp: PulseResponse, **changes) -> PulseResponse:
    from dataclasses import replace
    return replace(resp, **changes)


def _export_parameters(text: str) -> dict:
    """Parse (not evaluate) the parameters a Phase 5 check would need."""
    tier = re.search(r"\b(?:tier[\s\-_]*|t)([0-3])\b", text, re.I)
    route = re.search(r"\bfrom\s+(" + "|".join(REGIONS) + r")\b.*?\bto\s+(" + "|".join(REGIONS) + r")\b", text)
    return {"data_tier": int(tier.group(1)) if tier else None,
            "source_region": route.group(1) if route else None,
            "target_region": route.group(2) if route else None}


def _fmt_sections(sections: dict) -> str:
    parts = []
    for name, value in sections.items():
        if isinstance(value, dict):
            inner = ", ".join(f"{k}={v}" for k, v in value.items() if k not in ("note",))
            parts.append(f"{name} ({inner})")
    return "; ".join(parts)
