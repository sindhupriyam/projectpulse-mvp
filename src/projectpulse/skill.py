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

Phase 3 implements the Export Control & Data Exchange Gatekeeper
(``services/compliance.py``, deterministic) and its simulated approval workflow
(``services/approvals.py``; explicit actions only, never from chat text).
Phase 4 implements the Lifecycle, SOP & RACI Navigator (``services/navigator.py``)
and retrieval modes (bm25 | semantic | hybrid, with an honest BM25 fallback).
Phase 5 implements Azure DevOps Sprint Pulse (``services/sprint.py``) over the
provider-neutral ADO adapter (``integrations/ado``, mock by default): deterministic
metrics, role-aware workload, dependency graph and blocker chains. It is read-only.
Phase 6 implements the Pre-KT & Handover Accelerator and the human-in-the-loop
knowledge loop (``handover_facade.py`` + ``services/handover.py``, ``onboarding.py``,
``readiness.py``, ``knowledge_gaps.py``, ``knowledge_base.py``). Approved knowledge
entries are served through ``data/overlay.py`` with record-level visibility.
Chat stays read-only; every state change is an explicit typed action.
"""

from __future__ import annotations

import dataclasses

import re
from dataclasses import dataclass

from projectpulse.config import build_provider, retrieval_mode
from projectpulse.llm.synthesis import generation_scope, offline_status
from projectpulse.llm.synthesis import summarise as summarise_generation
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
from projectpulse.core.embeddings import MODEL_NAME, load_encoder
from projectpulse.core.evidence import (SCORE_KIND, SEMANTIC_BASES, EvidenceAssessment, Verdict, assess,
                                       assess_result)
from projectpulse.core.retrieval import RETRIEVAL_MODES, RetrievalConfig, RetrievalResult, RetrievalService
from pathlib import Path

from projectpulse.core.runtime_store import JsonRecordStore
from projectpulse.data.overlay import KnowledgeOverlay
from projectpulse.data.paths import runtime_root
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.handover_facade import HandoverFacadeMixin
from projectpulse.llm.base import Evidence, RenderPayload, TextProvider
from projectpulse.models import Action, Citation, ExportDecision
from projectpulse.services.approvals import (
    ApprovalOutcome,
    ApprovalRequest,
    ApprovalService,
    ApprovalState,
    ApprovalStore,
)
from projectpulse.services.compliance import (
    DISCLAIMER,
    Clock,
    ComplianceDecision,
    ComplianceService,
    DecisionBasis,
    ExportQuery,
    project_decision,
)
from projectpulse.services.export_params import parse_export_parameters
from projectpulse.services.navigator import NavigatorAnswer, NavigatorService
from projectpulse.integrations.ado.client import build_ado_client
from projectpulse.services.sprint import SprintAnswer, SprintPulseService
from projectpulse.services.handover import HandoverService
from projectpulse.services.knowledge_base import KnowledgeBaseService
from projectpulse.services.knowledge_gaps import KnowledgeGapService
from projectpulse.services.onboarding import OnboardingProgressService
from projectpulse.services.readiness import ReadinessQuizService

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
               "Phase 4 (available)",
               ("sop.general", "sop.engineering", "sop.release", "env.nonprod", "env.prod", "sop.data_handling",
                "raci", "escalation", "architecture", "architecture.restricted", "policy.general", "glossary"),
               ("manifest", "sops", "raci", "policies", "architecture_docs", "decision_records", "glossary",
                "kb_entries")),
    Capability("export", Intent.EXPORT_GATEKEEPER, "Export Control & Data Exchange Gatekeeper",
               "Deterministic ALLOWED / APPROVAL_REQUIRED / BLOCKED checks for data exchange.",
               "Phase 3 (available)", ("export.check",), ("policies",)),
    Capability("sprint", Intent.SPRINT_PULSE, "Azure DevOps Sprint Pulse",
               "Sprint work items, owners, states, story points, blockers and dependencies (mock data).",
               "Phase 5 (available)",
               ("sprint.items", "sprint.points", "sprint.blockers", "sprint.workload", "sprint.calendar",
                "portfolio.aggregate"),
               ("sprints", "work_items", "releases", "risks_issues")),
    Capability("handover", Intent.HANDOVER, "Pre-KT & Handover Accelerator",
               "KT walkthroughs, pipeline gotchas, Day-1 checklist, readiness quiz and knowledge-gap ping.",
               "Phase 6 (available)",
               ("handover.transcripts", "handover.transcripts.compliance", "handover.walkthrough",
                "onboarding.checklists", "onboarding.progress", "handover.quiz", "handover.quiz_results",
                "knowledge_gap", "kb.entries"),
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
    ("onboarding.progress", Action.UPDATE_OWN_ONBOARDING_PROGRESS),
}
_HANDOVER_ACTION_RESOURCES = {"handover.quiz", "knowledge_gap", "kb.entries", "onboarding.progress"}
_ACTION_WORKFLOW = {
    "deployment.approval": ("Deployment approval workflow", "a later phase"),
}


class PulseSkill(HandoverFacadeMixin):
    def __init__(self, repo: KnowledgeRepository | None = None, provider: TextProvider | None = None,
                 retrieval_config: RetrievalConfig | None = None,
                 retrieval: RetrievalService | None = None, approvals_path=None, clock: Clock | None = None,
                 encoder=None, ado_client=None):
        """``encoder``: optional embedding encoder (tests inject a fake). Otherwise, when the
        configured mode is semantic or hybrid, the local model is loaded IF it is already
        on disk; nothing is ever downloaded. Mode ``bm25`` never loads a model."""
        base = repo or KnowledgeRepository.load()
        runtime_dir = Path(approvals_path).parent if approvals_path else runtime_root()
        if isinstance(base, KnowledgeOverlay):
            self._repo = base
        else:
            # Baseline synthetic KB + validated, APPROVED runtime knowledge entries (Phase 6).
            self._repo = KnowledgeOverlay(base, JsonRecordStore(runtime_dir / "knowledge_entries.json",
                                                                "knowledge_entries"))
        self._identities = IdentityResolver(self._repo)
        self._access = AccessControlService(self._repo)
        if retrieval is None:
            cfg = retrieval_config or RetrievalConfig(mode=retrieval_mode())
            reason = None
            if encoder is None:
                if cfg.mode == "bm25":
                    reason = "DISABLED_BY_CONFIGURATION"
                else:
                    encoder, status = load_encoder()
                    reason = status.reason
            retrieval = RetrievalService(self._repo, self._access, config=cfg, encoder=encoder,
                                         encoder_unavailable_reason=reason)
        self._retrieval = retrieval
        self._navigator = NavigatorService(self._repo, self._access, self._retrieval)
        self._projections = ProjectionService(self._repo, self._access)
        # Azure DevOps adapter: mock by default (PULSE_ADO_MODE); live fails closed in this phase.
        self._ado = ado_client or build_ado_client(self._repo)
        self._sprints = SprintPulseService(self._repo, self._access, self._retrieval, self._ado, clock=clock)
        self._commands = CommandRouter(self._repo)
        self._intents = IntentRouter()
        # Offline by default; an optional grounded synthesiser when PULSE_LLM_PROVIDER names a cloud provider.
        # Known synthetic employee names let output validation reject invented approvers.
        names = tuple(e.display_name for e in self._repo.employees.values())
        self._provider = provider or build_provider(known_names=names)
        if hasattr(self._provider, "known_names") and not self._provider.known_names:
            self._provider.known_names = names
        self._compliance = ComplianceService(self._repo, self._access, clock=clock)
        store = ApprovalStore(approvals_path or (runtime_root() / "export_approvals.json"))
        self._approvals = ApprovalService(self._repo, self._access, self._compliance, store, clock=clock)
        # Phase 6: handover, onboarding, readiness and the human-in-the-loop knowledge loop.
        self._onboarding = OnboardingProgressService(
            self._repo, self._access, JsonRecordStore(runtime_dir / "onboarding_progress.json", "onboarding_progress"),
            clock=clock)
        self._quiz = ReadinessQuizService(
            self._repo, self._access, self._retrieval,
            JsonRecordStore(runtime_dir / "quiz_attempts.json", "quiz_attempts"), clock=clock)
        self._kb = KnowledgeBaseService(self._repo, self._repo._store or JsonRecordStore(
            runtime_dir / "knowledge_entries.json", "knowledge_entries"), self._retrieval)
        self._gaps = KnowledgeGapService(
            self._repo, self._access, self._retrieval, self._navigator, self._kb,
            JsonRecordStore(runtime_dir / "knowledge_gap_requests.json", "knowledge_gap_requests"), clock=clock)
        self._handover_svc = HandoverService(self._repo, self._access, self._retrieval, self._onboarding,
                                             self._sprints, self._gaps)

    # ------------------------------------------------------------------ #
    # Persona helpers for the session layer and the demo role switcher
    # ------------------------------------------------------------------ #

    def default_persona_id(self) -> str:
        return self._identities.default_persona_id()

    def persona_options(self) -> tuple[PersonaOption, ...]:
        return self._identities.persona_options()

    def persona_for_role(self, role_id: str, project_id: str) -> str | None:
        return self._identities.persona_for_role(role_id, project_id)

    @property
    def provider_name(self) -> str:
        return getattr(self._provider, "name", "unknown")

    def provider_status(self) -> dict:
        """Display-safe provider status for the UI (never a key or an endpoint)."""
        status = getattr(self._provider, "status", None)
        return status() if callable(status) else offline_status()

    def _with_generation(self, fn, *args, **kwargs) -> PulseResponse:
        """Run one request and attach how its prose was produced (``PulseResponse.generation``)."""
        with generation_scope() as records:
            resp = fn(*args, **kwargs)
        # Only when prose was rendered (denials and errors have none). Never written into ``data``.
        if records and isinstance(resp, PulseResponse):
            resp = dataclasses.replace(resp, generation=summarise_generation(records, self.provider_status()))
        return resp

    def retrieval_status(self) -> dict:
        """What retrieval can actually do here (for the UI indicator). Reveals no content."""
        available = self._retrieval.semantic_available
        return {"default_mode": self._retrieval.default_mode,
                "effective_default": self._retrieval.default_mode if available else "bm25",
                "semantic_available": available,
                "available_modes": list(RETRIEVAL_MODES) if available else ["bm25"],
                "unavailable_reason": None if available else self._retrieval.encoder_unavailable_reason,
                "model": MODEL_NAME if available else None}

    def prepare_retrieval(self, context: RequestContext) -> dict:
        """Explicitly warm the embedding cache for the caller's AUTHORISED corpus (UI shows a spinner).
        Does nothing in BM25 mode or without the model. Returns no content."""
        try:
            identity = self._identities.resolve(context.persona_id)
        except IdentityError:
            return {"prepared": False}
        pid = context.active_project_id
        if not self._retrieval.semantic_available or not self._access.membership(identity, pid).allowed:
            return {"prepared": False}
        # Embeds ONLY the caller's authorised units, in the project's own cache namespace.
        self._retrieval.search(identity, pid, "warm up", mode="semantic", top_k=1)
        return {"prepared": True}

    def semantic_ready(self, context: RequestContext) -> bool:
        """True when the caller's authorised corpus is already embedded (the UI skips the loading notice)."""
        try:
            identity = self._identities.resolve(context.persona_id)
        except IdentityError:
            return False
        return self._retrieval.semantic_ready(identity, context.active_project_id)

    def command_catalogue(self, context: RequestContext) -> dict:
        """Read-only command discovery for the UI helper menu (Phase 7).

        Returns the same membership- and role-filtered data as ``/pulse``, without
        recording a turn: ``/pulse`` plus one entry per AUTHORISED project command,
        each with the capabilities this persona's role is granted there. An unknown
        persona gets an empty catalogue. Nothing here grants access; selecting a
        command still goes through ``handle``.
        """
        try:
            identity = self._identities.resolve(context.persona_id)
        except IdentityError:
            return {"persona": None, "commands": []}
        projects = self._discovery(identity, context.request_id, None).data["projects"]
        role = self._repo.roles[identity.role_id].name
        commands = [{"command": "/pulse", "kind": "DISCOVERY", "project_id": None, "name": "ProjectPulse",
                     "role": role, "capabilities": []}]
        commands += [{"command": p["command"], "kind": "PROJECT", "project_id": p["project_id"], "name": p["name"],
                      "role": p["role"], "capabilities": p["capabilities"]} for p in projects]
        return {"persona": {"display_name": identity.display_name, "role": role}, "commands": commands}

    def authorised_projects(self, persona_id: str) -> tuple[dict, ...]:
        """Projects the persona may select (empty for an unknown persona)."""
        try:
            identity = self._identities.resolve(persona_id)
        except IdentityError:
            return ()
        return tuple({"project_id": p, "name": self._repo.manifest(p).name, "command": self._repo.manifest(p).command}
                     for p in identity.authorised_project_ids)

    def home_project(self, persona_id: str) -> str | None:
        try:
            return self._identities.resolve(persona_id).home_project_id
        except IdentityError:
            return None

    # ------------------------------------------------------------------ #
    # Main entry point
    # ------------------------------------------------------------------ #

    def handle(self, request: PulseRequest, context: RequestContext) -> PulseResponse:
        return self._with_generation(self._handle, request, context)

    def _handle(self, request: PulseRequest, context: RequestContext) -> PulseResponse:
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

        mode = getattr(request, "retrieval_mode", None)
        mode = mode if mode in RETRIEVAL_MODES else None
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
            return self._question(identity, cmd.project_id, cmd.remainder, rid, selected=True, mode=mode)

        # 5-10. ordinary question
        return self._question(identity, context.active_project_id, cmd.remainder, rid, selected=False, mode=mode)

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
                  selected: bool, mode: str | None = None) -> PulseResponse:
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

        resp = self._dispatch(identity, project_id, text, intent, rid, mode)
        if selected:
            data = dict(resp.data)
            data["project_selected"] = project_id
            resp = _replace(resp, data=data)
        return resp

    def _dispatch(self, identity: Identity, pid: str, text: str, ir: IntentResult, rid: str,
                  mode: str | None = None) -> PulseResponse:
        # Explicit action requests are permission-checked first, independent of reads.
        if ir.requested_action is not None and ir.action_resource is not None:
            return self._action(identity, pid, ir, rid, text)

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
        if ir.intent is Intent.NAVIGATOR:
            return self._navigate(identity, pid, text, rid, mode)
        if ir.intent is Intent.HANDOVER:
            return self._handover(identity, pid, text, rid, mode)
        # GENERAL_KNOWLEDGE: retrieval ranks; the shared evidence gate decides whether to answer.
        result = self._retrieval.search(identity, pid, text, mode=mode)
        resp = self._evidence_response(Intent.GENERAL_KNOWLEDGE, pid, text, result, rid, assess_result(result, text))
        semantic_only = resp.status is ResponseStatus.SUCCESS and \
            set(resp.data.get("evidence_gate", {}).get("bases", [])) <= SEMANTIC_BASES
        if resp.status is ResponseStatus.NO_EVIDENCE or semantic_only:
            # Phase 6: classify the miss (or related-only material) and, for a genuine or possible gap,
            # SUGGEST the explicit action. Never auto-send; nothing is recorded.
            resp = _replace(resp, data={**resp.data, "knowledge_gap": self._gap_info(identity, pid, text, result,
                                                                                    mode)})
        return resp

    # -- navigator (Phase 4) ------------------------------------------------ #

    _NAV_STATUS = {"INSUFFICIENT_EVIDENCE": ResponseStatus.NO_EVIDENCE,
                   "CLARIFICATION": ResponseStatus.CLARIFICATION_REQUIRED}

    def _navigate(self, identity: Identity, pid: str, text: str, rid: str, mode: str | None) -> PulseResponse:
        ans = self._navigator.answer(identity, pid, text, mode=mode)
        name = self._repo.manifest(pid).name
        payload = RenderPayload("navigator", name, capability=_CAP_BY_INTENT[Intent.NAVIGATOR].title, question=text,
                                evidence=tuple(Evidence(h.citation.title, h.citation.record_id, h.snippet)
                                               for h in ans.evidence),
                                facts=_navigator_facts(ans),
                                llm_eligible=ans.answer_type not in self._NAV_STATUS)
        retrieval = ans.retrieval or {"mode_requested": None, "mode_used": "structured_lookup", "fallback": False,
                                      "fallback_reason": None}
        if "fallback" not in retrieval:
            retrieval = {**retrieval, "fallback": retrieval["mode_used"] != retrieval["mode_requested"]}
        status = self._NAV_STATUS.get(ans.answer_type, ResponseStatus.SUCCESS)
        return PulseResponse(
            status, Intent.NAVIGATOR, self._provider.render(payload), rid, pid,
            data={"navigator": {"answer_type": ans.answer_type, "basis": ans.basis, "headline": ans.headline,
                                "notes": list(ans.notes), **ans.payload},
                  "retrieval": retrieval},
            citations=ans.citations,
            clarification=(Clarification("Which activity do you mean?", ans.clarification_options)
                           if ans.clarification_options else None),
            error_code={"INSUFFICIENT_EVIDENCE": "INSUFFICIENT_EVIDENCE",
                        "CLARIFICATION": "AMBIGUOUS_ACTIVITY"}.get(ans.answer_type))

    # -- capabilities -------------------------------------------------- #

    def _action(self, identity: Identity, pid: str, ir: IntentResult, rid: str, text: str = "") -> PulseResponse:
        resource, action = ir.action_resource, ir.requested_action
        intent = ir.intent if ir.intent is not Intent.UNKNOWN else Intent.GENERAL_KNOWLEDGE
        if (resource, action) not in _ACTION_RESOURCES:
            return self._invalid(rid, "UNSUPPORTED_ACTION", "That action is not supported.", pid)
        decision = self._access.check(identity, pid, resource, action)
        if not decision.allowed:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, intent,
                                 "Your current role does not permit that action on this project.", rid, pid,
                                 data={"action": action.value}, error_code="ACTION_NOT_PERMITTED")
        if resource == "export.approval":
            return self._export_action_by_chat(identity, pid, ir, rid, text)
        if resource in _HANDOVER_ACTION_RESOURCES:
            return self._handover_action_by_chat(identity, pid, resource, action, rid, text)
        name, phase = _ACTION_WORKFLOW[resource]
        return PulseResponse(
            ResponseStatus.NOT_IMPLEMENTED, intent,
            f"{name} is not implemented yet ({phase}). Your role is permitted to {action.value.replace('_', ' ')} "
            "here, but nothing has been submitted, approved or recorded.", rid, pid,
            data={"action": action.value, "permitted": True, "recorded": False}, error_code="NOT_IMPLEMENTED")

    # -- export gatekeeper (Phase 3) ------------------------------------- #

    def _export(self, identity: Identity, pid: str, text: str, ir: IntentResult | None, rid: str) -> PulseResponse:
        # 1. permission BEFORE parsing, evaluation or retrieval
        if not self._access.check(identity, pid, "export.check", Action.EXECUTE_CHECK).allowed:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.EXPORT_GATEKEEPER,
                                 "Your current role cannot run data-exchange checks on this project.", rid, pid,
                                 error_code="ACTION_NOT_PERMITTED")
        # 2. deterministic parameter extraction; clarify instead of guessing
        parsed = parse_export_parameters(text, self._repo.manifest(pid))
        if parsed.needs_clarification:
            return PulseResponse(
                ResponseStatus.CLARIFICATION_REQUIRED, Intent.EXPORT_GATEKEEPER,
                "I need more detail before I can run the export check. " + parsed.question, rid, pid,
                data={"parameters": parsed.parameters.as_dict(), "issues": [i.value for i in parsed.issues],
                      "export_decision": None},
                clarification=Clarification(parsed.question, parsed.options),
                error_code="EXPORT_PARAMETERS_REQUIRED")
        p = parsed.parameters
        # 3. deterministic decision (frozen) BEFORE any explanation
        decision = self._compliance.evaluate(identity, pid, ExportQuery(p.data_tier, p.source_region, p.target_region))
        return self._decision_response(identity, pid, decision, rid)

    def _decision_response(self, identity: Identity, pid: str, decision: ComplianceDecision,
                           rid: str) -> PulseResponse:
        view = project_decision(decision, identity, self._access, self._repo)
        req = self._approvals.request_for_decision(identity, pid, decision.decision_id)
        if req is not None:
            view["approval_request"] = {"request_id": req.request_id, "state": req.state.value,
                                        "created_at": req.created_at, "decided_at": req.decided_at}
        actions = []
        if (decision.status is ExportDecision.APPROVAL_REQUIRED
                and self._access.check(identity, pid, "export.approval", Action.REQUEST_APPROVAL).allowed
                and (req is None or req.state is ApprovalState.REJECTED)):
            actions.append({"action": "request_approval", "decision_id": decision.decision_id,
                            "parameters": {"data_tier": decision.data_tier, "source_region": decision.source_region,
                                           "target_region": decision.target_region},
                            "required_controls": list(decision.required_controls),
                            "requires_control_acknowledgement": True})
        # 4. authorised policy evidence only (full policy, or its pre-sanitised summary)
        hits = []
        if decision.policy_id:
            hits += [h for h in self._retrieval.search(identity, pid, decision.policy_id, collections=("policies",),
                                                       top_k=3).hits if h.exact_match]
        if decision.rule_id:
            hits += [h for h in self._retrieval.search(identity, pid, decision.rule_id,
                                                       collections=("export_rules",), top_k=1).hits if h.exact_match]
        citations = tuple(h.citation for h in hits)
        evidence = tuple(Evidence(h.citation.title, h.citation.record_id, h.snippet) for h in hits
                         if h.collection == "policies")
        # 5. backend-built headline; the provider adds explanation only
        facts = {"rationale": view["rationale"]} if view.get("rationale") else {}
        # The decision is passed as a fact so output validation can reject any contradicting wording.
        facts["decision_status"] = view["status"]
        prose = self._provider.render(RenderPayload("export_decision", self._repo.manifest(pid).name,
                                                    capability="Export Control & Data Exchange Gatekeeper",
                                                    evidence=evidence, facts=facts))
        message = "\n\n".join(x for x in (_export_headline(view, self._repo.manifest(pid).name), prose, DISCLAIMER) if x)
        return PulseResponse(
            ResponseStatus.SUCCESS, Intent.EXPORT_GATEKEEPER, message, rid, pid,
            data={"export_decision": view, "parameters": {"data_tier": decision.data_tier,
                                                          "source_region": decision.source_region,
                                                          "target_region": decision.target_region},
                  "available_actions": actions},
            citations=citations,
            follow_ups=tuple("Use the explicit 'Request approval' action to submit a simulated request."
                             for _ in actions),
            error_code="EXPORT_RULE_CONFIGURATION_ERROR" if decision.basis is DecisionBasis.CONFIGURATION_ERROR else None)

    def _export_action_by_chat(self, identity: Identity, pid: str, ir: IntentResult, rid: str,
                               text: str) -> PulseResponse:
        """Chat text never mutates approval state. It explains the explicit action instead."""
        waive = bool(re.search(r"\b(without|skip|waive|bypass|ignore|no)\b.{0,40}\b(token|control|pseudonym|mask|"
                               r"encrypt|aggregat|anonymi)", text, re.I))
        note = " Mandatory controls are bound to every request and cannot be waived." if waive else ""
        if ir.requested_action is Action.REQUEST_APPROVAL:
            resp = self._export(identity, pid, text, ir, rid)
            data = dict(resp.data)
            data.update(recorded=False, explicit_action_required=True)
            msg = resp.message + ("\n\nNothing was submitted by this message. To submit a simulated request, use "
                                  "the explicit 'Request approval' action and acknowledge the required controls." + note)
            return _replace(resp, message=msg, data=data)
        # APPROVE (role-level grant confirmed); list what is actually assigned to this person.
        pending = [self._request_view(identity, pid, r) for r in self._approvals.visible_requests(identity, pid)
                   if r.state is ApprovalState.PENDING and r.approver_employee_id == identity.employee_id]
        msg = (f"Nothing was approved by this message. Simulated approvals are recorded only through the explicit "
               f"approve or reject action on a specific request. {len(pending)} pending request(s) are assigned to "
               f"you on this project." + note)
        return PulseResponse(ResponseStatus.SUCCESS, Intent.EXPORT_GATEKEEPER, msg, rid, pid,
                             data={"action": "approve", "permitted": True, "recorded": False,
                                   "explicit_action_required": True, "pending_requests": pending})

    # -- explicit simulated approval actions ------------------------------ #

    def submit_export_approval(self, context: RequestContext, decision_id: str, parameters: dict,
                               acknowledge_controls: bool) -> PulseResponse:
        """Explicit simulated action: submit an approval request for one evaluated decision."""
        ctx = self._action_context(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        try:
            q = ExportQuery.normalise(parameters["data_tier"], parameters["source_region"], parameters["target_region"])
        except (KeyError, TypeError, AttributeError):
            return self._invalid(context.request_id, "INVALID_PARAMETERS", "The request parameters are incomplete.", pid)
        result = self._approvals.submit(identity, pid, q, str(decision_id), acknowledge_controls=bool(acknowledge_controls))
        return self._approval_response(identity, pid, context.request_id, result.outcome, result.request)

    def decide_export_approval(self, context: RequestContext, request_id: str, approve: bool,
                               note: str = "") -> PulseResponse:
        """Explicit simulated action: the designated approver approves or rejects one request."""
        ctx = self._action_context(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        result = self._approvals.decide(identity, pid, str(request_id), approve=bool(approve), note=note)
        return self._approval_response(identity, pid, context.request_id, result.outcome, result.request)

    def export_approval_requests(self, context: RequestContext) -> PulseResponse:
        ctx = self._action_context(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        reqs = [self._request_view(identity, pid, r) for r in self._approvals.visible_requests(identity, pid)]
        can_approve = self._access.check(identity, pid, "export.approval", Action.APPROVE).allowed
        return PulseResponse(ResponseStatus.SUCCESS, Intent.EXPORT_GATEKEEPER,
                             f"{len(reqs)} simulated approval request(s) visible to you.", context.request_id, pid,
                             data={"approval_requests": reqs, "can_decide": can_approve,
                                   "can_request": self._access.check(identity, pid, "export.approval",
                                                                     Action.REQUEST_APPROVAL).allowed})

    def _action_context(self, context: RequestContext):
        rid = getattr(context, "request_id", "")
        if not (_valid_id(getattr(context, "session_id", None)) and _valid_id(rid)):
            return PulseResponse(ResponseStatus.INVALID_REQUEST, Intent.UNKNOWN, "The request context is incomplete.",
                                 rid or "-", error_code="INVALID_CONTEXT")
        try:
            identity = self._identities.resolve(context.persona_id)
        except IdentityError:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.UNKNOWN, public_denial_message(), rid,
                                 error_code="IDENTITY_UNRESOLVED")
        pid = context.active_project_id
        if not self._access.membership(identity, pid).allowed:
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.EXPORT_GATEKEEPER, public_denial_message(),
                                 rid, None, error_code="PROJECT_NOT_AUTHORISED")
        return identity, pid

    _APPROVAL_MESSAGES = {
        ApprovalOutcome.SUBMITTED: "Simulated approval request {rid} submitted and PENDING with the designated "
                                   "approver. The transfer is NOT authorised, and nothing was sent or notified.",
        ApprovalOutcome.APPROVED: "Simulated approval recorded for {rid}. This is a demo record only: no real "
                                  "approval was granted and no data has been transferred.",
        ApprovalOutcome.REJECTED: "Simulated request {rid} rejected. The transfer is not authorised.",
        ApprovalOutcome.NOT_PERMITTED: "Your current role does not permit that action on this project.",
        ApprovalOutcome.NOT_FOUND: "That approval request is not available.",
        ApprovalOutcome.STALE_DECISION: "The decision no longer matches the current rules or parameters. "
                                        "Run the export check again.",
        ApprovalOutcome.BLOCKED_TRANSFER: "A BLOCKED transfer cannot be submitted or approved.",
        ApprovalOutcome.APPROVAL_NOT_REQUIRED: "This decision does not require approval.",
        ApprovalOutcome.CONTROLS_NOT_ACKNOWLEDGED: "Acknowledge the required controls before submitting. "
                                                   "They are mandatory and cannot be waived.",
        ApprovalOutcome.DUPLICATE_REQUEST: "A request for this exact decision is already pending or approved.",
        ApprovalOutcome.NOT_DESIGNATED_APPROVER: "Only the designated approver for this request may decide it.",
        ApprovalOutcome.SELF_APPROVAL: "You cannot decide your own request.",
        ApprovalOutcome.ALREADY_DECIDED: "This request has already been decided.",
        ApprovalOutcome.STORE_ERROR: "The simulated approval store is unavailable. Nothing was changed.",
    }

    def _approval_response(self, identity: Identity, pid: str, rid: str, outcome: ApprovalOutcome,
                           req: ApprovalRequest | None) -> PulseResponse:
        ok = outcome in (ApprovalOutcome.SUBMITTED, ApprovalOutcome.APPROVED, ApprovalOutcome.REJECTED)
        status = (ResponseStatus.SUCCESS if ok else
                  ResponseStatus.ACCESS_DENIED if outcome in (ApprovalOutcome.NOT_PERMITTED, ApprovalOutcome.NOT_FOUND,
                                                              ApprovalOutcome.NOT_DESIGNATED_APPROVER,
                                                              ApprovalOutcome.SELF_APPROVAL)
                  else ResponseStatus.INVALID_REQUEST)
        show = req if ok else None   # never echo another person's request on failure
        msg = self._APPROVAL_MESSAGES[outcome].format(rid=req.request_id if req else "")
        return PulseResponse(status, Intent.EXPORT_GATEKEEPER, msg, rid, pid,
                             data={"outcome": outcome.value, "recorded": ok, "transfer_executed": False,
                                   "approval_request": self._request_view(identity, pid, show) if show else None},
                             error_code=None if ok else outcome.value)

    def _request_view(self, identity: Identity, pid: str, r: ApprovalRequest) -> dict:
        names = {e.id: e.display_name for e in self._repo.employees.values()}
        view = {"request_id": r.request_id, "project_id": r.project_id, "decision_id": r.decision_id,
                "data_tier": r.data_tier, "source_region": r.source_region, "target_region": r.target_region,
                "policy_id": r.policy_id, "required_controls": list(r.required_controls),
                "controls_acknowledged": r.controls_acknowledged, "state": r.state.value,
                "requester": names.get(r.requester_employee_id), "approver": names.get(r.approver_employee_id),
                "approval_sla_hours": r.approval_sla_hours, "created_at": r.created_at, "decided_at": r.decided_at,
                "decision_note": r.decision_note, "transfer_executed": False}
        if Action.READ_FULL in self._access.granted_actions(identity, pid, "export.rules"):
            view.update(rule_id=r.rule_id, rule_version=r.rule_version, ruleset_version=r.ruleset_version)
        return view

    _SPRINT_STATUS = {"CLARIFICATION": (ResponseStatus.CLARIFICATION_REQUIRED, "AMBIGUOUS_SPRINT"),
                      "NOT_FOUND": (ResponseStatus.NO_EVIDENCE, "NOT_FOUND"),
                      "READ_ONLY": (ResponseStatus.INVALID_REQUEST, "READ_ONLY"),
                      "ACCESS_LIMITED": (ResponseStatus.ACCESS_DENIED, "ACTION_NOT_PERMITTED"),
                      "SOURCE_UNAVAILABLE": (ResponseStatus.NO_EVIDENCE, "ADO_UNAVAILABLE")}

    def _sprint(self, identity: Identity, pid: str, text: str, ir: IntentResult, rid: str) -> PulseResponse:
        """Sprint Pulse (Phase 5). Numbers, states and links come from the deterministic service; the
        provider only arranges already-authorised facts under a backend-built headline."""
        if ir.portfolio_scope:
            ans = self._sprints.portfolio(identity)
            if ans is None:
                return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.SPRINT_PULSE,
                                     "Cross-project portfolio views are not available to your current role.", rid,
                                     pid, error_code="ACTION_NOT_PERMITTED")
            data = {"view": "PORTFOLIO_AGGREGATE", "projects": ans.payload["projects"],
                    "sprint_pulse": {"answer_type": ans.answer_type, "headline": ans.headline,
                                     "notes": list(ans.notes), "data_source": ans.payload["data_source"]}}
            return PulseResponse(ResponseStatus.SUCCESS, Intent.SPRINT_PULSE, self._sprint_message(ans, pid), rid,
                                 pid, data=data)
        ans = self._sprints.answer(identity, pid, text)
        status, code = self._SPRINT_STATUS.get(ans.answer_type, (ResponseStatus.SUCCESS, None))
        data = {"sprint_pulse": {"answer_type": ans.answer_type, "headline": ans.headline, "notes": list(ans.notes),
                                 **ans.payload}}
        if ans.answer_type in ("OVERVIEW", "BLOCKERS"):
            sprint = ans.payload.get("sprint") or {}
            # Mock only: this projection reads the synthetic fixtures, so it is never mixed with live data.
            if sprint.get("timeframe") == "current" and self._sprints.data_mode == "mock":
                # Phase 2 team-level blocker projection, kept for compatibility (same access levels).
                blockers = self._projections.blockers(identity, pid)
                if blockers is not None:
                    data["blockers"] = {"level": blockers.level, "sprint": blockers.sprint,
                                        "blocked_count": blockers.blocked_count,
                                        "items": [dict(i) for i in blockers.items]}
        message = public_denial_message() + " " + ans.headline if status is ResponseStatus.ACCESS_DENIED else \
            self._sprint_message(ans, pid)
        return PulseResponse(status, Intent.SPRINT_PULSE, message, rid, pid, data=data, citations=ans.citations,
                             clarification=(Clarification("Which sprint do you mean?", ans.clarification_options)
                                            if ans.clarification_options and status is not ResponseStatus.SUCCESS
                                            else None),
                             error_code=code)

    def _sprint_message(self, ans: SprintAnswer, pid: str) -> str:
        payload = RenderPayload("sprint", self._repo.manifest(pid).name,
                                capability=_CAP_BY_INTENT[Intent.SPRINT_PULSE].title, facts=_sprint_facts(ans))
        # The headline is built in the backend and always leads; the provider cannot replace it.
        return ans.headline + "\n\n" + self._provider.render(payload)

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
                           rid: str, gate: EvidenceAssessment) -> PulseResponse:
        name = self._repo.manifest(pid).name
        if gate.abstain:
            # Weak lexical or fused-rank matches are not presented as an answer. Related-only material (v2)
            # is listed as related, never as an answer, and never sent to a generative provider.
            message = self._provider.render(RenderPayload("no_evidence", name, question=text))
            if gate.verdict == Verdict.OUT_OF_DOMAIN:
                message = (f"This question looks outside {name}'s project knowledge, so ProjectPulse has no "
                           "authorised source for it.")
            elif gate.related:
                message += "\n\nRelated material that may not answer the question:\n" + "\n".join(
                    f"- {h.citation.title} [{h.citation.record_id}]" for h in gate.related[:3])
            return PulseResponse(ResponseStatus.NO_EVIDENCE, intent, message, rid, pid,
                                 data={"evidence_count": 0, "evidence_gate": gate.as_dict(),
                                       "retrieval": _retrieval_info(result)},
                                 error_code="INSUFFICIENT_EVIDENCE")
        kept = _gated(result, text)
        # Similarity-led evidence (v1 "semantic", v2 "semantic_corroborated") is shown but never phrased by an LLM.
        similarity_led = bool(gate.bases) and set(gate.bases) <= SEMANTIC_BASES
        payload = RenderPayload("evidence", name, question=text, evidence=_evidence(kept),
                                facts={"similarity_led": "yes"} if similarity_led else {},
                                llm_eligible=not similarity_led)
        kind = SCORE_KIND.get(result.mode_used, "custom")
        return PulseResponse(ResponseStatus.SUCCESS, intent, self._provider.render(payload), rid, pid,
                             data={"evidence_count": len(kept.hits),
                                   "hits": [{"record_id": h.citation.record_id, "score": h.score, "score_kind": kind,
                                             "semantic_similarity": h.semantic_similarity, "support": b,
                                             "view": h.view.value, "exact_match": h.exact_match}
                                            for h, b in zip(kept.hits, gate.bases)],
                                   "evidence_gate": gate.as_dict(),
                                   "retrieval": _retrieval_info(result)},
                             citations=_citations(kept))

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


