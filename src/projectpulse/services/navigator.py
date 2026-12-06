"""Project Lifecycle, SOP & RACI Navigator (Phase 4).

Framework-independent. Answers lifecycle, SDLC, SOP, policy, architecture,
environment-access, release, escalation and responsibility questions for ONE
authorised project, using only the authorised retrieval corpus and records
whose view the access-control service has already resolved.

Two kinds of answer, always labelled (``basis``):

* ``STRUCTURED_DATA``: deterministic lookups over structured records: RACI
  assignments, governance approval authorities, an SOP's ordered steps,
  approver and SLA. Retrieval (lexical, or semantic when enabled) may help pick
  the RACI activity or the document, but every name, letter, step and SLA is
  copied from the record. Nothing is invented.
* ``RETRIEVED_EVIDENCE`` / ``PRE_SANITISED_SUMMARY``: extractive snippets from
  authorised chunks, or the separately authorised Summary for summary-only
  readers. Restricted raw content never enters a summary-only path.

If authorised evidence is insufficient the answer says so
(``INSUFFICIENT_EVIDENCE``); it never fills gaps.

Safety notes carried on every relevant answer:

* Reading an access procedure is not access. ProjectPulse never requests,
  grants or provisions environment access.
* ProjectPulse never executes deployments or submits deployment approvals.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field

from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.identity import Identity
from projectpulse.core.retrieval import Hit, RetrievalService
from projectpulse.core.text import STOPWORDS, identifiers, tokens
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.models import (
    SOP,
    ArchitectureDoc,
    Citation,
    DecisionRecord,
    GlossaryTerm,
    KnowledgeEntry,
    Policy,
    RaciActivity,
)

#: Collections the Navigator searches (transcripts and sprint data belong to other capabilities).
NAV_COLLECTIONS = ("manifest", "sops", "raci", "policies", "architecture_docs", "decision_records", "glossary",
                   "kb_entries", "incidents", "data_contracts", "releases")
MAX_HOPS = 1
MAX_RELATED = 6
#: Evidence is "sufficient" if it is an exact identifier match, covers enough of the
#: question's content terms, or (semantic modes only) is similar enough.
MIN_TERM_COVERAGE = 0.5
MIN_SEMANTIC_SUPPORT = 0.45
AMBIGUITY_RATIO = 0.85

LETTER_NAMES = {"R": "Responsible", "A": "Accountable", "C": "Consulted", "I": "Informed"}

ACCESS_NOTE = ("Reading this procedure does not grant access. ProjectPulse cannot request, approve or provision "
               "environment access; follow the procedure yourself.")
DEPLOY_NOTE = ("ProjectPulse does not execute deployments or submit deployment approvals. Follow the procedure and "
               "use the project's own release tooling.")
SUMMARY_NOTE = "Your role has summary access to this document only; detailed steps are not available to you."

_WHO = re.compile(r"^\s*(who|which\s+(role|roles|person|people|team))\b|\braci\b", re.I)
_LETTER_PATTERNS = (
    ("A", re.compile(r"\baccountab", re.I)),
    ("C", re.compile(r"\bconsult", re.I)),
    ("I", re.compile(r"\binform(ed)?\b|\bnotif|\bkept\s+in\s+the\s+loop", re.I)),
    ("R", re.compile(r"\bresponsible\b|\bdoes\b|\bowns?\b|\bhandles?\b", re.I)),
)
_APPROVE = re.compile(r"\bapprov|\bsigns?[\s-]?off\b|\bauthori[sz]es?\b", re.I)
_ROLE_RESP = re.compile(r"\b(my|our)\s+(responsibilit|role\b|duties)|\bresponsibilities\b|\bwhat\s+(do|does|should)\s+"
                        r"(i|a|an|the)\b.*\b(do|own|cover)\b\s*\??\s*$", re.I)
#: Question shapes -> preferred source collections. A deterministic preference among
#: SUPPORTED hits only: it re-orders authorised evidence, it never adds any.
_PROCEDURAL = re.compile(r"\bhow\s+(do|can|should)\s+(i|we)\b|\bprocess\b|\bprocedure\b|\bsteps?\b|"
                         r"\bwhat\s+happens\b|\bchecks?\b|\bstages?\b|\blifecycle\b|\bsdlc\b|\bescalat", re.I)
_ARCHITECTURE = re.compile(r"\barchitect|\bdesign\b|\bwhere\s+(does|do|is|are)\b|\bcomponents?\b|\blayers?\b|"
                           r"\bdecision\s+record|\badr\b|\bwhy\s+(did|do)\s+we\b|\btopology\b", re.I)
_OVERVIEW = re.compile(r"\bobjectives?\b|\bgoals?\s+of\b|\bpurpose\s+of\s+the\s+project\b|\bwhat\s+is\s+"
                       r"(this|the)\s+project\b|\bproject\s+(overview|about)\b", re.I)
_DOC_ID = re.compile(r"\b[A-Z]{2,5}(?:-[A-Z0-9]{1,6})+\b")
_ACCESS = re.compile(r"\baccess\b|\bpermission\b|\bbreak[\s-]?glass\b", re.I)
_DEPLOY = re.compile(r"\bdeploy|\brelease|\brollout|\bgo[\s-]live|\bprod(uction)?\b", re.I)
#: Narrower: the question is about shipping a change (not merely mentioning production).
_SHIP = re.compile(r"\bdeploy|\breleas|\brollout|\bgo[\s-]live", re.I)
#: Words that describe the question rather than its topic (ignored for matching and coverage).
_GENERIC = frozenset(tokens(
    "responsible accountable consult consulted inform informed need needs approve approves approval sign off "
    "signs who which role person people team raci process procedure procedures step steps happen happens "
    "required require requirement request what how tell show explain say document doc work works "
    "my our role responsibilities duty duties do does own owns handle handles"))
_ACTIVITY_GENERIC = _GENERIC - frozenset(tokens("approve approval"))   # activities are often "... approval"


@dataclass(frozen=True)
class NavigatorAnswer:
    answer_type: str          # RACI | ROLE_RESPONSIBILITIES | APPROVAL | PROCEDURE | DOCUMENT | SUMMARY_ONLY
    #                           | INSUFFICIENT_EVIDENCE | CLARIFICATION
    basis: str                # STRUCTURED_DATA | RETRIEVED_EVIDENCE | PRE_SANITISED_SUMMARY | NONE
    headline: str
    payload: dict = field(default_factory=dict)
    citations: tuple[Citation, ...] = ()
    evidence: tuple[Hit, ...] = ()
    notes: tuple[str, ...] = ()
    clarification_options: tuple[str, ...] = ()
    retrieval: dict = field(default_factory=dict)


def _raw_words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z][a-z0-9]+", text.lower()) if len(w) > 2 and w not in STOPWORDS}


class NavigatorService:
    def __init__(self, repo: KnowledgeRepository, access: AccessControlService, retrieval: RetrievalService):
        self._repo = repo
        self._access = access
        self._retrieval = retrieval
        self._names = {e.id: e.display_name for e in repo.employees.values()}
        self._roles = {r.id: r.name for r in repo.roles.values()}

    # ------------------------------------------------------------------ #

    def answer(self, identity: Identity, project_id: str, question: str, *, mode: str | None = None) -> NavigatorAnswer:
        """Caller has already validated identity and membership (the facade does)."""
        if _ROLE_RESP.search(question) and not _WHO.search(question):
            return self._role_responsibilities(identity, project_id, question)
        if _WHO.search(question):
            letter = next((l for l, rx in _LETTER_PATTERNS if rx.search(question)), None)
            if _APPROVE.search(question):
                ans = self._approval(identity, project_id, question)
                if ans is not None:
                    return ans
                letter = letter or "A"
            if letter or re.search(r"\braci\b", question, re.I):
                ans = self._raci(identity, project_id, question, letter)
                if ans is not None:
                    return ans
        return self._documents(identity, project_id, question, mode)

    # -- RACI ------------------------------------------------------------ #

    def _raci_records(self, identity: Identity, pid: str) -> list[RaciActivity]:
        return [r for r in self._repo.collection(pid, "raci") if isinstance(r, RaciActivity)
                and self._access.record_access(identity, pid, r).view is View.FULL]

    def _raci_view(self, rec: RaciActivity, letter: str | None = None) -> dict:
        rows = [{"letter": a.letter.value, "letter_name": LETTER_NAMES[a.letter.value],
                 "role": self._roles.get(a.role_id, a.role_id), "person": self._names.get(a.employee_id, a.employee_id)}
                for a in rec.assignments if letter is None or a.letter.value == letter]
        order = "ARCI"
        rows.sort(key=lambda x: (order.index(x["letter"]), x["role"], x["person"]))
        return {"activity_id": rec.id, "activity": rec.activity, "phase": rec.phase, "letter_filter": letter,
                "assignments": rows, "notes": rec.notes}

    def match_activities(self, identity: Identity, pid: str, question: str) -> list[tuple[RaciActivity, float]]:
        """Deterministic IDF-weighted term overlap between the question and authorised activity names."""
        recs = self._raci_records(identity, pid)
        q_terms = set(tokens(question)) - _ACTIVITY_GENERIC
        q_raw = _raw_words(question)
        if not recs or not (q_terms or q_raw):
            return []
        docs = {r.id: set(tokens(r.activity)) for r in recs}     # activity name only; the phase is a grouping
        df = Counter(t for d in docs.values() for t in d)
        n = len(recs)
        scored = []
        for r in recs:
            overlap = q_terms & docs[r.id]
            score = sum(math.log(1 + n / df[t]) for t in overlap) + 0.5 * len(q_raw & _raw_words(r.activity))
            if overlap:
                scored.append((r, round(score, 6)))
        scored.sort(key=lambda x: (-x[1], x[0].id))
        return scored

    def _raci(self, identity: Identity, pid: str, question: str, letter: str | None) -> NavigatorAnswer | None:
        matches = self.match_activities(identity, pid, question)
        if not matches:
            return None
        top = matches[0][1]
        close = [r for r, s in matches if s >= AMBIGUITY_RATIO * top]
        cites = self._citations(identity, pid, [r.id for r in close[:3]])
        if len(close) > 1:
            views = [self._raci_view(r, letter) for r in close[:3]]
            return NavigatorAnswer(
                "CLARIFICATION", "STRUCTURED_DATA",
                "Several RACI activities match your question. Which one do you mean?",
                {"raci": views, "letter": letter}, cites,
                clarification_options=tuple(r.activity for r in close[:3]))
        rec = matches[0][0]
        view = self._raci_view(rec, letter)
        if not view["assignments"]:
            label = LETTER_NAMES[letter]
            return NavigatorAnswer("RACI", "STRUCTURED_DATA",
                                   f"The RACI for '{rec.activity}' has no {label} assignment recorded.",
                                   {"raci": [self._raci_view(rec)], "letter": letter}, cites)
        who = "; ".join(f"{a['person']} ({a['role']})" for a in view["assignments"])
        label = LETTER_NAMES[letter] if letter else "RACI"
        headline = (f"{label} for '{rec.activity}': {who}." if letter
                    else f"RACI for '{rec.activity}' ({rec.phase}).")
        return NavigatorAnswer("RACI", "STRUCTURED_DATA", headline,
                               {"raci": [view if letter else self._raci_view(rec)], "letter": letter}, cites)

    def _role_responsibilities(self, identity: Identity, pid: str, question: str) -> NavigatorAnswer:
        # A role NAMED in the question is only a filter over RACI rows every member can read;
        # it never changes the caller's identity or permissions.
        low = question.lower()
        named = next((rid for rid, name in self._roles.items() if name.lower() in low), None)
        role_id = named or identity.role_id
        grouped: dict[str, list[dict]] = {k: [] for k in "RACI"}
        used = []
        for rec in self._raci_records(identity, pid):
            letters = sorted({a.letter.value for a in rec.assignments if a.role_id == role_id}, key="ARCI".index)
            for l in letters:
                grouped[l].append({"activity_id": rec.id, "activity": rec.activity, "phase": rec.phase})
            if letters:
                used.append(rec.id)
        role = self._roles.get(role_id, role_id)
        if not used:
            return NavigatorAnswer("INSUFFICIENT_EVIDENCE", "NONE",
                                   f"The {self._repo.manifest(pid).name} RACI has no assignments for the {role} role.",
                                   {"role": role})
        counts = ", ".join(f"{LETTER_NAMES[l]} for {len(v)}" for l, v in grouped.items() if v)
        return NavigatorAnswer("ROLE_RESPONSIBILITIES", "STRUCTURED_DATA",
                               f"On {self._repo.manifest(pid).name} the RACI lists the {role} role as {counts} "
                               f"activit{'y' if len(used) == 1 else 'ies'}.",
                               {"role": role, "role_source": "question" if named else "your persona",
                                "responsibilities": {l: v for l, v in grouped.items() if v}},
                               self._citations(identity, pid, used[:8]))

    # -- governance approvals ------------------------------------------- #

    def _approval(self, identity: Identity, pid: str, question: str) -> NavigatorAnswer | None:
        manifest = self._repo.manifest(pid)
        q = set(tokens(question)) - _GENERIC
        best, best_score = None, 0
        for a in manifest.governance:
            score = len(q & set(tokens(f"{a.approval_type.replace('_', ' ')} {a.scope}")))
            if score > best_score:
                best, best_score = a, score
        if best is None:
            return None
        approver = self._names.get(best.approver_id, best.approver_id)
        role = self._roles.get(best.approver_role_id, best.approver_role_id)
        ref_cite = self._citations(identity, pid, [best.reference_id])
        auth = {"approval_type": best.approval_type, "approver": approver, "approver_role": role,
                "sla_hours": best.sla_hours, "scope": best.scope,
                # Reference ID only if the caller may see that document (full, or a non-restricted summary).
                "reference_id": best.reference_id if ref_cite else None}
        matches = self.match_activities(identity, pid, question)
        raci = [self._raci_view(matches[0][0])] if matches else []
        cites = self._citations(identity, pid, [manifest.id] + ([matches[0][0].id] if matches else [])) + ref_cite
        notes = (DEPLOY_NOTE,) if best.approval_type == "PRODUCTION_DEPLOYMENT" else ()
        return NavigatorAnswer(
            "APPROVAL", "STRUCTURED_DATA",
            f"{best.approval_type.replace('_', ' ').capitalize()} approvals: {approver} ({role}), "
            f"{best.sla_hours}-hour SLA" + (f", under {best.reference_id}." if auth["reference_id"] else "."),
            {"approvals": [auth], "raci": raci}, _dedupe(cites), notes=notes)

    # -- documents and procedures ---------------------------------------- #

    def _documents(self, identity: Identity, pid: str, question: str, mode: str | None) -> NavigatorAnswer:
        result = self._retrieval.search(identity, pid, question, collections=NAV_COLLECTIONS, top_k=5, mode=mode)
        info = {"mode_requested": result.mode_requested, "mode_used": result.mode_used,
                "fallback_reason": result.fallback_reason}
        asked_ids = identifiers(question)
        hits = list(result.hits)
        if asked_ids:
            # A named document must be matched exactly; otherwise say nothing about it (no existence leak).
            exact = [h for h in hits if h.exact_match]
            if not exact:
                return NavigatorAnswer("INSUFFICIENT_EVIDENCE", "NONE",
                                       "I can't find an authorised document matching that reference in this project.",
                                       retrieval=info)
            hits = exact + [h for h in hits if not h.exact_match]
        supported = [h for h in hits if self._supported(h, question)]
        if not asked_ids:
            anchor = self._deployment_anchor(identity, pid, question)
            if anchor is not None:
                supported = [anchor] + [h for h in supported if h.citation.record_id != anchor.citation.record_id]
        if not supported:
            return NavigatorAnswer("INSUFFICIENT_EVIDENCE", "NONE",
                                   "I could not find authorised project evidence that answers this. I won't guess; "
                                   "try naming the process or a document ID.", retrieval=info)
        if not asked_ids:
            supported = _prefer(supported, question)
        top = supported[0]
        rec = self._repo.get(top.citation.record_id)
        notes = []
        if _ACCESS.search(question) or (rec is not None and rec.access.resource.startswith("env.")):
            notes.append(ACCESS_NOTE)
        if _DEPLOY.search(question) or (rec is not None and rec.access.resource == "sop.release"):
            notes.append(DEPLOY_NOTE)
        evidence = tuple(supported[:4])
        cites = tuple(h.citation for h in evidence)

        if top.view is View.SUMMARY:
            return NavigatorAnswer("SUMMARY_ONLY", "PRE_SANITISED_SUMMARY", top.snippet,
                                   {"summary": {"title": top.citation.title, "record_id": top.citation.record_id,
                                                "text": top.snippet}},
                                   cites, evidence, tuple(notes) + (SUMMARY_NOTE,), retrieval=info)
        if isinstance(rec, SOP) and top.view is View.FULL:
            return self._procedure(identity, pid, question, rec, top, evidence, notes, info)
        if isinstance(rec, RaciActivity) and top.view is View.FULL:
            return NavigatorAnswer("RACI", "STRUCTURED_DATA", f"RACI for '{rec.activity}' ({rec.phase}).",
                                   {"raci": [self._raci_view(rec)]}, cites, evidence, tuple(notes), retrieval=info)
        return NavigatorAnswer("DOCUMENT", "RETRIEVED_EVIDENCE", self._document_headline(rec, top),
                               {"document": self._document_payload(rec, top)}, cites, evidence, tuple(notes),
                               retrieval=info)

    def _deployment_anchor(self, identity: Identity, pid: str, question: str) -> Hit | None:
        """For "how do we deploy/release" questions, the project's own deployment SOP.

        The SOP is identified from structured data (the manifest's PRODUCTION_DEPLOYMENT
        governance reference), not from similarity, and fetched through the normal
        authorised search by exact ID. Only a FULL view anchors; summary-only roles
        fall through to the ordinary path and receive their pre-sanitised summary.
        """
        if not (_PROCEDURAL.search(question) and _SHIP.search(question)) or _ACCESS.search(question):
            return None
        ref = next((a.reference_id for a in self._repo.manifest(pid).governance
                    if a.approval_type == "PRODUCTION_DEPLOYMENT"), None)
        if not ref:
            return None
        found = self._retrieval.search(identity, pid, ref, collections=("sops",), top_k=3, mode="bm25")
        return next((h for h in found.hits if h.exact_match and h.view is View.FULL
                     and h.citation.record_id == ref), None)

    def _supported(self, hit: Hit, question: str) -> bool:
        if hit.exact_match:
            return True
        q = set(tokens(question)) - _GENERIC
        if not q:
            return False
        coverage = len(q & set(tokens(f"{hit.citation.title} {hit.snippet}"))) / len(q)
        if coverage >= MIN_TERM_COVERAGE:
            return True
        return hit.semantic_similarity is not None and hit.semantic_similarity >= MIN_SEMANTIC_SUPPORT

    def _procedure(self, identity, pid, question, sop: SOP, top: Hit, evidence, notes, info) -> NavigatorAnswer:
        steps = [{"n": i, "text": s, "relevant": i in _relevant_steps(question, sop.steps)}
                 for i, s in enumerate(sop.steps, 1)]
        approver = self._names.get(sop.approver_id) if sop.approver_id else None
        # Responsible roles: RACI activities linked to this SOP (reverse links), each re-authorised.
        raci_hits = self._retrieval.related(identity, pid, sop.id, max_hops=1, limit=3, reverse=True,
                                            collections=("raci",))
        raci = [self._raci_view(r) for h in raci_hits if h.view is View.FULL
                and isinstance(r := self._repo.get(h.citation.record_id), RaciActivity)]
        related = [h for h in self._retrieval.related(identity, pid, sop.id, max_hops=MAX_HOPS, limit=MAX_RELATED,
                                                      reverse=True)
                   if h.collection != "raci"]
        escalation = self._escalation(identity, pid, sop)
        payload = {
            "procedure": {"record_id": sop.id, "title": sop.title, "purpose": sop.purpose, "scope": sop.scope,
                          "version": sop.version, "steps": steps,
                          "approval": ({"approver": approver, "sla_hours": sop.sla_hours} if approver else None)},
            "raci": raci,
            "escalation": escalation,
            "related": [{"record_id": h.citation.record_id, "title": h.citation.title, "collection": h.collection,
                         "view": h.view.value} for h in related],
        }
        cites = [top.citation] + [h.citation for h in raci_hits] + [h.citation for h in evidence[1:]]
        evidence = tuple(h for h in evidence if h.citation.record_id != sop.id)   # the SOP itself is shown above
        appr = f" Approval: {approver}, {sop.sla_hours}-hour SLA." if approver else ""
        return NavigatorAnswer("PROCEDURE", "STRUCTURED_DATA",
                               f"{sop.title} ({sop.id}): {sop.purpose}{appr}", payload, _dedupe(cites),
                               evidence, tuple(notes), retrieval=info)

    def _escalation(self, identity, pid, sop: SOP) -> list[dict]:
        """Lines of the project's escalation procedure that concern this SOP (exact ID or shared topic terms)."""
        if sop.access.resource == "escalation":
            return []
        topic = set(tokens(sop.title)) - _GENERIC - {"phoenix", "atlas", "orion"}
        out = []
        for rec in self._repo.collection(pid, "sops"):
            if not isinstance(rec, SOP) or rec.access.resource != "escalation":
                continue
            if self._access.record_access(identity, pid, rec).view is not View.FULL:
                continue
            for step in rec.steps:
                if sop.id in step or len(topic & set(tokens(step))) >= 2:
                    out.append({"text": step, "source_id": rec.id})
        return out

    def _document_headline(self, rec, top: Hit) -> str:
        if isinstance(rec, Policy):
            return f"{rec.title} ({rec.id}): {rec.statement}"
        if isinstance(rec, DecisionRecord):
            return f"{rec.title} ({rec.id}, {rec.status}): {rec.decision}"
        if isinstance(rec, KnowledgeEntry):
            return f"{rec.answer}"
        if isinstance(rec, GlossaryTerm):
            return f"{rec.term}: {rec.definition}"
        if isinstance(rec, ArchitectureDoc):
            return f"{rec.title}, section '{top.citation.section}': {top.snippet}"
        return top.snippet

    def _document_payload(self, rec, top: Hit) -> dict:
        base = {"record_id": top.citation.record_id, "title": top.citation.title, "section": top.citation.section,
                "extract": top.snippet, "view": top.view.value}
        if top.view is View.FULL and isinstance(rec, Policy):
            base["requirements"] = list(rec.requirements)
        if top.view is View.FULL and isinstance(rec, DecisionRecord):
            base["decision"] = rec.decision
            base["consequences"] = list(rec.consequences)
        return base

    # -- helpers ---------------------------------------------------------- #

    def _citations(self, identity: Identity, pid: str, record_ids) -> tuple[Citation, ...]:
        """Citations re-authorised through the retrieval service (no view -> no citation)."""
        out = []
        for rid in record_ids:
            unit = self._retrieval.open(identity, pid, rid)
            if unit is None:
                summary = self._summary_citation(identity, pid, rid)
                if summary:
                    out.append(summary)
                continue
            out.append(unit.citation)
        return tuple(out)

    def _summary_citation(self, identity: Identity, pid: str, rid: str) -> Citation | None:
        rec = self._repo.get(rid)
        if rec is None or rec.project_id != pid:
            return None
        access = self._access.record_access(identity, pid, rec)
        if access.view is View.SUMMARY and access.summary is not None and \
                rec.classification.value != "RESTRICTED":
            unit = self._retrieval.open(identity, pid, access.summary.id)
            return unit.citation if unit else None
        return None


