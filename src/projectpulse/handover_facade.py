"""Handover & knowledge-loop part of the ``PulseSkill`` facade (Phase 6).

Mixed into ``PulseSkill``; not used on its own. Two kinds of entry point:

* chat (``_handover``, ``_handover_action_by_chat``): READ-ONLY. Natural language
  never submits, completes, scores, responds, approves or publishes anything.
  Action phrases get an explanation plus the typed action to use, with
  ``recorded=False`` and ``explicit_action_required=True``;
* typed explicit actions (``update_onboarding_item``, ``submit_quiz``,
  ``submit_knowledge_gap``, ``respond_to_knowledge_gap``, ``review_knowledge_gap``)
  that re-resolve identity and project from the trusted context on every call,
  require ``confirm=True`` and are permission-checked in the services.

Identity never comes from request text or parameters: there is no
"on behalf of", target-employee or target-project argument anywhere.
"""

from __future__ import annotations

import re

from projectpulse.core.access_control import public_denial_message
from projectpulse.core.contracts import Intent, PulseResponse, RequestContext, ResponseStatus
from projectpulse.core.identity import Identity
from projectpulse.llm.base import RenderPayload
from projectpulse.models import Action
from projectpulse.services.knowledge_gaps import GapCategory, GapOutcome
from projectpulse.services.onboarding import ProgressOutcome
from projectpulse.services.readiness import QuizOutcome

# Sub-intents inside HANDOVER (first match wins). Deterministic; classification grants nothing.
_KIND_RULES = (
    ("QUIZ_RESULTS", re.compile(r"\bquiz\s+results?\b|\breadiness\s+results?\b|\b(my|their|his|her)\s+scores?\b|"
                                r"\bresults?\b.*\bquiz\b", re.I)),
    ("QUIZ", re.compile(r"\bquiz\b|\breadiness\s+(check|test)\b", re.I)),
    ("PROGRESS_REPORTS", re.compile(r"\bdirect[\s-]reports?\b|\bmy\s+team'?s?\b.*\bprogress\b|\breports'\b", re.I)),
    ("PROGRESS_AGGREGATE", re.compile(r"\b(aggregate|overall|team[\s-]level)\b.*\b(progress|onboarding)\b", re.I)),
    ("PROGRESS", re.compile(r"\bprogress\b", re.I)),
    ("CHECKLIST", re.compile(r"\bchecklist\b|\bday[\s-]?1\b|\bfirst\s+day\b", re.I)),
    ("GAPS", re.compile(r"\bknowledge[\s-]gaps?\b|\bunresolved\b|\bopen\s+questions\b", re.I)),
    ("GOTCHAS", re.compile(r"\bgotchas?\b|\bpitfalls?\b|\blessons\s+learn", re.I)),
    ("KT_PREP", re.compile(r"\bprepare\b.*\b(kt|knowledge\s+transfer)\b|\b(kt|knowledge\s+transfer)\b.*\bprep", re.I)),
    ("KT_SUMMARY", re.compile(r"\bkt\b|\bknowledge\s+transfer\b|\btranscripts?\b", re.I)),
    ("WALKTHROUGH", re.compile(r"\barchitecture\b|\bpipeline\b|\bwalk\s*(me\s+)?through\b|\bwalkthrough\b|"
                               r"\bdesign\b", re.I)),
    ("LEARNING_PATH", re.compile(r"\blearn(ing)?\b|\bstudy\b|\bread\s+first\b", re.I)),
)
_GAP_PREFIX = re.compile(r"^\s*(please\s+)?(raise|submit|log|create)\s+(a\s+)?knowledge[\s-]gap\s*(ping\s*)?"
                         r"(about|on|for|:)?\s*", re.I)