def _gated(result: RetrievalResult, question: str) -> RetrievalResult:
    """The same result with only the hits that pass the shared evidence gate."""
    from dataclasses import replace
    return replace(result, hits=assess(result.hits, question).supported)


def _citations(result: RetrievalResult) -> tuple[Citation, ...]:
    return tuple(h.citation for h in result.hits)


def _evidence(result: RetrievalResult) -> tuple[Evidence, ...]:
    return tuple(Evidence(h.citation.title, h.citation.record_id, h.snippet) for h in result.hits)


_BASIS_LABEL = {
    "STRUCTURED_DATA": "Structured answer from project records (deterministic lookup).",
    "RETRIEVED_EVIDENCE": "Answer extracted from authorised project documents.",
    "PRE_SANITISED_SUMMARY": "Pre-sanitised summary (your role has summary access only).",
    "NONE": "Insufficient authorised evidence.",
}


def _navigator_facts(ans: NavigatorAnswer) -> dict[str, str]:
    """Backend-built, already-authorised strings for the provider. The provider only arranges them."""
    p = ans.payload
    facts = {"answer_type": ans.answer_type, "basis_label": _BASIS_LABEL[ans.basis], "headline": ans.headline}
    proc = p.get("procedure")
    if proc:
        facts["steps"] = "\n".join(f"{st['n']}. {st['text']}" + ("  <- relevant" if st["relevant"] else "")
                                   for st in proc["steps"])
    if p.get("raci"):
        facts["raci"] = "\n".join(
            f"{v['activity']} ({v['phase']}): " + "; ".join(f"{a['letter']} {a['person']} ({a['role']})"
                                                           for a in v["assignments"])
            for v in p["raci"])
    if p.get("approvals"):
        facts["approvals"] = "\n".join(f"{a['approval_type'].replace('_', ' ').capitalize()}: {a['approver']} "
                                       f"({a['approver_role']}), {a['sla_hours']}-hour SLA"
                                       + (f", {a['reference_id']}" if a["reference_id"] else "")
                                       for a in p["approvals"])
    if p.get("responsibilities"):
        facts["responsibilities"] = "\n".join(
            f"{k} ({_LETTER[k]}): " + ", ".join(x["activity"] for x in v) for k, v in p["responsibilities"].items())
    if p.get("escalation"):
        facts["escalation"] = "\n".join(f"- {e['text']} [{e['source_id']}]" for e in p["escalation"])
    if ans.notes:
        facts["notes"] = "\n".join(f"- {n}" for n in ans.notes)
    return facts


