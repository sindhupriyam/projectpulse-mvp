"""Knowledge-gap detection, expert routing and the human-in-the-loop workflow (Phase 6).

Self-healing knowledge loop, with a human approval at every step that changes
the knowledge base:

    detect (read-only) -> explicit submit -> route to an expert -> simulated
    expert response (fixture) -> PENDING_REVIEW -> human approve | reject ->
    publish (KnowledgeBaseService) -> retrieval refresh

States: SUBMITTED -> AWAITING_EXPERT -> RESPONSE_RECEIVED -> PENDING_REVIEW ->
APPROVED | REJECTED. Every transition is an explicit typed call; chat text never
submits, responds, approves or publishes anything.

Detection extends the shared evidence gate (``core/evidence.py``). Categories,
in order: RETRIEVAL_UNAVAILABLE, AMBIGUOUS, ANSWERED, OFF_TOPIC, NOT_PERMITTED,
ALREADY_REQUESTED, POSSIBLE_GAP, KNOWLEDGE_GAP. A retrieval miss alone never
creates a request: detection only SUGGESTS the explicit ``submit_knowledge_gap``
action. Not treated as answers: transcript segments that only ask or defer a
question, and risk/issue tracker records. ANSWERED needs LEXICAL support (exact
ID or topic-term coverage); support from semantic similarity alone means
related material was found, not an answer (POSSIBLE_GAP; submission allowed).
Detection output never names records the caller cannot see.

Routing is deterministic and project-scoped: (1) the single Accountable person
of the best-matching RACI activities (structured RACI only), else (2) the
project member holding ``approve_kb_update`` on ``kb.entries``, else none (the
request says so; no expert is invented). Never another project.

The expert response is SIMULATED: the designated expert explicitly releases the
pre-written synthetic fixture response (``data/fixtures/knowledge_gaps.json``).
No Teams message, e-mail or notification is sent. The proposal lives only in
``data/runtime/knowledge_gap_requests.json`` and is visible only to the expert
and to reviewers; it is never in the retrieval corpus until approved.

Not production storage: single local process, JSON file.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable

from projectpulse.core.access_control import AccessControlService
from projectpulse.core.evidence import MIN_DOMAIN_COVERAGE, SEMANTIC_BASES, assess, evidence_rule, topic_terms
from projectpulse.core.identity import Identity
from projectpulse.data.overlay import RUNTIME_KB_RESOURCE, derive_visibility, forbidden_content
from projectpulse.models import Action, RiskIssue, Sensitivity, Transcript
from projectpulse.services.kt_analysis import unresolved_seqs

MAX_QUESTION_CHARS = 500
MAX_REASON_CHARS = 500
EQUIVALENT_JACCARD = 0.5
SIMULATION_NOTICE = ("Simulated workflow on synthetic data. No Teams message, e-mail or notification was sent, and "
                     "nothing is published without a human reviewer's approval.")
_SENS_ORDER = [Sensitivity.STANDARD, Sensitivity.PII_RELATED, Sensitivity.EXPORT_CONTROLLED]


class GapCategory(str, Enum):
    RETRIEVAL_UNAVAILABLE = "RETRIEVAL_UNAVAILABLE"
    AMBIGUOUS = "AMBIGUOUS"
    ANSWERED = "ANSWERED"
    OFF_TOPIC = "OFF_TOPIC"
    NOT_PERMITTED = "NOT_PERMITTED"
    ALREADY_REQUESTED = "ALREADY_REQUESTED"
    POSSIBLE_GAP = "POSSIBLE_GAP"          # only semantically related material: not a direct answer
    KNOWLEDGE_GAP = "KNOWLEDGE_GAP"


SUBMITTABLE = {GapCategory.KNOWLEDGE_GAP, GapCategory.POSSIBLE_GAP}


class GapState(str, Enum):
    SUBMITTED = "SUBMITTED"
    AWAITING_EXPERT = "AWAITING_EXPERT"
    RESPONSE_RECEIVED = "RESPONSE_RECEIVED"
    PENDING_REVIEW = "PENDING_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


OPEN_STATES = {GapState.SUBMITTED, GapState.AWAITING_EXPERT, GapState.RESPONSE_RECEIVED, GapState.PENDING_REVIEW}


class GapOutcome(str, Enum):
    SUBMITTED = "SUBMITTED"
    RESPONSE_RECORDED = "RESPONSE_RECORDED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    NOT_PERMITTED = "NOT_PERMITTED"
    NOT_FOUND = "NOT_FOUND"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    INVALID_QUESTION = "INVALID_QUESTION"
    NOT_A_GAP = "NOT_A_GAP"
    ALREADY_REQUESTED = "ALREADY_REQUESTED"
    NOT_DESIGNATED_EXPERT = "NOT_DESIGNATED_EXPERT"
    NO_SIMULATED_RESPONSE = "NO_SIMULATED_RESPONSE"
    INVALID_STATE = "INVALID_STATE"
    SELF_APPROVAL = "SELF_APPROVAL"
    SEPARATION_OF_DUTIES = "SEPARATION_OF_DUTIES"
    STALE_PROPOSAL = "STALE_PROPOSAL"
    VISIBILITY_NOT_CONFIRMED = "VISIBILITY_NOT_CONFIRMED"
    REASON_REQUIRED = "REASON_REQUIRED"
    INVALID_ENTRY = "INVALID_ENTRY"
    DUPLICATE_KNOWLEDGE = "DUPLICATE_KNOWLEDGE"
    STORE_ERROR = "STORE_ERROR"


@dataclass(frozen=True)
class GapAssessment:
    category: GapCategory
    expert: dict | None = None
    suggested_action: dict | None = None
    domain_coverage: float | None = None
    note: str = ""

    def as_dict(self) -> dict:
        return {"category": self.category.value, "expert": self.expert, "suggested_action": self.suggested_action,
                "domain_coverage": self.domain_coverage, "note": self.note, "recorded": False}


@dataclass
class GapResult:
    outcome: GapOutcome
    request: dict | None = None
    data: dict = field(default_factory=dict)


def _hash(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def _jaccard(a: str, b: str) -> float:
    x, y = topic_terms(a), topic_terms(b)
    return len(x & y) / len(x | y) if x and y else 0.0


class KnowledgeGapService:
    def __init__(self, repo, access: AccessControlService, retrieval, navigator, kb, store,
                 clock: Callable[[], datetime] | None = None):
        self._repo = repo                      # KnowledgeOverlay (or repository)
        self._access = access
        self._retrieval = retrieval
        self._navigator = navigator
        self._kb = kb                          # KnowledgeBaseService
        self._store = store                    # JsonRecordStore("knowledge_gap_requests")
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def _now(self) -> str:
        return self._clock().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _names(self) -> dict[str, str]:
        return {e.id: e.display_name for e in self._repo.employees.values()}

    def _members(self, pid: str) -> dict[str, str]:
        return {m.employee_id: m.role_id for m in self._repo.manifest(pid).memberships}

    # ------------------------------------------------------------------ #
    # Routing (deterministic, structured records only)
    # ------------------------------------------------------------------ #

    def route(self, identity: Identity, pid: str, question: str) -> dict | None:
        members = self._members(pid)
        names = self._names()
        roles = {r.id: r.name for r in self._repo.roles.values()}
        matches = self._navigator.match_activities(identity, pid, question)
        if matches:
            top = matches[0][1]
            tied = [a for a, s in matches if s == top]
            acc = {x.employee_id for a in tied for x in a.assignments if x.letter.value == "A"}
            acc = {e for e in acc if e in members}
            if len(acc) == 1:
                emp = acc.pop()
                return {"employee_id": emp, "name": names.get(emp, emp), "role": roles.get(members[emp]),
                        "basis": "RACI_ACCOUNTABLE", "source_ids": sorted(a.id for a in tied),
                        "topic": " / ".join(sorted({a.activity for a in tied}))}
        approvers = sorted(e for e, r in members.items()
                           if Action.APPROVE_KB_UPDATE in self._access.resource(RUNTIME_KB_RESOURCE).grants.get(r, ()))
        if len(approvers) == 1:
            emp = approvers[0]
            return {"employee_id": emp, "name": names.get(emp, emp), "role": roles.get(members[emp]),
                    "basis": "KB_APPROVER", "source_ids": [self._repo.manifest(pid).id], "topic": None}
        return None

    # ------------------------------------------------------------------ #
    # Detection (read-only; never creates a request)
    # ------------------------------------------------------------------ #

    def _answers(self, identity: Identity, pid: str, question: str, hits) -> str | None:
        """How the evidence supports ``question``: ``"LEXICAL"`` (exact ID or topic-term coverage),
        ``"SEMANTIC_ONLY"`` (similarity alone: related material, not an answer) or None.

        The shared gate decides support; on top of it, transcript segments that only ask or defer a
        question and risk/issue tracker records (they record that a problem exists) never count."""
        gate = assess(hits, question)
        kinds = set()
        # v2: semantically related, in-domain hits never answer; they make a POSSIBLE_GAP.
        pairs = list(zip(gate.supported, gate.bases)) + [(h, "semantic") for h in gate.related]
        for h, basis in pairs:
            rec = self._repo.get(h.citation.record_id)
            if isinstance(rec, RiskIssue):
                continue
            if isinstance(rec, Transcript) and h.citation.section:
                try:
                    seq = int(h.citation.section.split()[1])
                except (IndexError, ValueError):
                    seq = -1
                if seq in unresolved_seqs(rec):
                    continue
            # Similarity-led support (v1 "semantic", v2 "semantic_corroborated") is related material, not a
            # lexical answer: the question can still be a POSSIBLE_GAP.
            kinds.add("SEMANTIC_ONLY" if basis in SEMANTIC_BASES else "LEXICAL")
        return "LEXICAL" if "LEXICAL" in kinds else ("SEMANTIC_ONLY" if kinds else None)

    def assess(self, identity: Identity, pid: str, question: str, *, mode: str | None = None,
               hits=None) -> GapAssessment:
        question = (question or "")[:MAX_QUESTION_CHARS]
        try:
            if hits is None:
                hits = self._retrieval.search(identity, pid, question, mode=mode).hits
            # v2: IDF-weighted relevance over the caller's authorised corpus; v1: unweighted coverage.
            coverage = (self._retrieval.domain_relevance(identity, pid, question) if evidence_rule() == "v2"
                        else self._retrieval.domain_coverage(identity, pid, question))
        except Exception:                                   # noqa: BLE001 - never guess after a failure
            return GapAssessment(GapCategory.RETRIEVAL_UNAVAILABLE,
                                 note="Retrieval is temporarily unavailable. Nothing was concluded or recorded; "
                                      "please try again.")
        if len(topic_terms(question)) < 2:
            return GapAssessment(GapCategory.AMBIGUOUS, domain_coverage=coverage,
                                 note="The question is too short to tell what is missing. Add the system, process "
                                      "or step you mean.")
        support = self._answers(identity, pid, question, hits)
        if support == "LEXICAL":
            return GapAssessment(GapCategory.ANSWERED, domain_coverage=coverage,
                                 note="Authorised project evidence already covers this question.")
        if coverage is not None and coverage < MIN_DOMAIN_COVERAGE:
            return GapAssessment(GapCategory.OFF_TOPIC, domain_coverage=coverage,
                                 note="Most of this question's terms do not occur in this project's knowledge, so it "
                                      "looks outside the project's scope. No knowledge-gap request is suggested.")
        if not self._access.check(identity, pid, "knowledge_gap", Action.SUBMIT_KNOWLEDGE_GAP).allowed:
            return GapAssessment(GapCategory.NOT_PERMITTED, domain_coverage=coverage,
                                 note="No authorised evidence was found. Your current role cannot submit "
                                      "knowledge-gap requests; ask your project lead.")
        if self._equivalent_open(pid, question) is not None:
            return GapAssessment(GapCategory.ALREADY_REQUESTED, domain_coverage=coverage,
                                 note="An equivalent knowledge-gap request is already open on this project.")
        expert = self.route(identity, pid, question)
        related = support == "SEMANTIC_ONLY"
        return GapAssessment(
            GapCategory.POSSIBLE_GAP if related else GapCategory.KNOWLEDGE_GAP, expert=self._public_expert(expert),
            domain_coverage=coverage,
            suggested_action={"action": "submit_knowledge_gap", "question": question, "requires_confirmation": True,
                              "auto_send": False},
            note=("Only related material was found (by semantic similarity); no authorised source answers this "
                  "directly. If it does not answer your question, you can explicitly submit a knowledge-gap request"
                  if related else
                  "No authorised evidence answers this. You can explicitly submit a knowledge-gap request")
                 + (f"; it would be routed to {expert['name']} ({expert['role']})." if expert else
                    "; no designated expert was found in the project records, so a reviewer would need to assign one."))

    @staticmethod
    def _public_expert(expert: dict | None) -> dict | None:
        return None if expert is None else {k: expert[k] for k in ("name", "role", "basis")}

    def _equivalent_open(self, pid: str, question: str, exclude_states=()) -> dict | None:
        for r in self._store.load():
            if r["project_id"] == pid and GapState(r["state"]) in OPEN_STATES - set(exclude_states) \
                    and _jaccard(r["question"], question) >= EQUIVALENT_JACCARD:
                return r
        return None

    # ------------------------------------------------------------------ #
    # Explicit actions
    # ------------------------------------------------------------------ #

    def submit(self, identity: Identity, pid: str, question: str, *, confirm: bool,
               mode: str | None = None) -> GapResult:
        if not self._access.check(identity, pid, "knowledge_gap", Action.SUBMIT_KNOWLEDGE_GAP).allowed:
            return GapResult(GapOutcome.NOT_PERMITTED)
        question = " ".join(str(question or "").split())
        if not question or len(question) > MAX_QUESTION_CHARS or forbidden_content([question]):
            return GapResult(GapOutcome.INVALID_QUESTION)
        if not confirm:
            return GapResult(GapOutcome.CONFIRMATION_REQUIRED)
        gap = self.assess(identity, pid, question, mode=mode)
        if gap.category is GapCategory.ALREADY_REQUESTED:
            return GapResult(GapOutcome.ALREADY_REQUESTED)
        if gap.category not in SUBMITTABLE:
            return GapResult(GapOutcome.NOT_A_GAP, data={"gap": gap.as_dict()})
        expert = self.route(identity, pid, question)
        now = self._now()

        def fn(rows):
            if any(r["project_id"] == pid and GapState(r["state"]) in OPEN_STATES
                   and _jaccard(r["question"], question) >= EQUIVALENT_JACCARD for r in rows):
                return None, None
            n = sum(1 for r in rows if r["project_id"] == pid) + 1
            hist = [{"state": GapState.SUBMITTED.value, "at": now, "by": identity.employee_id}]
            state = GapState.SUBMITTED
            if expert is not None:
                state = GapState.AWAITING_EXPERT
                hist.append({"state": state.value, "at": now, "by": "system:routing",
                             "note": f"Routed by {expert['basis']} ({', '.join(expert['source_ids'])})."})
            rec = {"request_id": f"KGR-{pid.removeprefix('PRJ-')}-{n:04d}", "project_id": pid,
                   "requester_id": identity.employee_id, "question": question,
                   "topic": (expert or {}).get("topic") or "General project knowledge", "expert_id": expert["employee_id"] if expert else None,
                   "routing": {k: expert[k] for k in ("basis", "source_ids")} if expert else
                   {"basis": "NONE", "source_ids": []},
                   "evidence": {"category": gap.category.value, "domain_coverage": gap.domain_coverage},
                   "state": state.value, "created_at": now, "updated_at": now, "history": hist,
                   "proposal": None, "proposed_entry_id": None, "content_hash": None, "decision": None,
                   "synthetic": True}
            return rows + [rec], rec

        try:
            rec = self._store.transact(fn)
        except Exception:                                   # noqa: BLE001
            return GapResult(GapOutcome.STORE_ERROR)
        if rec is None:
            return GapResult(GapOutcome.ALREADY_REQUESTED)
        return GapResult(GapOutcome.SUBMITTED, self.view(identity, pid, rec))

    def _get(self, pid: str, request_id: str) -> dict | None:
        return next((r for r in self._store.load() if r["request_id"] == request_id and r["project_id"] == pid), None)

    def _fixture_for(self, pid: str, rec: dict):
        for f in self._repo.knowledge_gap_fixtures(pid):
            if f.routed_to_id == rec["expert_id"] and f.response.responder_id == rec["expert_id"] \
                    and _jaccard(f.question, rec["question"]) >= EQUIVALENT_JACCARD:
                return f
        return None

    def _proposal(self, pid: str, rec: dict, fixture) -> dict:
        """The proposed KB entry, built only from the request, the fixture response and structured records."""
        m = self._repo.manifest(pid)
        members = self._members(pid)
        context = [self._repo.get(i) for i in fixture.context_record_ids]
        context = [c for c in context if c is not None and c.project_id == pid]
        vis = derive_visibility(self._repo.base if hasattr(self._repo, "base") else self._repo, pid,
                                [c.id for c in context], [rec["question"], fixture.response.text])
        sens = max((c.sensitivity for c in context if c.sensitivity in _SENS_ORDER), key=_SENS_ORDER.index,
                   default=Sensitivity.STANDARD)
        eid = fixture.proposed_kb_entry_id
        return {
            "id": eid, "project_id": pid, "synthetic": True,
            "source": {"system": "PROJECT_KB", "document_id": eid, "title": rec["question"],
                       "locator": f"sim://kb/{m.slug}/kb-entries/{eid}"},
            "classification": vis.classification.value, "sensitivity": sens.value,
            "access": {"resource": RUNTIME_KB_RESOURCE, "summary_id": None, "restricted_terms": [],
                       "allowed_role_ids": list(vis.allowed_role_ids)},
            "owner_role_id": members.get(fixture.response.responder_id, "ROLE-TL"),
            "owner_id": fixture.response.responder_id, "version": "1.0",
            "created_at": fixture.response.responded_at, "updated_at": fixture.response.responded_at,
            "related_ids": [c.id for c in context],
            "question": rec["question"], "answer": fixture.response.text, "origin": "KNOWLEDGE_GAP",
            "approved_by_id": "", "approved_on": "", "tags": list(fixture.proposed_kb_tags),
        }

    def record_expert_response(self, identity: Identity, pid: str, request_id: str, *, confirm: bool) -> GapResult:
        """SIMULATED: the designated expert explicitly releases the pre-written fixture response."""
        rec = self._get(pid, request_id)
        if rec is None or rec["expert_id"] != identity.employee_id:
            # Same answer for "no such request" and "not routed to you": nothing is revealed.
            return GapResult(GapOutcome.NOT_DESIGNATED_EXPERT if rec is not None and self._visible(identity, pid, rec)
                             else GapOutcome.NOT_FOUND)
        if GapState(rec["state"]) is not GapState.AWAITING_EXPERT:
            return GapResult(GapOutcome.INVALID_STATE)
        if not confirm:
            return GapResult(GapOutcome.CONFIRMATION_REQUIRED)
        fixture = self._fixture_for(pid, rec)
        if fixture is None:
            return GapResult(GapOutcome.NO_SIMULATED_RESPONSE)
        proposal = self._proposal(pid, rec, fixture)
        now = self._now()

        def fn(rows):
            r = next((x for x in rows if x["request_id"] == request_id and x["project_id"] == pid), None)
            if r is None or GapState(r["state"]) is not GapState.AWAITING_EXPERT:
                return None, None
            r["history"] += [{"state": GapState.RESPONSE_RECEIVED.value, "at": now, "by": identity.employee_id,
                              "note": f"Simulated response released from synthetic fixture {fixture.id}."},
                             {"state": GapState.PENDING_REVIEW.value, "at": now, "by": "system:workflow"}]
            r.update(state=GapState.PENDING_REVIEW.value, updated_at=now, proposal=proposal,
                     proposed_entry_id=proposal["id"], content_hash=_hash(proposal),
                     response={"responder_id": fixture.response.responder_id,
                               "responded_at": fixture.response.responded_at, "fixture_id": fixture.id,
                               "simulated": True})
            return rows, r

        try:
            r = self._store.transact(fn)
        except Exception:                                   # noqa: BLE001
            return GapResult(GapOutcome.STORE_ERROR)
        if r is None:
            return GapResult(GapOutcome.INVALID_STATE)
        return GapResult(GapOutcome.RESPONSE_RECORDED, self.view(identity, pid, r))

    # -- review ------------------------------------------------------------ #

    def visibility_review(self, pid: str, rec: dict) -> dict:
        """The derived (conservative) visibility of the proposal, for the reviewer to confirm."""
        p = rec.get("proposal") or {}
        vis = derive_visibility(self._repo.base if hasattr(self._repo, "base") else self._repo, pid,
                                p.get("related_ids", []), [p.get("question", ""), p.get("answer", "")])
        roles = {r.id: r.name for r in self._repo.roles.values()}
        return {"resource": RUNTIME_KB_RESOURCE, "classification": vis.classification.value,
                "allowed_role_ids": list(vis.allowed_role_ids),
                "allowed_roles": [roles.get(r, r) for r in vis.allowed_role_ids],
                "excluded_roles": [roles.get(r, r) for r in vis.excluded_role_ids],
                "content_sources": list(vis.content_sources), "context_only": list(vis.context_only),
                "summary_only_roles_receive": "nothing (no pre-sanitised summary exists for this entry; a "
                                              "sanitised version would have to be a separately reviewed record)",
                "rule": "Readers = roles provisioned on the project with read_full on kb.entries, narrowed to the "
                        "read_full readers of every content source (related records and records referenced in "
                        "the answer) and to roles that may see each context-only tracker record. It can only "
                        "narrow. Confirm it with confirmed_role_ids; you may narrow it further, never widen it."}

    def decide(self, identity: Identity, pid: str, request_id: str, *, approve: bool, content_hash: str = "",
               confirmed_role_ids=None, reason: str = "", confirm: bool) -> GapResult:
        """Human review. Approval publishes through the KB service; rejection records a reason."""
        if not self._access.check(identity, pid, RUNTIME_KB_RESOURCE, Action.APPROVE_KB_UPDATE).allowed:
            return GapResult(GapOutcome.NOT_PERMITTED)
        rec = self._get(pid, request_id)
        if rec is None:
            return GapResult(GapOutcome.NOT_FOUND)
        if GapState(rec["state"]) is not GapState.PENDING_REVIEW:
            return GapResult(GapOutcome.INVALID_STATE)
        if rec["requester_id"] == identity.employee_id:
            return GapResult(GapOutcome.SELF_APPROVAL)
        if not confirm:
            return GapResult(GapOutcome.CONFIRMATION_REQUIRED)
        reason = " ".join(str(reason or "").split())[:MAX_REASON_CHARS]
        now = self._now()
        if not approve:
            if not reason:
                return GapResult(GapOutcome.REASON_REQUIRED)
            return self._close(identity, pid, rec, GapState.REJECTED, now,
                               {"decision": "REJECTED", "by": identity.employee_id, "at": now, "reason": reason})

        proposal = rec["proposal"]
        if not proposal or content_hash != rec["content_hash"] or _hash(proposal) != rec["content_hash"]:
            return GapResult(GapOutcome.STALE_PROPOSAL)
        sod = self._separation(identity, pid, rec)
        if sod == "REQUIRED_OTHER_APPROVER":
            return GapResult(GapOutcome.SEPARATION_OF_DUTIES)
        review = self.visibility_review(pid, rec)
        derived = set(review["allowed_role_ids"])
        confirmed = sorted({str(r) for r in confirmed_role_ids}) if isinstance(confirmed_role_ids, (list, tuple, set)) \
            else []
        if not derived or not confirmed or not set(confirmed) <= derived \
                or set(proposal["access"]["allowed_role_ids"]) != derived:
            # Explicit validation: the reviewer must confirm a non-empty subset of the derived readers.
            return GapResult(GapOutcome.VISIBILITY_NOT_CONFIRMED, data={"visibility_review": review})
        if self._duplicate_knowledge(pid, proposal):
            return GapResult(GapOutcome.DUPLICATE_KNOWLEDGE)
        entry = dict(proposal, approved_by_id=identity.employee_id, approved_on=now[:10], updated_at=now,
                     access=dict(proposal["access"], allowed_role_ids=confirmed))
        code = self._kb.validate(entry)
        if code != "OK":
            return GapResult(GapOutcome.INVALID_ENTRY, data={"validation": code})
        decision = {"decision": "APPROVED", "by": identity.employee_id, "at": now, "reason": reason or None,
                    "content_hash": rec["content_hash"], "separation_of_duties": sod,
                    "responder_id": (rec.get("response") or {}).get("responder_id"),
                    "confirmed_role_ids": confirmed, "classification": proposal["classification"]}
        pub = self._kb.publish(entry, {"request_id": request_id, "approved_by_id": identity.employee_id,
                                       "approved_at": now, "content_hash": rec["content_hash"],
                                       "separation_of_duties": sod,
                                       "responder_id": decision["responder_id"],
                                       "confirmed_role_ids": confirmed})
        if not pub.ok:
            return GapResult(GapOutcome.INVALID_ENTRY if pub.code != "STORE_ERROR" else GapOutcome.STORE_ERROR,
                             data={"validation": pub.code})
        result = self._close(identity, pid, rec, GapState.APPROVED, now, decision)
        if result.outcome is not GapOutcome.APPROVED:
            self._kb.withdraw(entry["id"])                 # never leave an entry without its approval record
            return result
        result.data["corpus_version"] = pub.corpus_version
        result.data["published_entry_id"] = entry["id"]
        return result

    def _separation(self, identity: Identity, pid: str, rec: dict) -> str:
        """Separation of duties between the expert who answered and the approver."""
        if identity.employee_id != rec["expert_id"]:
            return "ENFORCED"
        res = self._access.resource(RUNTIME_KB_RESOURCE)
        others = [e for e, r in self._members(pid).items()
                  if e not in (rec["expert_id"], rec["requester_id"])
                  and Action.APPROVE_KB_UPDATE in res.grants.get(r, ())]
        # With another approver on the project, the expert may not approve their own answer. Without one,
        # the approved SYNTHETIC-MVP exception applies (expert == sole approver; the response and the
        # approval stay separate explicit actions and are recorded separately). Production needs
        # independent review.
        return "REQUIRED_OTHER_APPROVER" if others else "MVP_EXCEPTION_SINGLE_APPROVER"

    def _duplicate_knowledge(self, pid: str, proposal: dict) -> bool:
        for e in self._repo.collection(pid, "kb_entries"):
            if e.id == proposal["id"] or _jaccard(e.question, proposal["question"]) >= 0.8:
                return True
        return False

    def _close(self, identity: Identity, pid: str, rec: dict, state: GapState, now: str, decision: dict) -> GapResult:
        def fn(rows):
            r = next((x for x in rows if x["request_id"] == rec["request_id"] and x["project_id"] == pid), None)
            if r is None or GapState(r["state"]) is not GapState.PENDING_REVIEW or \
                    r["content_hash"] != rec["content_hash"]:
                return None, None
            r["history"] += [{"state": state.value, "at": now, "by": identity.employee_id}]
            r.update(state=state.value, updated_at=now, decision=decision)
            return rows, r

        try:
            r = self._store.transact(fn)
        except Exception:                                   # noqa: BLE001
            return GapResult(GapOutcome.STORE_ERROR)
        if r is None:
            return GapResult(GapOutcome.INVALID_STATE)
        out = GapOutcome.APPROVED if state is GapState.APPROVED else GapOutcome.REJECTED
        return GapResult(out, self.view(identity, pid, r))

    # ------------------------------------------------------------------ #
    # Views (who sees what)
    # ------------------------------------------------------------------ #

    def _is_reviewer(self, identity: Identity, pid: str) -> bool:
        return self._access.check(identity, pid, RUNTIME_KB_RESOURCE, Action.APPROVE_KB_UPDATE).allowed

    def _visible(self, identity: Identity, pid: str, rec: dict) -> bool:
        return identity.employee_id in (rec["requester_id"], rec["expert_id"]) or self._is_reviewer(identity, pid)

    def view(self, identity: Identity, pid: str, rec: dict) -> dict | None:
        """Requester: status only. Designated expert and reviewers: the proposal as well."""
        if rec["project_id"] != pid or not self._visible(identity, pid, rec):
            return None
        names = self._names()
        v = {"request_id": rec["request_id"], "project_id": pid, "question": rec["question"],
             "topic": rec["topic"], "state": rec["state"], "requester": names.get(rec["requester_id"]),
             "expert": names.get(rec["expert_id"]) if rec["expert_id"] else None,
             "routing_basis": rec["routing"]["basis"], "created_at": rec["created_at"],
             "updated_at": rec["updated_at"], "history": [{k: h[k] for k in ("state", "at")} for h in rec["history"]],
             "simulated": True, "notice": SIMULATION_NOTICE,
             # Presentation hint only (Phase 7): the UI shows the release control to the designated expert alone.
             # respond() still enforces this independently.
             "can_respond": identity.employee_id == rec["expert_id"]
             and rec["state"] == GapState.AWAITING_EXPERT.value}
        if rec["state"] == GapState.APPROVED.value:
            v["published_entry_id"] = rec["proposed_entry_id"]
        if rec["state"] == GapState.REJECTED.value and rec.get("decision"):
            v["rejection_reason"] = rec["decision"].get("reason")
        participant = identity.employee_id == rec["expert_id"] or self._is_reviewer(identity, pid)
        if participant and rec.get("proposal"):
            v["proposal"] = {"entry_id": rec["proposed_entry_id"], "question": rec["proposal"]["question"],
                             "answer": rec["proposal"]["answer"],
                             "classification": rec["proposal"]["classification"],
                             "related_ids": rec["proposal"]["related_ids"], "tags": rec["proposal"]["tags"],
                             "content_hash": rec["content_hash"],
                             "response": rec.get("response")}
            v["visibility_review"] = self.visibility_review(pid, rec)
            if self._is_reviewer(identity, pid) and rec["state"] == GapState.PENDING_REVIEW.value:
                v["separation_of_duties"] = self._separation(identity, pid, rec)
        return v

    def list_requests(self, identity: Identity, pid: str) -> GapResult:
        acts = self._access.granted_actions(identity, pid, "knowledge_gap")
        rows = [r for r in self._store.load() if r["project_id"] == pid]
        reviewer = self._is_reviewer(identity, pid)
        if reviewer or Action.SUBMIT_KNOWLEDGE_GAP in acts or Action.READ_FULL in acts:
            mine = [v for r in rows if (v := self.view(identity, pid, r)) is not None]
            data = {"level": "REVIEWER" if reviewer else "OWN", "requests": mine}
            if Action.READ_AGGREGATE in acts:
                data["aggregate"] = self._aggregate(rows)
            return GapResult(GapOutcome.SUBMITTED, data=data)
        if Action.READ_AGGREGATE in acts:
            return GapResult(GapOutcome.SUBMITTED, data={"level": "AGGREGATE", "aggregate": self._aggregate(rows)})
        if Action.READ_SUMMARY in acts:
            # People Manager: approved requests raised by direct reports, topic and entry ID only.
            emps = self._repo.employees
            out = [{"request_id": r["request_id"], "employee": self._names().get(r["requester_id"]),
                    "topic": r["topic"], "state": r["state"], "published_entry_id": r["proposed_entry_id"]}
                   for r in rows if r["state"] == GapState.APPROVED.value
                   and (e := emps.get(r["requester_id"])) is not None and e.manager_id == identity.employee_id]
            return GapResult(GapOutcome.SUBMITTED, data={"level": "DIRECT_REPORTS_APPROVED", "requests": out})
        return GapResult(GapOutcome.NOT_PERMITTED)

    @staticmethod
    def _aggregate(rows) -> dict:
        counts = {s.value: 0 for s in GapState}
        for r in rows:
            counts[r["state"]] += 1
        return {"by_state": counts, "total": len(rows)}