_PROGRESS_MSG = {
    ProgressOutcome.UPDATED: "Checklist item updated (simulated, local runtime record).",
    ProgressOutcome.UNCHANGED: "No change: the item already had that state.",
    ProgressOutcome.NOT_PERMITTED: "Your current role cannot update onboarding progress on this project.",
    ProgressOutcome.NO_CHECKLIST: "There is no Day-1 checklist for your role on this project.",
    ProgressOutcome.UNKNOWN_ITEM: "That item is not on your checklist.",
    ProgressOutcome.CONFIRMATION_REQUIRED: "Confirm the update explicitly (confirm=True). Nothing was changed.",
    ProgressOutcome.STORE_ERROR: "The runtime store is unavailable. Nothing was changed.",
}
_QUIZ_MSG = {
    QuizOutcome.NOT_PERMITTED: "Your current role does not take the readiness quiz on this project.",
    QuizOutcome.INSUFFICIENT_MATERIAL: "There is not enough authorised structured material to build the quiz.",
    QuizOutcome.STALE_QUIZ: "This quiz is out of date or was not issued to you. Generate a new one.",
    QuizOutcome.INCOMPLETE_ANSWERS: "Answer all three questions (A-D) before submitting.",
    QuizOutcome.CONFIRMATION_REQUIRED: "Confirm the submission explicitly (confirm=True). Nothing was recorded.",
    QuizOutcome.STORE_ERROR: "The runtime store is unavailable. Nothing was recorded.",
}
_GAP_MSG = {
    GapOutcome.SUBMITTED: "Simulated knowledge-gap request {rid} submitted{routed}. No Teams message, e-mail or "
                          "notification was sent.",
    GapOutcome.RESPONSE_RECORDED: "Simulated expert response recorded for {rid}. It is PENDING REVIEW and is NOT in "
                                  "the knowledge base until a reviewer approves it.",
    GapOutcome.APPROVED: "Approved. {entry} is now published to the authorised readers shown below.",
    GapOutcome.REJECTED: "Rejected. Nothing was published.",
    GapOutcome.NOT_PERMITTED: "Your current role does not permit that action on this project.",
    GapOutcome.NOT_FOUND: "That knowledge-gap request is not available.",
    GapOutcome.CONFIRMATION_REQUIRED: "Confirm the action explicitly (confirm=True). Nothing was changed.",
    GapOutcome.INVALID_QUESTION: "The question is empty, too long or contains content that cannot be stored.",
    GapOutcome.NOT_A_GAP: "This does not qualify as a knowledge gap, so nothing was submitted.",
    GapOutcome.ALREADY_REQUESTED: "An equivalent request is already open on this project. Nothing new was submitted.",
    GapOutcome.NOT_DESIGNATED_EXPERT: "Only the designated expert can respond to this request.",
    GapOutcome.NO_SIMULATED_RESPONSE: "No synthetic expert response exists for this request in the demo fixtures. "
                                      "Nothing was invented.",
    GapOutcome.INVALID_STATE: "The request is not in a state that allows this action.",
    GapOutcome.SELF_APPROVAL: "You cannot review your own knowledge-gap request.",
    GapOutcome.SEPARATION_OF_DUTIES: "Another approver is available: the responding expert may not approve their "
                                     "own answer.",
    GapOutcome.STALE_PROPOSAL: "The proposal changed or the content hash does not match. Review it again.",
    GapOutcome.VISIBILITY_NOT_CONFIRMED: "Confirm the entry's readers explicitly (confirmed_role_ids): a non-empty "
                                         "subset of the derived visibility. It can be narrowed, never widened.",
    GapOutcome.REASON_REQUIRED: "A rejection needs a reason.",
    GapOutcome.INVALID_ENTRY: "The proposed entry failed validation. Nothing was published.",
    GapOutcome.DUPLICATE_KNOWLEDGE: "An equivalent knowledge entry already exists. Nothing was published.",
    GapOutcome.STORE_ERROR: "The runtime store is unavailable. Nothing was changed.",
}
_DENIED = {QuizOutcome.NOT_PERMITTED, ProgressOutcome.NOT_PERMITTED, GapOutcome.NOT_PERMITTED, GapOutcome.NOT_FOUND,
           GapOutcome.NOT_DESIGNATED_EXPERT, GapOutcome.SELF_APPROVAL, GapOutcome.SEPARATION_OF_DUTIES}