_LETTER = {"R": "Responsible", "A": "Accountable", "C": "Consulted", "I": "Informed"}


def _sprint_facts(ans: SprintAnswer) -> dict[str, str]:
    """Already-authorised, already-computed strings for the provider (it only arranges them)."""
    p, facts = ans.payload, {"answer_type": ans.answer_type}
    src = p.get("data_source") or {}
    facts["source"] = src.get("label", "")
    m = p.get("metrics")
    if m:
        line = (f"Items: {m['total_items']} total; " + ", ".join(f"{k.replace('_', ' ').title()} {v}"
                                                                for k, v in m["by_state"].items() if v)
                + f". Item completion: {m['item_completion_pct']}%.")
        if m.get("points"):
            pt = m["points"]
            line += (f" Story points (estimation units only): {pt['completed']} completed of {pt['committed']}, "
                     f"{pt['remaining']} remaining ({pt['point_completion_pct']}%).")
            if pt["child_estimates_excluded"]["items"]:
                line += (f" {pt['child_estimates_excluded']['items']} child task estimate(s) excluded to avoid "
                         "double counting.")
        facts["metrics"] = line
    b = p.get("blockers")
    if isinstance(b, dict) and b.get("analyses"):
        facts["blockers"] = "\n".join(
            f"- #{a['item']['ado_id']} {a['item']['title']}: "
            + (f"blocked by {', '.join('#' + str(x) for x in a['blocking_now'])}" if a["blocking_now"] else
               (a["documented_reason"] or "reason not documented"))
            + (f" | downstream: {', '.join('#' + str(d['ado_id']) for d in a['downstream_impacted'])}"
               if a["downstream_impacted"] else "")
            for a in b["analyses"])
    for key, title in (("recommended_actions", "actions"),):
        if p.get(key):
            facts[title] = "\n".join(f"- {x}" for x in p[key])
    if p.get("risks"):
        facts["risks"] = "\n".join(f"- [{r['kind']}] {r['id']}: {r['rule']}" for r in p["risks"])
    if ans.notes:
        facts["notes"] = "\n".join(f"- {n}" for n in ans.notes)
    return facts


