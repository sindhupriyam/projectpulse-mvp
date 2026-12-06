"""Framework-independent conversation session.

A ``PulseSession`` holds only: the selected persona ID, the active project ID,
a request counter and per-(persona, project) history. It holds no identity
claims and no cached retrieval results. Every turn goes back through
``PulseSkill.handle``, which re-resolves identity and re-validates the project.

Isolation rules:

* History is keyed by (persona, project). ``history()`` returns only the
  current key's turns, so switching persona or project never shows another
  scope's answers.
* Switching persona resets the active project to the new persona's home
  project, and drops the last response.
* Re-opening a citation calls ``PulseSkill.open_citation`` with the CURRENT
  context, so it is re-authorised every time.

Nothing here is module-level or global; two sessions never share state.
Streamlit (Phase 7) will keep one ``PulseSession`` per browser session.
"""

from __future__ import annotations

from dataclasses import dataclass

from projectpulse.core.access_control import public_denial_message
from projectpulse.core.contracts import Intent, PulseRequest, PulseResponse, RequestContext, ResponseStatus


@dataclass(frozen=True)
class Turn:
    text: str
    response: PulseResponse


class PulseSession:
    def __init__(self, skill, persona_id: str | None = None, session_id: str = "session"):
        self._skill = skill
        self.session_id = session_id
        self._persona_id = persona_id or skill.default_persona_id()
        self._active_project_id = skill.home_project(self._persona_id)
        self._counter = 0
        self._history: dict[tuple[str, str | None], list[Turn]] = {}
        self.last_response: PulseResponse | None = None
        #: Optional ranking preference (bm25 | semantic | hybrid). Grants nothing; None = configured default.
        self.retrieval_mode: str | None = None

    # -- state ---------------------------------------------------------- #

    @property
    def persona_id(self) -> str:
        return self._persona_id

    @property
    def active_project_id(self) -> str | None:
        return self._active_project_id

    def context(self) -> RequestContext:
        return RequestContext(self.session_id, self._next_request_id(), self._persona_id, self._active_project_id)

    def history(self) -> tuple[Turn, ...]:
        return tuple(self._history.get((self._persona_id, self._active_project_id), ()))

    # -- turns ---------------------------------------------------------- #

    def ask(self, text: str) -> PulseResponse:
        resp = self._skill.handle(PulseRequest(text, self.retrieval_mode), self.context())
        if resp.active_project_id != self._active_project_id:
            self._set_project(resp.active_project_id)
        self._history.setdefault((self._persona_id, self._active_project_id), []).append(Turn(text, resp))
        self.last_response = resp
        return resp

    def prepare_retrieval(self) -> dict:
        """Explicitly warm the semantic index for the current persona's authorised corpus."""
        return self._skill.prepare_retrieval(self.context())

    def semantic_ready(self) -> bool:
        """Whether the first semantic query here will be fast (corpus already embedded)."""
        return self._skill.semantic_ready(self.context())

    def open_citation(self, record_id: str) -> PulseResponse:
        return self._skill.open_citation(record_id, self.context())

    # -- explicit simulated actions (never triggered by chat text) --------- #

    def select_project(self, project_id: str) -> PulseResponse:
        """Switch the active project (membership-checked by the skill)."""
        command = next((p["command"] for p in self._skill.authorised_projects(self._persona_id)
                        if p["project_id"] == project_id), None)
        if command is None:
            # Generic denial (reveals nothing about the project); nothing changes.
            return PulseResponse(ResponseStatus.ACCESS_DENIED, Intent.PROJECT_HELP, public_denial_message(),
                                 self.context().request_id, self._active_project_id,
                                 error_code="PROJECT_NOT_AUTHORISED")
        resp = self._skill.handle(PulseRequest(command), self.context())
        if resp.active_project_id != self._active_project_id:
            self._set_project(resp.active_project_id)
        return resp

    def submit_export_approval(self, decision_id: str, parameters: dict, acknowledge_controls: bool) -> PulseResponse:
        return self._skill.submit_export_approval(self.context(), decision_id, parameters, acknowledge_controls)

    def decide_export_approval(self, request_id: str, approve: bool, note: str = "") -> PulseResponse:
        return self._skill.decide_export_approval(self.context(), request_id, approve, note)

    def command_catalogue(self) -> dict:
        """Authorised ``/pulse`` commands for the helper menu (read-only; records no turn)."""
        return self._skill.command_catalogue(self.context())

    def export_approval_requests(self) -> PulseResponse:
        return self._skill.export_approval_requests(self.context())

    # -- Phase 6: handover and knowledge loop (explicit typed actions) ----- #
    # Identity and project always come from this session's context, never from parameters.

    def handover_package(self) -> PulseResponse:
        return self._skill.handover_package(self.context())

    def onboarding_progress(self, scope: str = "own") -> PulseResponse:
        return self._skill.onboarding_progress(self.context(), scope)

    def update_onboarding_item(self, item_id: str, completed: bool, *, confirm: bool = False) -> PulseResponse:
        return self._skill.update_onboarding_item(self.context(), item_id, completed, confirm=confirm)

    def readiness_quiz(self) -> PulseResponse:
        return self._skill.readiness_quiz(self.context())

    def submit_quiz(self, quiz_id: str, answers: dict, *, confirm: bool = False) -> PulseResponse:
        return self._skill.submit_quiz(self.context(), quiz_id, answers, confirm=confirm)

    def quiz_results(self) -> PulseResponse:
        return self._skill.quiz_results(self.context())

    def submit_knowledge_gap(self, question: str, *, confirm: bool = False) -> PulseResponse:
        return self._skill.submit_knowledge_gap(self.context(), question, confirm=confirm)

    def respond_to_knowledge_gap(self, request_id: str, *, confirm: bool = False) -> PulseResponse:
        return self._skill.respond_to_knowledge_gap(self.context(), request_id, confirm=confirm)

    def review_knowledge_gap(self, request_id: str, *, approve: bool, content_hash: str = "",
                             confirmed_role_ids=None, reason: str = "", confirm: bool = False) -> PulseResponse:
        return self._skill.review_knowledge_gap(self.context(), request_id, approve=approve,
                                                content_hash=content_hash, confirmed_role_ids=confirmed_role_ids,
                                                reason=reason, confirm=confirm)

    def knowledge_gap_requests(self) -> PulseResponse:
        return self._skill.knowledge_gap_requests(self.context())

    # -- switching -------------------------------------------------------- #

    def select_persona(self, persona_id: str) -> None:
        """Demo persona switch: a different seeded persona, never an edited role."""
        self._persona_id = persona_id
        self._set_project(self._skill.home_project(persona_id))

    def switch_role(self, role_id: str, project_id: str) -> bool:
        """Role-switcher convenience: pick the seeded persona for (role, project)."""
        persona = self._skill.persona_for_role(role_id, project_id)
        if persona is None:
            return False
        self.select_persona(persona)
        return True

    def _set_project(self, project_id: str | None) -> None:
        self._active_project_id = project_id
        self.last_response = None

    def _next_request_id(self) -> str:
        self._counter += 1
        return f"{self.session_id}-{self._counter:04d}"