def _relevant_steps(question: str, steps) -> set[int]:
    """Steps to highlight: those sharing a DISTINCTIVE question term (one found in few of
    the steps, at most a third); if no distinctive term matches, any shared term. Highlighting never hides steps."""
    q = set(tokens(_DOC_ID.sub(" ", question))) - _GENERIC      # a document ID is not a topic
    step_terms = [set(tokens(s)) for s in steps]
    df = Counter(t for st in step_terms for t in st & q)
    distinctive = {t for t in q if 0 < df[t] <= max(1, len(steps) // 3)}
    use = distinctive or q
    return {i for i, st in enumerate(step_terms, 1) if st & use}


def _prefer(hits: list[Hit], question: str) -> list[Hit]:
    """Stable re-order: hits from the collections the question shape asks for come first."""
    preferred: tuple[str, ...] = ()
    if _OVERVIEW.search(question):
        preferred = ("manifest",)
    elif _PROCEDURAL.search(question):
        preferred = ("sops",)
    elif _ARCHITECTURE.search(question):
        preferred = ("architecture_docs", "decision_records")
    if not preferred:
        return hits
    return [h for h in hits if h.collection in preferred] + [h for h in hits if h.collection not in preferred]


def _dedupe(cites) -> tuple[Citation, ...]:
    seen, out = set(), []
    for c in cites:
        key = (c.record_id, c.section)
        if key not in seen:
            seen.add(key)
            out.append(c)
    return tuple(out)