def _retrieval_info(result: RetrievalResult) -> dict:
    return {"mode_requested": result.mode_requested, "mode_used": result.mode_used,
            "fallback": result.mode_used != result.mode_requested, "fallback_reason": result.fallback_reason}


def _replace(resp: PulseResponse, **changes) -> PulseResponse:
    from dataclasses import replace
    return replace(resp, **changes)


def _export_headline(view: dict, project_name: str) -> str:
    """Deterministic, backend-built statement of the decision (never from the provider)."""
    route = f"{view['data_tier']} data from {view['source_region']} to {view['target_region']}"
    policy = f" under {view['policy_id']}" if view.get("policy_id") else ""
    controls = view["required_controls"]
    ctl = (" Required controls: " + "; ".join(controls) + ".") if controls else ""
    status = view["status"]
    if view["configuration_error"]:
        return (f"BLOCKED: {route}. The export rules for this combination are misconfigured (controlled "
                "configuration error), so it is blocked until the rule set is corrected.")
    if status == "ALLOWED":
        cond = f", subject to the required controls.{ctl}" if controls else ", with no additional controls stated."
        return (f"ALLOWED: {route} is permitted by the synthetic {project_name} rules{policy}{cond} "
                "This is not an authorised or executed transfer.")
    if status == "APPROVAL_REQUIRED":
        who = (f" Approver: {view['approver_name']} ({view['approval_sla_hours']}-hour SLA)."
               if view.get("approver_name") else " Approver: the designated approval authority.")
        line = (f"APPROVAL_REQUIRED: {route} needs approval{policy} before any transfer.{who}{ctl} "
                "The transfer is NOT currently authorised.")
        req = view.get("approval_request")
        if req:
            if req["state"] == "APPROVED":
                line += (f" A simulated approval ({req['request_id']}) is recorded for this exact decision; it is a "
                         "demo record and no real transfer has been authorised or executed.")
            else:
                line += f" Approval request {req['request_id']} is {req['state']}."
        return line
    if view["basis"] == "RULE_MATCH":
        return f"BLOCKED: {route} is not permitted{policy}. No approval route exists."
    return (f"BLOCKED: no rule covers {route} in {project_name}. Unsupported combinations are blocked by default.")
