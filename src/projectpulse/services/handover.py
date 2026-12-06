"""Pre-KT & Handover Accelerator: personalised onboarding package (Phase 6).

Builds a role-aware handover package in 14 sections from AUTHORISED content
only. Every section is assembled per request, for the caller:

* FACTS (assignments, responsibilities, approvers, SLAs, checklist items,
  sprint state) come from structured records: manifest governance, RACI,
  checklists, the deterministic Sprint Pulse service;
* SUPPORTING KNOWLEDGE (architecture, procedures, learning material) comes
  from authorised retrieval (the configured mode, hybrid by default, with the
  honest BM25 fallback) and the shared evidence gate;
* each record is shown at the caller's own view: FULL, or the separately
  authorised pre-sanitised Summary record for summary-only roles. Restricted
  raw content is never summarised for anyone. Records the caller cannot see are
  skipped silently (not even counted);
* onboarding does not grant anything: a role that cannot read transcripts gets
  no KT content, however it is phrased;
* missing information is reported as missing (``status`` NOT_AVAILABLE), never
  filled in.

KT material is SYNTHETIC: pre-written transcripts in the synthetic knowledge
base. There is no speech-to-text and no Microsoft Teams integration.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.evidence import assess
from projectpulse.core.identity import Identity
from projectpulse.models import (
    ArchitectureDoc,
    DecisionRecord,
    Incident,
    KnowledgeEntry,
    KnowledgeOrigin,
    RaciActivity,
    SOP,
    Transcript,
)
from projectpulse.services.kt_analysis import extract

SECTIONS = (
    ("objectives", "Objectives"),
    ("architecture", "Architecture walkthrough"),
    ("systems", "Systems and data flows"),
    ("responsibilities", "Your role's responsibilities"),
    ("workflows", "Development and testing workflows"),
    ("environment", "Environment access"),
    ("governance", "Governance and export"),
    ("kt_sessions", "KT sessions"),
    ("gotchas", "Incidents and gotchas"),
    ("sprint", "Sprint context and dependencies"),
    ("checklist", "Day-1 checklist"),
    ("learning", "Learning sequence"),
    ("experts", "Experts and escalation"),
    ("citations", "Citations"),
)

#: Role learning paths: ordered (step, retrieval query). The query only RANKS authorised
#: material; nothing is granted by being on a path.
ROLE_PATHS: dict[str, tuple[tuple[str, str], ...]] = {
    "ROLE-DE": (("Ingestion", "ingestion pipeline feeds"), ("Data contracts", "data contract fields"),
                ("Data quality", "data quality rules"), ("Environment access", "environment access request"),
                ("Operations", "incident management operations"), ("Governance", "PII tokenisation governance")),
    "ROLE-DS": (("Feature store", "feature store features"), ("Model development", "model training registry"),
                ("Training and evaluation", "model evaluation metrics"),
                ("Data dependencies", "feature data contract"), ("Release", "model promotion release")),
    "ROLE-FSD": (("Frontend and backend architecture", "serving API architecture"),
                 ("API contracts", "API contract endpoints"), ("Authentication", "authentication access tokens"),
                 ("Testing", "testing code review"), ("Release", "production deployment release")),
    "ROLE-UX": (("Design workflow", "dashboard design workflow"), ("Interface architecture", "dashboard interface"),
                ("Responsibilities", "dashboard UX design"), ("Handover and collaboration", "review handover")),
}
GENERIC_PATH = (("Project overview", "solution architecture overview"), ("Delivery lifecycle", "delivery lifecycle"),
                ("Governance", "approval governance policy"), ("Escalation", "escalation procedure"))

DOC_COLLECTIONS = ("sops", "architecture_docs", "decision_records", "policies", "data_contracts", "kb_entries",
                   "glossary", "incidents")
_FLOW_WORDS = ("flow", "feeds", "ingestion", "regions", "silver", "gold", "serving", "pipeline", "mechanics",
               "location", "environments")


@dataclass
class HandoverAnswer:
    kind: str                      # PACKAGE | WALKTHROUGH | GOTCHAS | KT_SUMMARY | KT_PREP | LEARNING_PATH
    headline: str
    payload: dict = field(default_factory=dict)
    citations: tuple = ()
    retrieval: dict | None = None


class HandoverService:
    def __init__(self, repo, access: AccessControlService, retrieval, onboarding, sprints, gaps=None):
        self._repo = repo
        self._access = access
        self._retrieval = retrieval
        self._onboarding = onboarding
        self._sprints = sprints
        self._gaps = gaps

    # -- authorised record views --------------------------------------- #

    def _doc(self, identity: Identity, pid: str, rec, cites: dict) -> dict | None:
        """The caller's own view of ``rec`` (FULL or its pre-sanitised summary), or None."""
        acc = self._access.record_access(identity, pid, rec)
        if acc.view is View.FULL:
            unit = self._retrieval.open(identity, pid, rec.id)
        elif acc.view is View.SUMMARY and acc.summary is not None:
            unit = self._retrieval.open(identity, pid, acc.summary.id)
        else:
            return None
        if unit is None:
            return None
        cites.setdefault(unit.citation.record_id, unit.citation)
        return {"record_id": unit.citation.record_id, "title": unit.citation.title, "view": acc.view.value,
                "rec": rec if acc.view is View.FULL else None, "text": unit.text}

    @staticmethod
    def _public(d: dict) -> dict:
        return {k: v for k, v in d.items() if k != "rec"}

    def _names(self) -> dict[str, str]:
        return {e.id: e.display_name for e in self._repo.employees.values()}

    def _roles(self) -> dict[str, str]:
        return {r.id: r.name for r in self._repo.roles.values()}

    # -- sections ------------------------------------------------------- #

    def walkthrough(self, identity: Identity, pid: str, cites: dict) -> list[dict]:
        out = []
        for rec in self._repo.collection(pid, "architecture_docs"):
            d = self._doc(identity, pid, rec, cites)
            if d is None:
                continue
            if d["rec"] is not None and isinstance(rec, ArchitectureDoc):
                d["sections"] = [{"heading": s.heading, "body": s.body} for s in rec.sections]
            out.append(self._public(d))
        for rec in self._repo.collection(pid, "decision_records"):
            d = self._doc(identity, pid, rec, cites)
            if d is not None and isinstance(rec, DecisionRecord) and d["rec"] is not None:
                d["decision"] = rec.decision
                d["status"] = rec.status
            if d is not None:
                out.append(self._public(d))
        return out

    def _systems(self, walkthrough: list[dict]) -> list[dict]:
        out = []
        for d in walkthrough:
            for s in d.get("sections", ()):
                if any(w in s["heading"].lower() for w in _FLOW_WORDS):
                    out.append({"record_id": d["record_id"], "title": d["title"], "heading": s["heading"],
                                "body": s["body"]})
        return out

    def kt_sessions(self, identity: Identity, pid: str, cites: dict) -> list[dict]:
        out = []
        for rec in self._repo.collection(pid, "transcripts"):
            if not isinstance(rec, Transcript):
                continue
            d = self._doc(identity, pid, rec, cites)
            if d is None:
                continue            # no transcript access: nothing, not even a count
            if d["rec"] is not None:
                out.append({"view": "FULL", "synthetic_transcript": True, **extract(rec)})
            else:
                out.append({"view": "SUMMARY", "record_id": d["record_id"], "title": d["title"],
                            "summary": d["text"], "note": "Pre-sanitised summary (your role has summary access only)."})
        return out

    def gotchas(self, identity: Identity, pid: str, cites: dict, kt: list[dict] | None = None) -> list[dict]:
        kt = kt if kt is not None else self.kt_sessions(identity, pid, cites)
        out = []
        for t in kt:
            for g in t.get("gotchas", ()):
                out.append({"source": "KT", "record_id": t["transcript_id"], "segment": g["segment"],
                            "text": g["text"]})
        for rec in self._repo.collection(pid, "incidents"):
            d = self._doc(identity, pid, rec, cites)
            if d is None:
                continue
            if d["rec"] is not None and isinstance(rec, Incident):
                out.append({"source": "INCIDENT", "record_id": rec.id, "title": rec.title,
                            "text": rec.root_cause, "lessons": list(rec.lessons)})
            else:
                out.append({"source": "INCIDENT_SUMMARY", "record_id": d["record_id"], "title": d["title"],
                            "text": d["text"]})
        for rec in self._repo.collection(pid, "kb_entries"):
            if isinstance(rec, KnowledgeEntry) and rec.origin is KnowledgeOrigin.INCIDENT_REVIEW:
                d = self._doc(identity, pid, rec, cites)
                if d is not None and d["rec"] is not None:
                    out.append({"source": "KB", "record_id": rec.id, "title": rec.question, "text": rec.answer})
        return out

    def _responsibilities(self, identity: Identity, pid: str, cites: dict) -> dict:
        names, roles = self._names(), self._roles()
        by_letter: dict[str, list] = {}
        for rec in self._repo.collection(pid, "raci"):
            if not isinstance(rec, RaciActivity):
                continue
            if self._access.record_access(identity, pid, rec).view is not View.FULL:
                continue
            for a in rec.assignments:
                if a.role_id == identity.role_id:
                    acc = next((x for x in rec.assignments if x.letter.value == "A"), None)
                    by_letter.setdefault(a.letter.value, []).append(
                        {"activity_id": rec.id, "activity": rec.activity, "phase": rec.phase,
                         "accountable": f"{names.get(acc.employee_id)} ({roles.get(acc.role_id)})" if acc else None})
                    u = self._retrieval.open(identity, pid, rec.id)
                    if u is not None:
                        cites.setdefault(rec.id, u.citation)
                    break
        return {"role": roles.get(identity.role_id), "by_letter": by_letter}

    def _sops(self, identity: Identity, pid: str, cites: dict, *, environment: bool) -> list[dict]:
        out = []
        for rec in self._repo.collection(pid, "sops"):
            if not isinstance(rec, SOP):
                continue
            is_env = rec.category == "environment_access"
            if is_env != environment or rec.category in ("export", "escalation"):
                continue
            d = self._doc(identity, pid, rec, cites)
            if d is None:
                continue
            if d["rec"] is not None:
                d["purpose"] = rec.purpose
                d["steps"] = list(rec.steps)
            out.append(self._public(d))
        return out

    def _governance(self, identity: Identity, pid: str, cites: dict) -> list[dict]:
        m = self._repo.manifest(pid)
        u = self._retrieval.open(identity, pid, m.id)
        if u is None:
            return []
        cites.setdefault(m.id, u.citation)
        names, roles = self._names(), self._roles()
        return [{"approval_type": g.approval_type, "approver": names.get(g.approver_id),
                 "approver_role": roles.get(g.approver_role_id), "sla_hours": g.sla_hours,
                 "reference_id": g.reference_id, "scope": g.scope,
                 "note": "The SLA is a target for the decision, not a guarantee."} for g in m.governance]

    def _experts(self, identity: Identity, pid: str, resp: dict, gov: list[dict], cites: dict) -> dict:
        accountable = sorted({a["accountable"] for acts in resp["by_letter"].values() for a in acts
                              if a.get("accountable")})
        escalation = []
        for rec in self._repo.collection(pid, "sops"):
            if isinstance(rec, SOP) and rec.category == "escalation":
                d = self._doc(identity, pid, rec, cites)
                if d is not None:
                    escalation.append({"record_id": d["record_id"], "title": d["title"],
                                       "steps": list(rec.steps) if d["rec"] is not None else [d["text"]]})
        return {"accountable_for_your_activities": accountable,
                "approvers": [{"for": g["approval_type"], "who": g["approver"], "sla_hours": g["sla_hours"],
                               "reference_id": g["reference_id"]} for g in gov],
                "escalation": escalation}

    def learning_path(self, identity: Identity, pid: str, cites: dict, mode: str | None = None) -> tuple[list, dict]:
        path = ROLE_PATHS.get(identity.role_id, GENERIC_PATH)
        steps, retrieval = [], None
        for i, (step, query) in enumerate(path, 1):
            res = self._retrieval.search(identity, pid, query, collections=DOC_COLLECTIONS, mode=mode, top_k=5)
            retrieval = retrieval or {"mode_requested": res.mode_requested, "mode_used": res.mode_used,
                                      "fallback": res.mode_used != res.mode_requested,
                                      "fallback_reason": res.fallback_reason}
            kept = assess(res.hits, query).supported[:3]
            for h in kept:
                cites.setdefault(h.citation.record_id, h.citation)
            steps.append({"order": i, "step": step,
                          "status": "AVAILABLE" if kept else "NOT_AVAILABLE",
                          "material": [{"record_id": h.citation.record_id, "title": h.citation.title,
                                        "view": h.view.value} for h in kept],
                          "note": None if kept else "No authorised material was found for this step on this project."})
        return steps, retrieval or {}

    def _sprint(self, identity: Identity, pid: str, cites: dict) -> dict | None:
        try:
            ans = self._sprints.answer(identity, pid, "What is blocked in the current sprint?")
        except Exception:                                   # noqa: BLE001
            return None
        if ans.answer_type not in ("BLOCKERS", "OVERVIEW"):
            return None
        for c in ans.citations:
            cites.setdefault(c.record_id, c)
        sprint = ans.payload.get("sprint") or {}
        return {"headline": ans.headline, "sprint": sprint.get("name"), "goal": sprint.get("goal"),
                "data_source": (ans.payload.get("data_source") or {}).get("label")}

    # -- package ---------------------------------------------------------- #

    def package(self, identity: Identity, pid: str, mode: str | None = None) -> HandoverAnswer:
        cites: dict = {}
        m = self._repo.manifest(pid)
        roles = self._roles()
        wt = self.walkthrough(identity, pid, cites)
        kt = self.kt_sessions(identity, pid, cites)
        resp = self._responsibilities(identity, pid, cites)
        gov = self._governance(identity, pid, cites)
        checklist = self._onboarding.my_progress(identity, pid)
        steps, retrieval = self.learning_path(identity, pid, cites, mode)
        sprint = self._sprint(identity, pid, cites)
        content = {
            "objectives": {"project": m.name, "description": m.description, "role": roles.get(identity.role_id),
                           "sprint_goal": (sprint or {}).get("goal"),
                           "onboarding_objective": f"Become productive as {roles.get(identity.role_id)} on "
                                                   f"{m.name} using authorised project knowledge."},
            "architecture": wt,
            "systems": self._systems(wt),
            "responsibilities": resp if resp["by_letter"] else None,
            "workflows": self._sops(identity, pid, cites, environment=False),
            "environment": {"procedures": self._sops(identity, pid, cites, environment=True),
                            "note": "Reading a procedure does not grant access. ProjectPulse never requests or "
                                    "provisions access."},
            "governance": gov,
            "kt_sessions": kt,
            "gotchas": self.gotchas(identity, pid, cites, kt),
            "sprint": sprint,
            "checklist": checklist.data.get("progress", [None])[0] if checklist.outcome.value == "OK" else None,
            "learning": steps,
            "experts": self._experts(identity, pid, resp, gov, cites),
        }
        sections = []
        for key, title in SECTIONS:
            if key == "citations":
                sections.append({"key": key, "title": title, "status": "AVAILABLE" if cites else "NOT_AVAILABLE",
                                 "content": sorted(cites)})
                continue
            val = content[key]
            empty = (not val or (key == "environment" and not val["procedures"])
                     or (key == "learning" and all(s["status"] != "AVAILABLE" for s in val)))
            sections.append({"key": key, "title": title, "status": "NOT_AVAILABLE" if empty else "AVAILABLE",
                             "content": val,
                             "note": "Not available for your role on this project, or not documented." if empty
                             else None})
        n = sum(1 for s in sections if s["status"] == "AVAILABLE")
        return HandoverAnswer("PACKAGE", f"Onboarding package for {identity.display_name} "
                              f"({roles.get(identity.role_id)}) on {m.name}: {n} of {len(sections)} sections "
                              "available from authorised records.",
                              {"sections": sections, "synthetic_notice": m.disclaimer}, tuple(cites.values()),
                              retrieval)

    def answer(self, identity: Identity, pid: str, kind: str, mode: str | None = None) -> HandoverAnswer:
        """Narrower handover views used by intent routing."""
        cites: dict = {}
        if kind == "WALKTHROUGH":
            wt = self.walkthrough(identity, pid, cites)
            return HandoverAnswer(kind, f"Architecture walkthrough: {len(wt)} authorised document(s)."
                                  if wt else "No architecture documentation is available to your role.",
                                  {"walkthrough": wt, "systems": self._systems(wt)}, tuple(cites.values()))
        if kind == "GOTCHAS":
            g = self.gotchas(identity, pid, cites)
            return HandoverAnswer(kind, f"{len(g)} gotcha(s) and lessons from authorised KT sessions and incidents."
                                  if g else "No gotchas are available to your role.", {"gotchas": g},
                                  tuple(cites.values()))
        if kind in ("KT_SUMMARY", "KT_PREP"):
            kt = self.kt_sessions(identity, pid, cites)
            if not kt:
                return HandoverAnswer(kind, "KT session material is not available to your role on this project.",
                                      {"kt_sessions": []})
            head = (f"{len(kt)} synthetic KT session(s) available to you." if kind == "KT_SUMMARY" else
                    f"KT preparation: review {len(kt)} synthetic session(s), their recommended reading and the "
                    "open questions below.")
            payload = {"kt_sessions": kt}
            if kind == "KT_PREP":
                reading = []
                for t in kt:
                    for rid in t.get("recommended_reading", ()):
                        u = self._retrieval.open(identity, pid, rid)
                        if u is not None and rid not in [r["record_id"] for r in reading]:
                            cites.setdefault(rid, u.citation)
                            reading.append({"record_id": rid, "title": u.citation.title})
                payload["recommended_reading"] = reading
                payload["unresolved_questions"] = [q for t in kt for q in t.get("unresolved_questions", ())]
            return HandoverAnswer(kind, head, payload, tuple(cites.values()))
        if kind == "LEARNING_PATH":
            steps, retrieval = self.learning_path(identity, pid, cites, mode)
            return HandoverAnswer(kind, f"Learning sequence for {self._roles().get(identity.role_id)}: "
                                  f"{sum(s['status'] == 'AVAILABLE' for s in steps)} of {len(steps)} steps have "
                                  "authorised material.", {"learning": steps}, tuple(cites.values()), retrieval)
        if kind == "UNRESOLVED":
            kt = self.kt_sessions(identity, pid, cites)
            open_kt = [q | {"transcript_id": t["transcript_id"]} for t in kt for q in t.get("unresolved_questions", ())]
            return HandoverAnswer(kind, f"{len(open_kt)} unresolved KT question(s) visible to you.",
                                  {"unresolved_kt_questions": open_kt}, tuple(cites.values()))
        return self.package(identity, pid, mode)