def _status(outcome, ok) -> ResponseStatus:
    if outcome in ok:
        return ResponseStatus.SUCCESS
    return ResponseStatus.ACCESS_DENIED if outcome in _DENIED else ResponseStatus.INVALID_REQUEST


def handover_kind(text: str) -> str:
    for kind, pat in _KIND_RULES:
        if pat.search(text or ""):
            return kind
    return "PACKAGE"


class HandoverFacadeMixin:
    # ------------------------------------------------------------------ #
    # chat (read-only)
    # ------------------------------------------------------------------ #

    def _hresp(self, status, pid, rid, message, data, citations=(), code=None) -> PulseResponse:
        return PulseResponse(status, Intent.HANDOVER, message, rid, pid, data=data, citations=tuple(citations),
                             error_code=code)

    def _handover(self, identity: Identity, pid: str, text: str, rid: str, mode: str | None) -> PulseResponse:
        kind = handover_kind(text)
        if kind == "QUIZ":
            return self._quiz_issue(identity, pid, rid)
        if kind == "QUIZ_RESULTS":
            return self._quiz_results(identity, pid, rid)
        if kind in ("PROGRESS", "CHECKLIST", "PROGRESS_REPORTS", "PROGRESS_AGGREGATE"):
            return self._progress_view(identity, pid, rid, kind)
        if kind == "GAPS":
            return self._gaps_view(identity, pid, rid, mode)
        if not any(self._access.granted_actions(identity, pid, r) for r in (
                "handover.transcripts", "handover.transcripts.compliance", "onboarding.checklists", "kb.entries",
                "architecture")):
            return self._hresp(ResponseStatus.ACCESS_DENIED, pid, rid,
                               "Onboarding and handover material is not available to your current role on this "
                               "project.", {}, code="ACTION_NOT_PERMITTED")
        ans = self._handover_svc.answer(identity, pid, kind, mode)
        facts = {}
        if ans.kind == "PACKAGE":
            for s in ans.payload["sections"]:
                facts[s["title"]] = s["status"].replace("_", " ").lower()
        payload = RenderPayload("handover", self._repo.manifest(pid).name, capability="Pre-KT & Handover Accelerator",
                                question=text, facts=facts)
        data = {"handover": {"kind": ans.kind, "headline": ans.headline, **ans.payload}}
        if ans.retrieval:
            data["retrieval"] = ans.retrieval
        return self._hresp(ResponseStatus.SUCCESS, pid, rid, ans.headline + "\n\n" + self._provider.render(payload),
                           data, ans.citations)

    def _quiz_issue(self, identity: Identity, pid: str, rid: str) -> PulseResponse:
        r = self._quiz.issue(identity, pid)
        if r.outcome is not QuizOutcome.ISSUED:
            return self._hresp(_status(r.outcome, ()), pid, rid, _QUIZ_MSG[r.outcome],
                               {"outcome": r.outcome.value, "recorded": False}, code=r.outcome.value)
        # No answers, explanations, sources or citations before submission.
        return self._hresp(ResponseStatus.SUCCESS, pid, rid,
                           "Readiness self-check: three questions. Submit your answers with the explicit "
                           "submit action. " + r.data["notice"],
                           {"quiz": r.data, "recorded": False, "explicit_action_required": True})

    def _quiz_results(self, identity: Identity, pid: str, rid: str) -> PulseResponse:
        r = self._quiz.results(identity, pid)
        if r.outcome is QuizOutcome.NOT_PERMITTED:
            return self._hresp(ResponseStatus.ACCESS_DENIED, pid, rid,
                               "Readiness results are not available to your current role.", {},
                               code="ACTION_NOT_PERMITTED")
        n = len(r.data.get("attempts", [])) if isinstance(r.data.get("attempts"), list) else 0
        msg = {"OWN": f"You have {n} recorded attempt(s).",
               "DIRECT_REPORTS": f"{n} attempt(s) by your direct reports.",
               "AGGREGATE": "Aggregate readiness only (individual results are not shown to your role)."}[r.data["level"]]
        return self._hresp(ResponseStatus.SUCCESS, pid, rid, msg + " " + r.data["notice"], {"quiz_results": r.data})

    def _progress_view(self, identity: Identity, pid: str, rid: str, kind: str) -> PulseResponse:
        acts = self._access.granted_actions(identity, pid, "onboarding.progress")
        if kind in ("PROGRESS", "CHECKLIST") and Action.READ_OWN not in acts:
            # A generic progress question from a role without own progress: its natural view, if any.
            kind = "PROGRESS_REPORTS" if Action.READ_DIRECT_REPORTS in acts else \
                "PROGRESS_AGGREGATE" if Action.READ_AGGREGATE in acts else kind
        if kind == "PROGRESS_REPORTS":
            r = self._onboarding.report_progress(identity, pid)
        elif kind == "PROGRESS_AGGREGATE":
            r = self._onboarding.aggregate(identity, pid)
        else:
            r = self._onboarding.my_progress(identity, pid)
        if r.outcome is ProgressOutcome.NOT_PERMITTED:
            return self._hresp(ResponseStatus.ACCESS_DENIED, pid, rid,
                               "That onboarding progress view is not available to your current role.", {},
                               code="ACTION_NOT_PERMITTED")
        if r.outcome is ProgressOutcome.NO_CHECKLIST:
            return self._hresp(ResponseStatus.NO_EVIDENCE, pid, rid, r.data["note"], {"onboarding": r.data},
                               code="NO_CHECKLIST")
        can_update = self._access.check(identity, pid, "onboarding.progress",
                                        Action.UPDATE_OWN_ONBOARDING_PROGRESS).allowed and r.data["level"] == "OWN"
        level = r.data["level"]
        if level == "OWN":
            p = r.data["progress"][0]
            msg = f"{p['title']}: {p['completed']} of {p['total']} items complete."
        elif level == "DIRECT_REPORTS":
            msg = f"Onboarding progress for {len(r.data['progress'])} direct report(s) (view only)."
        else:
            msg = r.data.get("note") or (f"{r.data['tracked_joiners']} tracked joiners, mean completion "
                                         f"{r.data['mean_completion_pct']}%.")
        return self._hresp(ResponseStatus.SUCCESS, pid, rid, msg,
                           {"onboarding": r.data, "can_update_own": can_update, "recorded": False})

    def _gaps_view(self, identity: Identity, pid: str, rid: str, mode: str | None) -> PulseResponse:
        r = self._gaps.list_requests(identity, pid)
        kt = self._handover_svc.answer(identity, pid, "UNRESOLVED", mode)
        data = {"knowledge_gaps": r.data if r.outcome is not GapOutcome.NOT_PERMITTED else None,
                "unresolved_kt_questions": kt.payload["unresolved_kt_questions"]}
        if r.outcome is GapOutcome.NOT_PERMITTED and not kt.payload["unresolved_kt_questions"]:
            return self._hresp(ResponseStatus.ACCESS_DENIED, pid, rid,
                               "Knowledge-gap information is not available to your current role.", {},
                               code="ACTION_NOT_PERMITTED")
        reqs = (r.data or {}).get("requests") or []
        open_ = [q for q in reqs if q["state"] not in ("APPROVED", "REJECTED")]
        msg = (f"{len(open_)} open knowledge-gap request(s) visible to you; "
               f"{len(kt.payload['unresolved_kt_questions'])} unresolved question(s) in KT sessions you can read.")
        return self._hresp(ResponseStatus.SUCCESS, pid, rid, msg, data, kt.citations)

    def _handover_action_by_chat(self, identity: Identity, pid: str, resource: str, action: Action, rid: str,
                                 text: str, mode: str | None = None) -> PulseResponse:
        """A chat phrase that names an action: explain and offer the typed action. Never mutates state."""
        base = {"action": action.value, "permitted": True, "recorded": False, "explicit_action_required": True}
        if resource == "handover.quiz":
            resp = self._quiz_issue(identity, pid, rid)
            return resp if resp.status is not ResponseStatus.SUCCESS else \
                PulseResponse(resp.status, Intent.HANDOVER, "Nothing was recorded. " + resp.message, rid, pid,
                              data={**resp.data, **base})
        if resource == "knowledge_gap":
            question = _GAP_PREFIX.sub("", text).strip() or text
            gap = self._gaps.assess(identity, pid, question, mode=mode)
            return self._hresp(ResponseStatus.SUCCESS, pid, rid,
                               "Nothing was submitted. " + gap.note + " Use the explicit submit action, with "
                               "confirmation, to raise the request.", {**base, "knowledge_gap": gap.as_dict()})
        if resource == "onboarding.progress":
            return self._hresp(ResponseStatus.SUCCESS, pid, rid,
                               "Nothing was changed. Checklist items are updated one at a time with the explicit, "
                               "confirmed update action on your own checklist; asking in chat never marks an item "
                               "complete.", base)
        # kb.entries / approve_kb_update
        return self._hresp(ResponseStatus.SUCCESS, pid, rid,
                           "Nothing was approved or published. Knowledge-base updates are reviewed with the explicit "
                           "review action on a specific PENDING_REVIEW request, with the content hash and the "
                           "confirmed readers. Chat text cannot approve, publish, change visibility or move an entry "
                           "to another project.", base)

    def _gap_info(self, identity: Identity, pid: str, text: str, result, mode) -> dict:
        try:
            return self._gaps.assess(identity, pid, text, mode=mode, hits=result.hits).as_dict()
        except Exception:                                   # noqa: BLE001
            return {"category": GapCategory.RETRIEVAL_UNAVAILABLE.value, "recorded": False}

    # ------------------------------------------------------------------ #
    # explicit typed actions
    # ------------------------------------------------------------------ #

    def _hctx(self, context: RequestContext):
        ctx = self._action_context(context)
        if isinstance(ctx, PulseResponse):
            return PulseResponse(ctx.status, Intent.HANDOVER, ctx.message, ctx.request_id, ctx.active_project_id,
                                 error_code=ctx.error_code)
        return ctx

    def handover_package(self, context: RequestContext, mode: str | None = None) -> PulseResponse:
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        return self._with_generation(self._handover, identity, pid, "onboarding package", context.request_id, mode)

    def onboarding_progress(self, context: RequestContext, scope: str = "own") -> PulseResponse:
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        kind = {"own": "PROGRESS", "direct_reports": "PROGRESS_REPORTS", "aggregate": "PROGRESS_AGGREGATE"}.get(
            scope, "PROGRESS")
        return self._progress_view(identity, pid, context.request_id, kind)

    def update_onboarding_item(self, context: RequestContext, item_id: str, completed: bool, *,
                               confirm: bool = False) -> PulseResponse:
        """Explicit action: mark ONE item of the caller's OWN checklist complete/incomplete."""
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        r = self._onboarding.set_item(identity, pid, str(item_id), bool(completed), confirm=confirm is True)
        ok = (ProgressOutcome.UPDATED, ProgressOutcome.UNCHANGED)
        return self._hresp(_status(r.outcome, ok), pid, context.request_id, _PROGRESS_MSG[r.outcome],
                           {"outcome": r.outcome.value, "recorded": r.outcome is ProgressOutcome.UPDATED,
                            "onboarding": r.data or None},
                           code=None if r.outcome in ok else r.outcome.value)

    def readiness_quiz(self, context: RequestContext) -> PulseResponse:
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        return self._quiz_issue(identity, pid, context.request_id)

    def submit_quiz(self, context: RequestContext, quiz_id: str, answers: dict, *,
                    confirm: bool = False) -> PulseResponse:
        """Explicit action: submit answers; deterministic scoring; evidence shown only afterwards."""
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        r = self._quiz.submit(identity, pid, str(quiz_id), answers, confirm=confirm is True)
        if r.outcome is not QuizOutcome.SCORED:
            return self._hresp(_status(r.outcome, ()), pid, context.request_id, _QUIZ_MSG[r.outcome],
                               {"outcome": r.outcome.value, "recorded": False}, code=r.outcome.value)
        return self._hresp(ResponseStatus.SUCCESS, pid, context.request_id,
                           f"Score {r.data['score']} of {r.data['total']}. {r.data['notice']}",
                           {"quiz_result": r.data, "outcome": r.outcome.value, "recorded": True}, r.citations)

    def quiz_results(self, context: RequestContext) -> PulseResponse:
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        return self._quiz_results(identity, pid, context.request_id)

    def _gap_response(self, identity, pid, rid, r) -> PulseResponse:
        ok = (GapOutcome.SUBMITTED, GapOutcome.RESPONSE_RECORDED, GapOutcome.APPROVED, GapOutcome.REJECTED)
        req = r.request if r.outcome in ok else None       # never echo a request on failure
        msg = _GAP_MSG[r.outcome].format(
            rid=(req or {}).get("request_id", ""),
            routed=f" and routed to {req['expert']}" if req and req.get("expert") else
            (" (no designated expert found in the project records)" if req else ""),
            entry=r.data.get("published_entry_id", ""))
        data = {"outcome": r.outcome.value, "recorded": r.outcome in ok, "simulated": True,
                "knowledge_gap_request": req, **{k: v for k, v in r.data.items() if k != "gap"}}
        if "gap" in r.data:
            data["knowledge_gap"] = r.data["gap"]
        return self._hresp(_status(r.outcome, ok), pid, rid, msg, data,
                           code=None if r.outcome in ok else r.outcome.value)

    def submit_knowledge_gap(self, context: RequestContext, question: str, *, confirm: bool = False,
                             mode: str | None = None) -> PulseResponse:
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        return self._gap_response(identity, pid, context.request_id,
                                  self._gaps.submit(identity, pid, question, confirm=confirm is True, mode=mode))

    def respond_to_knowledge_gap(self, context: RequestContext, request_id: str, *,
                                 confirm: bool = False) -> PulseResponse:
        """SIMULATED: the designated expert releases the pre-written synthetic fixture response."""
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        return self._gap_response(identity, pid, context.request_id,
                                  self._gaps.record_expert_response(identity, pid, str(request_id),
                                                                    confirm=confirm is True))

    def review_knowledge_gap(self, context: RequestContext, request_id: str, *, approve: bool,
                             content_hash: str = "", confirmed_role_ids=None, reason: str = "",
                             confirm: bool = False) -> PulseResponse:
        """Human review: approve (publishes through the KB service) or reject with a reason."""
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        r = self._gaps.decide(identity, pid, str(request_id), approve=approve is True, content_hash=str(content_hash),
                              confirmed_role_ids=confirmed_role_ids, reason=str(reason or ""),
                              confirm=confirm is True)
        return self._gap_response(identity, pid, context.request_id, r)

    def knowledge_gap_requests(self, context: RequestContext) -> PulseResponse:
        ctx = self._hctx(context)
        if isinstance(ctx, PulseResponse):
            return ctx
        identity, pid = ctx
        r = self._gaps.list_requests(identity, pid)
        if r.outcome is GapOutcome.NOT_PERMITTED:
            return self._hresp(ResponseStatus.ACCESS_DENIED, pid, context.request_id, public_denial_message(), {},
                               code="ACTION_NOT_PERMITTED")
        return self._hresp(ResponseStatus.SUCCESS, pid, context.request_id,
                           f"{len(r.data.get('requests') or [])} knowledge-gap request(s) visible to you.",
                           {"knowledge_gaps": r.data,
                            "can_submit": self._access.check(identity, pid, "knowledge_gap",
                                                             Action.SUBMIT_KNOWLEDGE_GAP).allowed,
                            "can_review": self._access.check(identity, pid, "kb.entries",
                                                             Action.APPROVE_KB_UPDATE).allowed})
