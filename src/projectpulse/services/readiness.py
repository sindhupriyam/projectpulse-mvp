"""Three-question readiness self-check (Phase 6). Deterministic and evidence-grounded.

Questions are built only from STRUCTURED, authorised project records, never by
an LLM and never from similarity:

1. ``APPROVER``: who approves a role-relevant governance activity (manifest governance);
2. ``SLA``: the documented SLA of another governance activity;
3. ``RACI``: who is Accountable for an activity in which the caller's role is Responsible.

Every question has a stable ID, choices, a topic, source record IDs and the
version of those sources. The pre-submission projection never contains the
answer key, explanations or sources. The key is recomputed from the same
records at submission; if any source version changed, the quiz is STALE and
must be regenerated. Submission is explicit, scoring is exact matching, and
each attempt is a separate record bound to employee, project, role and
question versions (``data/runtime/quiz_attempts.json``).

This is a readiness self-check for onboarding, not a performance assessment.
Results follow ``handover.quiz_results``: own results (``read_own``), direct
reports (``read_direct_reports``, People Manager) and aggregates
(``read_aggregate``: Project Architect, Delivery Lead, Tech Lead; groups smaller
than ``MIN_AGG_GROUP`` employees are suppressed).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable

from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.identity import Identity
from projectpulse.models import Action, RaciActivity

QUIZ_NOTICE = ("Readiness self-check for onboarding. It is not a performance assessment and must not be used "
               "as one.")
MIN_AGG_GROUP = 2
SLA_CHOICES = (12, 24, 48, 72)
PASS_MARK = 2

#: Governance activities most relevant to each role, most relevant first (falls back to manifest order).
ROLE_GOVERNANCE = {
    "ROLE-DE": ("CROSS_BORDER_EU_PII", "CROSS_REGION_SUPPLIER_COMMERCIAL", "PRODUCTION_DEPLOYMENT"),
    "ROLE-DS": ("MODEL_PROMOTION", "CROSS_BORDER_EU_PII", "CROSS_REGION_SUPPLIER_COMMERCIAL",
                "PRODUCTION_DEPLOYMENT"),
    "ROLE-FSD": ("PRODUCTION_DEPLOYMENT", "CROSS_BORDER_CUSTOMER_CONTACT"),
    "ROLE-UX": ("PRODUCTION_DEPLOYMENT", "CROSS_BORDER_CUSTOMER_CONTACT"),
}


class QuizOutcome(str, Enum):
    ISSUED = "ISSUED"
    SCORED = "SCORED"
    NOT_PERMITTED = "NOT_PERMITTED"
    INSUFFICIENT_MATERIAL = "INSUFFICIENT_MATERIAL"
    STALE_QUIZ = "STALE_QUIZ"
    INCOMPLETE_ANSWERS = "INCOMPLETE_ANSWERS"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    STORE_ERROR = "STORE_ERROR"


@dataclass(frozen=True)
class _Question:
    question_id: str
    text: str
    choices: tuple[str, ...]          # display order (sorted, so position never encodes the answer)
    answer: str                       # the correct choice TEXT (server side only)
    explanation: str
    topic: str
    source_ids: tuple[str, ...]
    version: str

    def projection(self) -> dict:
        """Pre-submission view: no answer, no explanation, no sources."""
        return {"question_id": self.question_id, "text": self.text, "topic": self.topic, "version": self.version,
                "choices": [{"key": k, "text": c} for k, c in zip("ABCD", self.choices)]}

    def key(self) -> str:
        return "ABCD"[self.choices.index(self.answer)]


@dataclass
class QuizResult:
    outcome: QuizOutcome
    data: dict = field(default_factory=dict)
    citations: tuple = ()


def _h(*parts) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()


class ReadinessQuizService:
    def __init__(self, repo, access: AccessControlService, retrieval, store,
                 clock: Callable[[], datetime] | None = None):
        self._repo = repo
        self._access = access
        self._retrieval = retrieval
        self._store = store                    # JsonRecordStore("quiz_attempts")
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def _now(self) -> str:
        return self._clock().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _names(self) -> dict[str, str]:
        return {e.id: e.display_name for e in self._repo.employees.values()}

    # -- construction ----------------------------------------------------- #

    def _distractors(self, pid: str, correct: str, seed: str, pool: list[str] | None = None) -> list[str]:
        names = self._names()
        pool = pool or sorted({names[m.employee_id] for m in self._repo.manifest(pid).memberships
                               if m.employee_id in names})
        others = sorted((n for n in pool if n != correct), key=lambda n: _h(seed, n))
        return others[:3]

    def _questions(self, identity: Identity, pid: str, topic: str | None = None) -> list[_Question]:
        manifest = self._repo.manifest(pid)
        names = self._names()
        roles = {r.id: r.name for r in self._repo.roles.values()}
        code = pid.removeprefix("PRJ-")
        order = ROLE_GOVERNANCE.get(identity.role_id, ())
        gov = [g for _, g in sorted(enumerate(manifest.governance), key=lambda ig: (
            order.index(ig[1].approval_type) if ig[1].approval_type in order else len(order), ig[0]))]
        out: list[_Question] = []

        def sources(*ids) -> tuple[str, ...]:
            # Only sources the caller may open are kept (the manifest is always among them).
            return tuple(i for i in ids if self._retrieval.open(identity, pid, i) is not None)

        if gov:
            g = gov[0]
            approver = names.get(g.approver_id, g.approver_id)
            qid = f"QZ-{code}-APPROVER-{g.approval_type}"
            label = g.approval_type.replace("_", " ").lower()
            out.append(_Question(
                qid, f"On {manifest.name}, who approves {label} requests?",
                tuple(sorted([approver] + self._distractors(pid, approver, qid))), approver,
                f"{approver} ({roles.get(g.approver_role_id, g.approver_role_id)}) is the designated approver for "
                f"{label}, documented SLA {g.sla_hours} hours" +
                (f", under {g.reference_id}." if sources(g.reference_id) else "."),
                "Governance and approvals", sources(manifest.id, g.reference_id),
                f"{manifest.id}@{manifest.version}"))
        if gov:
            g = gov[1] if len(gov) > 1 else gov[0]
            qid = f"QZ-{code}-SLA-{g.approval_type}"
            label = g.approval_type.replace("_", " ").lower()
            choices = sorted(set(SLA_CHOICES) | {g.sla_hours})
            if len(choices) > 4:
                choices = sorted([g.sla_hours] + [c for c in SLA_CHOICES if c != g.sla_hours][:3])
            out.append(_Question(
                qid, f"What is the documented approval SLA for {label} on {manifest.name}?",
                tuple(f"{c} hours" for c in choices), f"{g.sla_hours} hours",
                f"The documented SLA is {g.sla_hours} hours. It is a target for the approval decision, not a "
                "guaranteed completion time.", "Approval SLAs", sources(manifest.id, g.reference_id),
                f"{manifest.id}@{manifest.version}"))
        raci = [r for r in self._repo.collection(pid, "raci") if isinstance(r, RaciActivity)
                and self._access.record_access(identity, pid, r).view is View.FULL
                and any(a.role_id == identity.role_id and a.letter.value == "R" for a in r.assignments)
                and any(a.letter.value == "A" for a in r.assignments)]
        if topic:
            from projectpulse.core.text import tokens
            t = set(tokens(topic))
            raci.sort(key=lambda r: (-len(t & set(tokens(r.activity))), r.id))
        if raci:
            r = raci[0]
            acc = next(a for a in r.assignments if a.letter.value == "A")
            person = names.get(acc.employee_id, acc.employee_id)
            qid = f"QZ-{code}-RACI-{r.id}"
            out.append(_Question(
                qid, f"Your role is Responsible for '{r.activity}'. Who is Accountable for it?",
                tuple(sorted([person] + self._distractors(pid, person, qid))), person,
                f"{r.id} lists {person} ({roles.get(acc.role_id, acc.role_id)}) as Accountable for "
                f"'{r.activity}'.", "Roles and responsibilities (RACI)", sources(r.id), f"{r.id}@{r.version}"))
        return out[:3]

    @staticmethod
    def _quiz_id(pid: str, identity: Identity, qs: list[_Question]) -> str:
        return "QZ-" + _h(pid, identity.role_id, *(f"{q.question_id}@{q.version}" for q in qs))[:12].upper()

    # -- issue (read-only) -------------------------------------------------- #

    def issue(self, identity: Identity, pid: str, topic: str | None = None) -> QuizResult:
        if not self._access.check(identity, pid, "handover.quiz", Action.TAKE_QUIZ).allowed:
            return QuizResult(QuizOutcome.NOT_PERMITTED)
        qs = self._questions(identity, pid, topic)
        if len(qs) < 3:
            return QuizResult(QuizOutcome.INSUFFICIENT_MATERIAL,
                              {"note": "There is not enough authorised structured material to build three "
                                       "questions for your role on this project."})
        return QuizResult(QuizOutcome.ISSUED, {
            "quiz_id": self._quiz_id(pid, identity, qs), "topic": topic, "questions": [q.projection() for q in qs],
            "notice": QUIZ_NOTICE, "submission": "explicit action: submit_quiz(quiz_id, answers, confirm=True)",
            "recorded": False})

    # -- submit (explicit) ------------------------------------------------ #

    def submit(self, identity: Identity, pid: str, quiz_id: str, answers: dict, *, topic: str | None = None,
               confirm: bool) -> QuizResult:
        if not self._access.check(identity, pid, "handover.quiz", Action.TAKE_QUIZ).allowed:
            return QuizResult(QuizOutcome.NOT_PERMITTED)
        if not confirm:
            return QuizResult(QuizOutcome.CONFIRMATION_REQUIRED)
        qs = self._questions(identity, pid, topic)
        if len(qs) < 3 or self._quiz_id(pid, identity, qs) != str(quiz_id):
            return QuizResult(QuizOutcome.STALE_QUIZ)          # sources changed, or not this caller's quiz
        answers = answers if isinstance(answers, dict) else {}
        given = {q.question_id: str(answers.get(q.question_id, "")).strip().upper() for q in qs}
        if any(v not in "ABCD" or not v for v in given.values()):
            return QuizResult(QuizOutcome.INCOMPLETE_ANSWERS)
        feedback, cites = [], []
        for q in qs:
            ok = given[q.question_id] == q.key()
            feedback.append({"question_id": q.question_id, "text": q.text, "topic": q.topic,
                             "your_answer": given[q.question_id], "correct": ok, "correct_answer": q.key(),
                             "correct_text": q.answer, "explanation": q.explanation,
                             "sources": list(q.source_ids), "version": q.version,
                             "learning_feedback": None if ok else f"Review: {q.topic}."})
            for sid in q.source_ids:
                u = self._retrieval.open(identity, pid, sid)
                if u is not None:
                    cites.append(u.citation)
        score = sum(f["correct"] for f in feedback)
        now = self._now()

        def fn(records):
            n = sum(1 for r in records if r["project_id"] == pid) + 1
            rec = {"attempt_id": f"QA-{pid.removeprefix('PRJ-')}-{n:04d}", "project_id": pid,
                   "employee_id": identity.employee_id, "role_id": identity.role_id, "quiz_id": str(quiz_id),
                   "questions": [{"question_id": q.question_id, "version": q.version} for q in qs],
                   "answers": given, "correct": {f["question_id"]: f["correct"] for f in feedback},
                   "score": score, "total": len(qs), "submitted_at": now, "synthetic": True}
            return records + [rec], rec

        try:
            rec = self._store.transact(fn)
        except Exception:                                   # noqa: BLE001
            return QuizResult(QuizOutcome.STORE_ERROR)
        seen, uniq = set(), []
        for c in cites:
            if c.record_id not in seen:
                seen.add(c.record_id)
                uniq.append(c)
        return QuizResult(QuizOutcome.SCORED, {
            "attempt_id": rec["attempt_id"], "score": score, "total": len(qs), "passed": score >= PASS_MARK,
            "feedback": feedback, "notice": QUIZ_NOTICE, "recorded": True}, tuple(uniq))

    # -- results (privacy) ------------------------------------------------ #

    def results(self, identity: Identity, pid: str) -> QuizResult:
        acts = self._access.granted_actions(identity, pid, "handover.quiz_results")
        attempts = [r for r in self._store.load() if r["project_id"] == pid]
        names = self._names()

        def row(r):
            return {"attempt_id": r["attempt_id"], "employee": names.get(r["employee_id"], r["employee_id"]),
                    "score": r["score"], "total": r["total"], "submitted_at": r["submitted_at"]}

        if Action.READ_OWN in acts:
            own = [row(r) for r in attempts if r["employee_id"] == identity.employee_id]
            return QuizResult(QuizOutcome.SCORED, {"level": "OWN", "attempts": own, "notice": QUIZ_NOTICE})
        if Action.READ_DIRECT_REPORTS in acts:
            emps = self._repo.employees
            mine = [row(r) for r in attempts
                    if (e := emps.get(r["employee_id"])) is not None and e.manager_id == identity.employee_id]
            return QuizResult(QuizOutcome.SCORED, {"level": "DIRECT_REPORTS", "attempts": mine,
                                                   "notice": QUIZ_NOTICE})
        if Action.READ_AGGREGATE in acts:
            people = {r["employee_id"] for r in attempts}
            if len(people) < MIN_AGG_GROUP:
                return QuizResult(QuizOutcome.SCORED, {"level": "AGGREGATE", "suppressed": True,
                                                       "note": f"Fewer than {MIN_AGG_GROUP} people have attempted "
                                                               "the quiz: aggregate suppressed.",
                                                       "notice": QUIZ_NOTICE})
            best = {p: max(r["score"] for r in attempts if r["employee_id"] == p) for p in people}
            return QuizResult(QuizOutcome.SCORED, {
                "level": "AGGREGATE", "suppressed": False, "people": len(people), "attempts": len(attempts),
                "mean_best_score": round(sum(best.values()) / len(best), 2),
                "passed": sum(1 for v in best.values() if v >= PASS_MARK), "notice": QUIZ_NOTICE})
        return QuizResult(QuizOutcome.NOT_PERMITTED)
