"""Azure DevOps Sprint Pulse (Phase 5): role-aware, deterministic sprint intelligence.

    SprintPulseService.answer(identity, project_id, question, portfolio=False) -> SprintAnswer

Order for every request (fail closed):

1. Membership is checked BEFORE sprint discovery (the facade also re-checks it).
2. Access levels are derived from the approved matrix (permission matrix v1.0):
   ``sprint.items``, ``sprint.points``, ``sprint.blockers``, ``sprint.workload``,
   ``sprint.calendar``. Nothing is widened for the demo.
3. The sprint is resolved through the ADO adapter: current, explicit, previous
   or next. A missing sprint is reported (with the sprints that do exist); an
   ambiguous reference asks for clarification. The highest number is never
   assumed to be current.
4. Metrics are computed deterministically (``sprint_analytics``). Aggregate-only
   roles get numbers only.
5. Every work item that leaves the backend is re-authorised individually
   (``AccessControlService.resource_view``) and projected to that view:
   FULL, allow-listed FIELDS or hidden. Hidden dependencies are counted, never
   identified.
6. Supporting context (policies, escalation SOP, linked records) comes only
   from authorised retrieval: ``RetrievalService.open`` and ``related``.
   Dependencies come only from structured links, never from similarity.

The service is read-only: there is no code path that changes a work item or
an approval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Callable

from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.identity import Identity
from projectpulse.core.retrieval import RetrievalService
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.integrations.ado.client import ADOClient, ADOSprint, ADOWorkItem
from projectpulse.integrations.ado.live import ADOUnavailable
from projectpulse.models import SOP, Action, Citation, Summary
from projectpulse.services.sprint_analytics import (
    NEAR_END_WORKING_DAYS,
    RISK_RULES,
    DependencyGraph,
    compute_metrics,
    working_days_left,
)
from projectpulse.services.sprint_params import SprintQuery, parse_sprint_question

MOCK_LABEL = "Mock Azure DevOps data (synthetic). This is not live Azure DevOps data."
LIVE_LABEL = "Live Azure DevOps data (read-only)."
UNAVAILABLE_REASON = {
    "NOT_CONFIGURED": "live mode is not configured",
    "SANDBOX_NOT_CONFIRMED": "live mode is restricted to a confirmed synthetic or non-sensitive sandbox", "INVALID_CONFIGURATION": "the live configuration is invalid",
    "PROJECT_NOT_MAPPED": "this project has no Azure DevOps mapping", "AUTH_FAILED": "authentication failed",
    "NOT_FOUND": "the mapped project or team was not found", "RATE_LIMITED": "Azure DevOps rate limit",
    "TIMEOUT": "the request timed out", "NETWORK": "network unavailable",
    "SERVICE_UNAVAILABLE": "Azure DevOps is unavailable", "BAD_REQUEST": "the request was rejected",
    "MALFORMED_RESPONSE": "unexpected response",
}
WORKLOAD_NOTE = ("Workload shows assigned work only. It is not a measure of individual performance or "
                 "productivity and must not be used as one.")
OWNER_NOTE = ("An item's assignee is its owner in Azure DevOps. Ownership does not mean that person is "
              "responsible for a delay.")
SLA_NOTE = ("The documented approval SLA is a target for the approval decision, not a guaranteed time for the "
            "work to be unblocked.")
SEPARATE_NOTE = ("Export approvals and Azure DevOps work-item states are separate systems: recording a "
                 "simulated approval in ProjectPulse does not unblock or change any work item.")
READ_ONLY_NOTE = ("Sprint Pulse is read-only. ProjectPulse cannot create, update, re-assign or close Azure "
                  "DevOps work items, and nothing in a message changes recorded states or metrics.")
MIN_AGG_GROUP = 2            # aggregate role groups smaller than this are merged (no individual figures)

TEAM_LABEL = {"ROLE-DE": "Data Engineering", "ROLE-DS": "Data Science", "ROLE-FSD": "Full Stack",
              "ROLE-UX": "UI/UX", "ROLE-PA": "Architecture", "ROLE-DL": "Delivery", "ROLE-PO": "Product",
              "ROLE-PM": "People Management", "ROLE-FL": "Factory", "ROLE-TL": "Tech Lead", "ROLE-CO": "Compliance"}
_STATE_LABEL = {"TO_DO": "To Do", "IN_PROGRESS": "In Progress", "BLOCKED": "Blocked", "DONE": "Done",
                "UNKNOWN": "Unknown"}


@dataclass(frozen=True)
class SprintAnswer:
    answer_type: str            # OVERVIEW | WORKLOAD | BLOCKERS | ITEM | DEPENDENCIES | RESOLVE_FIRST |
                                # SPRINT_LIST | COMPARISON | PORTFOLIO | CLARIFICATION | NOT_FOUND |
                                # READ_ONLY | ACCESS_LIMITED
    headline: str
    payload: dict = field(default_factory=dict)
    citations: tuple[Citation, ...] = ()
    notes: tuple[str, ...] = ()
    clarification_options: tuple[str, ...] = ()


@dataclass
class _Ctx:
    identity: Identity
    pid: str
    project_name: str
    levels: dict[str, str]
    members: dict[str, dict]           # employee_id -> {name, role_id, role, manager_id}
    sprint: ADOSprint | None = None
    items: list[ADOWorkItem] = field(default_factory=list)


def _level(acts: frozenset, *, own: bool = False) -> str:
    if Action.READ_FULL in acts:
        return "FULL"
    if own and Action.READ_OWN in acts:
        return "OWN"
    if own and Action.READ_DIRECT_REPORTS in acts:
        return "DIRECT_REPORTS"
    if Action.READ_SUMMARY in acts:
        return "FIELDS"
    if Action.READ_AGGREGATE in acts:
        return "AGGREGATE"
    return "NONE"


class SprintPulseService:
    def __init__(self, repo: KnowledgeRepository, access: AccessControlService, retrieval: RetrievalService,
                 client: ADOClient, clock: Callable[[], datetime] | None = None):
        self._repo = repo
        self._access = access
        self._retrieval = retrieval
        self._client = client
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._roles = {r.id: r.name for r in repo.roles.values()}

    @property
    def data_mode(self) -> str:
        return self._client.mode

    # ------------------------------------------------------------------ #
    # Entry point
    # ------------------------------------------------------------------ #

    def answer(self, identity: Identity, pid: str, question: str) -> SprintAnswer:
        if not self._access.membership(identity, pid).allowed:          # before any discovery
            return SprintAnswer("ACCESS_LIMITED", "You are not authorised for that project.")
        try:
            return self._answer(identity, pid, question)
        except ADOUnavailable as e:
            return self._unavailable(e.reason)

    def _unavailable(self, reason: str) -> SprintAnswer:
        """Live source failed: say so. No mock, cached or partial data is substituted."""
        why = UNAVAILABLE_REASON.get(reason, "Azure DevOps is unavailable")
        return SprintAnswer("SOURCE_UNAVAILABLE",
                            f"Live Azure DevOps data is unavailable ({why}). No mock or cached data was "
                            "substituted, and nothing was changed.",
                            {"data_source": self._source(), "unavailable_reason": reason},
                            notes=("Mock mode (PULSE_ADO_MODE=mock) is the supported demo mode.",))

    def _answer(self, identity: Identity, pid: str, question: str) -> SprintAnswer:
        q = parse_sprint_question(question)
        ctx = self._context(identity, pid)
        if q.kind == "MUTATION":
            return SprintAnswer("READ_ONLY", "Sprint Pulse is read-only: nothing was changed.",
                                {"recorded": False, "ado_write": False, "data_source": self._source()},
                                notes=(READ_ONLY_NOTE,))
        if ctx.levels["items"] == "NONE" and ctx.levels["calendar"] == "NONE":
            return SprintAnswer("ACCESS_LIMITED", "Sprint information is not available to your current role.")
        if q.kind == "SPRINT_LIST":
            return self._sprint_list(ctx)
        if q.kind == "COMPARE":
            return self._compare(ctx, q)
        resolved = self._resolve_sprint(ctx, q.sprint_refs[:1] if len(q.sprint_refs) == 1 else q.sprint_refs)
        if isinstance(resolved, SprintAnswer):
            return resolved
        ctx.sprint = resolved
        ctx.items = list(self._client.sprint_items(pid, resolved.sprint_id))
        if q.kind == "ITEM":
            return self._items(ctx, q)
        if q.kind == "RESOLVE_FIRST":
            return self._resolve_first(ctx, q)
        if q.kind == "DEPENDENCIES":
            return self._dependencies(ctx, q)
        if q.kind == "BLOCKERS":
            return self._blockers_answer(ctx, q)
        if q.kind == "WORKLOAD" or q.role_ids or self._people(ctx, q.text)[0] or q.self_ref:
            return self._workload(ctx, q)
        return self._overview(ctx, q)

    def portfolio(self, identity: Identity) -> SprintAnswer | None:
        """Factory Lead aggregate across explicitly authorised projects (portfolio.aggregate only)."""
        rows = []
        for pid in identity.authorised_project_ids:
            if not self._access.check(identity, pid, "portfolio.aggregate", Action.READ_AGGREGATE).allowed:
                continue
            try:
                sprint = self._client.current_sprint(pid)
                items = list(self._client.sprint_items(pid, sprint.sprint_id)) if sprint else []
                roles = self._role_of(pid)
            except ADOUnavailable as e:
                rows.append({"project_id": pid, "project_name": self._repo.manifest(pid).name, "sprint": None,
                             "note": "live Azure DevOps data unavailable "
                                     f"({UNAVAILABLE_REASON.get(e.reason, 'unavailable')})"})
                continue
            if sprint is None:
                rows.append({"project_id": pid, "project_name": self._repo.manifest(pid).name,
                             "sprint": None, "note": "current sprint could not be determined"})
                continue
            m = compute_metrics(items, roles)
            rows.append({"project_id": pid, "project_name": self._repo.manifest(pid).name,
                         "sprint": sprint.name, "has_blocked_work": m.blocked_items > 0,
                         "metrics": m.as_dict(points=True, ids=False),
                         "risk_indicators": [r["id"] for r in self._risks(None, pid, sprint, items, "AGGREGATE")]})
        if not rows:
            return None
        blocked = [r["project_name"] for r in rows if r.get("has_blocked_work")]
        head = (f"{len(blocked)} of {len(rows)} authorised project(s) have blocked work in the current sprint"
                + (f": {', '.join(blocked)}." if blocked else "."))
        return SprintAnswer("PORTFOLIO", head, {"view": "PORTFOLIO_AGGREGATE", "projects": rows,
                                                "data_source": self._source()},
                            notes=("Aggregate counts only, for projects you hold an explicit membership on. "
                                   "No work items, names or blocker reasons are included.",))

    # ------------------------------------------------------------------ #
    # Context, access and projection
    # ------------------------------------------------------------------ #

    def _source(self) -> dict:
        """Provenance of every sprint answer: mock or live, never mixed, with the retrieval time."""
        live = self._client.mode == "live"
        when = getattr(self._client, "retrieved_at", None) if live else \
            self._clock().isoformat(timespec="seconds")
        return {"mode": self._client.mode, "label": LIVE_LABEL if live else MOCK_LABEL, "retrieved_at": when}

    def _context(self, identity: Identity, pid: str) -> _Ctx:
        acts = {r: self._access.granted_actions(identity, pid, f"sprint.{r}")
                for r in ("items", "points", "blockers", "workload", "calendar")}
        levels = {r: _level(a, own=(r == "workload")) for r, a in acts.items()}
        if levels["points"] == "FIELDS":
            levels["points"] = "NONE"               # no allow-listed summary of points exists
        members = {m.employee_id: {"name": m.display_name, "role_id": m.role_id,
                                   "role": self._roles.get(m.role_id, m.role_id), "manager_id": m.manager_id}
                   for m in self._client.members(pid)}
        return _Ctx(identity, pid, self._repo.manifest(pid).name, levels, members)

    def _role_of(self, pid: str) -> dict[str, str]:
        return {m.employee_id: m.role_id for m in self._client.members(pid)}

    def _view(self, ctx: _Ctx, item: ADOWorkItem, resource: str | None = None):
        return self._access.resource_view(ctx.identity, ctx.pid, owner_project_id=item.project_id,
                                          resource=resource or item.access_resource,
                                          classification=item.classification, sensitivity=item.sensitivity)

    def _assignee_visible(self, ctx: _Ctx, item: ADOWorkItem) -> bool:
        """Owner names: item FULL view, or the persona's own/direct-report items under workload grants."""
        if self._view(ctx, item).view is View.FULL:
            return True
        lvl = ctx.levels["workload"]
        if lvl in ("OWN", "DIRECT_REPORTS", "FULL") and item.assignee_id == ctx.identity.employee_id:
            return True
        if lvl == "DIRECT_REPORTS":
            return ctx.members.get(item.assignee_id or "", {}).get("manager_id") == ctx.identity.employee_id
        return False

    def _node(self, ctx: _Ctx, item: ADOWorkItem, *, resource: str | None = None) -> dict:
        acc = self._view(ctx, item, resource)
        if acc.view is View.FULL:
            m = ctx.members.get(item.assignee_id or "", {})
            node = {"visible": True, "view": "FULL", "record_id": item.record_id, "ado_id": item.ado_id,
                    "title": item.title, "type": item.type, "state": item.raw_state,
                    "state_category": item.state_category, "assignee": m.get("name"), "owner_role": m.get("role"),
                    "priority": item.priority, "parent_id": item.parent_id}
            if ctx.levels["points"] == "FULL":
                node["story_points"] = item.story_points
            return node
        if acc.view is View.FIELDS:
            allowed = set(acc.fields)
            node = {"visible": True, "view": "FIELDS"}
            for f, v in (("record_id" if "id" in allowed else None, item.record_id),
                         ("ado_id" if "ado_id" in allowed else None, item.ado_id),
                         ("type" if "type" in allowed else None, item.type),
                         ("title" if "title" in allowed else None, item.title),
                         ("state" if "state" in allowed else None, item.raw_state)):
                if f:
                    node[f] = v
            if "state" in allowed:
                node["state_category"] = item.state_category
            if "blocked_by" in allowed:
                node["blocked_by"] = [self._ado_ref(ctx, p) for p in item.predecessor_ids]
            if self._assignee_visible(ctx, item):
                node["assignee"] = ctx.members.get(item.assignee_id or "", {}).get("name")
            return node
        return {"visible": False}            # no ID, title, owner or reason

    def _ado_ref(self, ctx: _Ctx, record_id: str) -> str | None:
        """'#4015' if the referenced item is visible to the caller, else None."""
        it = self._item_by_record(ctx, record_id)
        if it is None or self._view(ctx, it).view is View.NONE:
            return None
        return f"#{it.ado_id}"

    def _item_by_record(self, ctx: _Ctx, record_id: str) -> ADOWorkItem | None:
        for it in ctx.items:
            if it.record_id == record_id:
                return it
        if record_id.startswith("WI-") and record_id[3:].isdigit():
            return self._client.work_item(ctx.pid, int(record_id[3:]))
        return None

    def _cite(self, ctx: _Ctx, record_id: str) -> tuple[Citation, ...]:
        """Re-authorised citation: the record itself, or its non-restricted summary; else nothing."""
        unit = self._retrieval.open(ctx.identity, ctx.pid, record_id)
        if unit is not None:
            return (unit.citation,)
        rec = self._repo.get(record_id)
        if rec is None or rec.project_id != ctx.pid or isinstance(rec, Summary):
            return ()
        acc = self._access.record_access(ctx.identity, ctx.pid, rec)
        if acc.view is View.SUMMARY and acc.summary is not None and rec.classification.value != "RESTRICTED":
            unit = self._retrieval.open(ctx.identity, ctx.pid, acc.summary.id)
            return (unit.citation,) if unit else ()
        return ()

    def _sprint_view(self, ctx: _Ctx, s: ADOSprint) -> dict:
        lvl = ctx.levels["calendar"]
        if lvl == "AGGREGATE":
            return {"name": s.name, "timeframe": s.timeframe}
        out = {"sprint_id": s.sprint_id, "name": s.name, "number": s.number, "start_date": s.start_date,
               "end_date": s.end_date, "timeframe": s.timeframe}
        if lvl == "FULL":
            out.update(goal=s.goal, iteration_path=s.iteration_path)
        return out

    def _people(self, ctx: _Ctx, text: str) -> tuple[list[str], list[str]]:
        """(member IDs named in the text, unmatched possessive names). First names must be unique."""
        low = text.lower()
        hits, ambiguous = [], []
        firsts: dict[str, list[str]] = {}
        for eid, m in ctx.members.items():
            firsts.setdefault(m["name"].split()[0].lower().rstrip("."), []).append(eid)
        for eid, m in ctx.members.items():
            if re.search(rf"\b{re.escape(m['name'].lower())}\b", low):
                hits.append(eid)
        for first, eids in firsts.items():
            if re.search(rf"\b{re.escape(first)}('s)?\b", low) and not any(e in hits for e in eids):
                if len(eids) == 1:
                    hits.append(eids[0])
                else:
                    ambiguous.append(first)
        unknown = [n for n in re.findall(r"\b([A-Z][a-z]+)'s\b", text)
                   if n.lower() not in firsts and n.lower() not in ("sprint", "today", "team", "project")]
        return sorted(set(hits)), ambiguous + unknown

    # ------------------------------------------------------------------ #
    # Sprint resolution
    # ------------------------------------------------------------------ #

    def _resolve_sprint(self, ctx: _Ctx, refs) -> ADOSprint | SprintAnswer:
        sprints = self._client.sprints(ctx.pid)
        names = tuple(s.name + (" (current)" if s.timeframe == "current" else "") for s in sprints)
        distinct = {r for r in refs}
        if len(distinct) > 1:
            return SprintAnswer("CLARIFICATION", "Your question mentions more than one sprint. Which one did you "
                                "mean? (To compare sprints, ask 'Compare Sprint 13 and Sprint 14'.)",
                                {"sprints_available": list(names)}, clarification_options=names)
        ref = next(iter(distinct), "current")
        current = self._client.current_sprint(ctx.pid)
        if ref == "current":
            if current is None:
                return SprintAnswer("CLARIFICATION", "The current sprint could not be determined from the sprint "
                                    "data, so I will not guess. Which sprint do you mean?",
                                    {"sprints_available": list(names)}, clarification_options=names)
            return current
        if ref in ("previous", "next"):
            if current is None:
                return SprintAnswer("CLARIFICATION", "Which sprint do you mean?", {"sprints_available": list(names)},
                                    clarification_options=names)
            ordered = list(sprints)
            i = ordered.index(current)
            j = i - 1 if ref == "previous" else i + 1
            if 0 <= j < len(ordered):
                return ordered[j]
            return SprintAnswer("NOT_FOUND", f"There is no {ref} sprint in {ctx.project_name}'s sprint data.",
                                {"sprints_available": list(names)}, clarification_options=names)
        match = [s for s in sprints if s.number == ref]
        if len(match) == 1:
            return match[0]
        if len(match) > 1:
            return SprintAnswer("CLARIFICATION", f"More than one sprint is numbered {ref}. Which one?",
                                {"sprints_available": list(names)},
                                clarification_options=tuple(s.iteration_path for s in match))
        return SprintAnswer("NOT_FOUND", f"Sprint {ref} is not in {ctx.project_name}'s sprint data. I have not "
                            "substituted another sprint.", {"sprints_available": list(names)},
                            clarification_options=names)

    # ------------------------------------------------------------------ #
    # Metrics and charts (role-aware)
    # ------------------------------------------------------------------ #

    def _visible_items(self, ctx: _Ctx) -> list[ADOWorkItem]:
        return [i for i in ctx.items if self._view(ctx, i).view is not View.NONE]

    def _metrics(self, ctx: _Ctx, items: list[ADOWorkItem] | None = None) -> dict:
        lvl = ctx.levels["items"]
        role_of = {e: m["role_id"] for e, m in ctx.members.items()}
        if lvl == "AGGREGATE":
            m = compute_metrics(items if items is not None else ctx.items, role_of)
            return {"level": "AGGREGATE", **m.as_dict(points=ctx.levels["points"] in ("FULL", "AGGREGATE"),
                                                       ids=False)}
        if lvl == "FULL":
            base = items if items is not None else self._visible_items(ctx)
            m = compute_metrics(base, role_of)
            return {"level": "FULL", **m.as_dict(points=ctx.levels["points"] == "FULL", ids=True)}
        base = items if items is not None else self._visible_items(ctx)
        m = compute_metrics(base, None)
        d = m.as_dict(points=False, ids=False)
        d.pop("cross_role_dependencies")        # owner roles are not in the allow-list
        return {"level": "FIELDS", "basis": "items visible to your role", **d}

    @staticmethod
    def _chart(metrics: dict) -> dict:
        return {"state_distribution": {_STATE_LABEL[k]: v for k, v in metrics["by_state"].items()
                                       if v or k != "UNKNOWN"}}

    # ------------------------------------------------------------------ #
    # Answers
    # ------------------------------------------------------------------ #

    def _base_payload(self, ctx: _Ctx) -> dict:
        return {"project": ctx.project_name, "sprint": self._sprint_view(ctx, ctx.sprint),
                "data_source": self._source(), "access": dict(ctx.levels)}

    def _sprint_cites(self, ctx: _Ctx) -> tuple[Citation, ...]:
        return self._cite(ctx, ctx.sprint.sprint_id) if ctx.levels["calendar"] in ("FULL", "FIELDS") else ()

    def _overview(self, ctx: _Ctx, q: SprintQuery) -> SprintAnswer:
        metrics = self._metrics(ctx)
        payload = self._base_payload(ctx)
        payload.update(metrics=metrics, charts=self._chart(metrics))
        if ctx.levels["workload"] in ("FULL", "AGGREGATE"):
            payload["workload"] = self._workload_groups(ctx, None, [], "role")
        payload["risks"] = self._risks(ctx, ctx.pid, ctx.sprint, ctx.items, ctx.levels["blockers"])
        blockers, cites = self._blocker_list(ctx)
        if blockers is not None:
            payload["blockers"] = blockers
        payload["recommended_actions"] = self._actions_from(blockers)
        head = self._overview_headline(ctx, metrics)
        notes = [OWNER_NOTE] if ctx.levels["items"] == "FULL" else []
        if metrics.get("points") and not metrics["points"]["estimates_complete"]:
            notes.append("Some items have no estimate; story-point figures cover estimated items only.")
        return SprintAnswer("OVERVIEW", head, payload, self._sprint_cites(ctx) + cites, tuple(notes))

    def _overview_headline(self, ctx: _Ctx, m: dict) -> str:
        s = ctx.sprint
        tf = {"current": "current sprint", "past": "past sprint", "future": "future sprint"}.get(s.timeframe, "sprint")
        st = m["by_state"]
        head = (f"{s.name} ({tf}, {ctx.project_name}): {m['total_items']} work items: {st['DONE']} done, "
                f"{st['IN_PROGRESS']} in progress, {st['BLOCKED']} blocked, {st['TO_DO']} to do. "
                f"Item completion {m['item_completion_pct']}%.")
        p = m.get("points")
        if p:
            head += (f" Story points: {p['completed']} of {p['committed']} completed "
                     f"({p['point_completion_pct']}%), {p['remaining']} remaining.")
        if m["level"] == "FIELDS":
            head += " (Counts cover the items visible to your role; story points are not available to it.)"
        if m["level"] == "AGGREGATE":
            head += " (Aggregate view.)"
        return head

    # -- workload ---------------------------------------------------------- #

    def _workload(self, ctx: _Ctx, q: SprintQuery) -> SprintAnswer:
        people, unknown = self._people(ctx, q.text)
        if unknown and not people:
            return SprintAnswer("NOT_FOUND", f"I can't find a team member named {unknown[0].title()} in "
                                f"{ctx.project_name}, or the name matches more than one person.",
                                self._base_payload(ctx))
        if q.self_ref and not people:
            people = [ctx.identity.employee_id]
        group = q.group_by or ("assignee" if people else "role")
        payload = self._base_payload(ctx)
        lvl_items, lvl_work = ctx.levels["items"], ctx.levels["workload"]
        notes = [WORKLOAD_NOTE]

        if lvl_items == "AGGREGATE" or (lvl_items == "FIELDS" and lvl_work in ("NONE", "AGGREGATE")):
            if people or q.role_ids:
                return SprintAnswer("ACCESS_LIMITED", "Per-person and per-team work-item views are not available "
                                    "to your role.", payload, notes=(WORKLOAD_NOTE,))
        # Which items may be listed, per the approved grants:
        allowed_people = None                       # None = any member
        if lvl_items != "FULL":
            if lvl_work == "OWN":
                allowed_people = {ctx.identity.employee_id}
            elif lvl_work == "DIRECT_REPORTS":
                allowed_people = {e for e, m in ctx.members.items() if m["manager_id"] == ctx.identity.employee_id}
            elif lvl_work == "FULL":
                allowed_people = None
            else:
                allowed_people = set()
        targets = list(people)
        if q.role_ids:
            targets += [e for e, m in ctx.members.items() if m["role_id"] in q.role_ids]
        if not targets:
            # An unfiltered workload request ("show everyone's workload") follows sprint.workload exactly,
            # whatever the item-level grant: OWN -> own items, DIRECT_REPORTS -> reports, FULL -> everyone.
            if lvl_work == "NONE":
                return SprintAnswer("ACCESS_LIMITED", "Workload views are not available to your role.", payload,
                                    notes=(WORKLOAD_NOTE,))
            if lvl_work == "OWN":
                targets = [ctx.identity.employee_id]
                notes.append("Your role can view your own workload only.")
                people = targets
                group = q.group_by or "assignee"
            elif lvl_work == "DIRECT_REPORTS":
                targets = sorted(e for e, m in ctx.members.items() if m["manager_id"] == ctx.identity.employee_id)
                allowed_people = set(targets)
                group = q.group_by or "assignee"
            elif lvl_work == "FULL":
                group = q.group_by or "assignee"
        if allowed_people is not None and targets:
            denied = [t for t in targets if t not in allowed_people]
            targets = [t for t in targets if t in allowed_people]
            if not targets:
                return SprintAnswer("ACCESS_LIMITED", "That person's or team's work items are not available to your "
                                    "role." + (" You can view your direct reports." if lvl_work == "DIRECT_REPORTS"
                                               else ""), payload, notes=(WORKLOAD_NOTE,))
            if denied:
                notes.append("Some people you asked about are outside your permitted view and are not shown.")
        payload["workload"] = self._workload_groups(ctx, set(targets) if (targets or allowed_people is not None)
                                                    else None, q.role_ids, group, allowed_people)
        rows = payload["workload"]["groups"]
        if payload["workload"]["level"] == "AGGREGATE":           # counts only: no item listing, no names
            return SprintAnswer("WORKLOAD", f"{ctx.sprint.name}: aggregate workload by role (counts only).",
                                payload, self._sprint_cites(ctx), tuple(notes))
        n = sum(len(g.get("items", [])) for g in rows)
        who = (", ".join(ctx.members[t]["name"] for t in people if t in ctx.members) if people else
               (" and ".join(f"the {TEAM_LABEL.get(r, self._roles[r])} team" for r in q.role_ids)
                if q.role_ids else "the team"))
        if people == [ctx.identity.employee_id]:
            who = "you"
        open_n = sum(1 for g in rows for i in g.get("items", []) if i.get("state_category") != "DONE")
        listed = [i for g in rows for i in g.get("items", [])]
        head = (f"{ctx.sprint.name}: {n} work item(s) assigned to {who}, {open_n} not done"
                + (": " + "; ".join(f"#{i.get('ado_id')} {i.get('title')} ({i.get('state')})" for i in listed[:6])
                   if listed and len(listed) <= 6 else "") + "."
                if n or rows else f"{ctx.sprint.name}: no work items assigned to {who}.")
        cites = self._sprint_cites(ctx) + tuple(c for g in rows for i in g.get("items", [])
                                                if i.get("record_id") for c in self._cite(ctx, i["record_id"]))
        return SprintAnswer("WORKLOAD", head, payload, _dedupe(cites), tuple(notes + [OWNER_NOTE]))

    def _workload_groups(self, ctx: _Ctx, targets: set | None, role_ids, group: str,
                         allowed_people: set | None = None) -> dict:
        lvl_work, lvl_items = ctx.levels["workload"], ctx.levels["items"]
        if targets is None and lvl_work == "AGGREGATE" or (lvl_items == "AGGREGATE"):
            counts: dict[str, dict] = {}
            for it in ctx.items:
                role = ctx.members.get(it.assignee_id or "", {}).get("role", "Unassigned")
                c = counts.setdefault(role, {"items": 0, "open": 0, "people": set()})
                c["items"] += 1
                c["open"] += it.state_category != "DONE"
                c["people"].add(it.assignee_id)
            merged, other = {}, {"items": 0, "open": 0}
            for role, c in counts.items():
                if len(c["people"]) >= MIN_AGG_GROUP:
                    merged[role] = {"items": c["items"], "open": c["open"]}
                else:
                    other["items"] += c["items"]
                    other["open"] += c["open"]
            if other["items"]:
                merged["Other roles (merged: fewer than 2 people)"] = other
            return {"level": "AGGREGATE", "group_by": "role",
                    "groups": [{"label": k, **v} for k, v in sorted(merged.items())], "note": WORKLOAD_NOTE}
        items = [i for i in ctx.items if (targets is None or i.assignee_id in targets)
                 and (allowed_people is None or i.assignee_id in allowed_people)]
        show_points = ctx.levels["points"] == "FULL"
        groups: dict[str, list] = {}
        for it in items:
            node = self._node(ctx, it)
            if not node["visible"]:
                continue
            if lvl_items != "FULL" and "assignee" not in node:
                node["assignee"] = ctx.members.get(it.assignee_id or "", {}).get("name")   # permitted own/report
            m = ctx.members.get(it.assignee_id or "", {})
            key = {"role": m.get("role", "Unassigned"), "assignee": m.get("name", "Unassigned"),
                   "state": _STATE_LABEL.get(it.state_category, "Unknown"), "type": it.type}.get(group, "All")
            groups.setdefault(key, []).append(node)
        out = []
        for k in sorted(groups):
            nodes = groups[k]
            g = {"label": k, "items": nodes, "count": len(nodes),
                 "by_state": {_STATE_LABEL[c]: sum(1 for n in nodes if n.get("state_category") == c)
                              for c in ("TO_DO", "IN_PROGRESS", "BLOCKED", "DONE")}}
            if show_points and lvl_work == "FULL":           # per-group totals only with a full workload grant
                g["points"] = sum(n.get("story_points") or 0 for n in nodes
                                  if not (n.get("parent_id") and any(x.record_id == n["parent_id"] for x in ctx.items)))
            out.append(g)
        level = "FULL" if lvl_work == "FULL" else ("ITEMS" if lvl_items == "FULL" and targets is not None
                                                     and lvl_work not in ("OWN", "DIRECT_REPORTS")
                                                     else lvl_work)
        if lvl_items == "FULL" and lvl_work in ("OWN", "DIRECT_REPORTS", "AGGREGATE") and targets and \
                targets - ({ctx.identity.employee_id} if lvl_work == "OWN" else set()):
            level = "ITEMS"                                   # item listing, no per-person workload figures
        return {"level": level, "group_by": group,
                "groups": out, "note": WORKLOAD_NOTE}

    # -- blockers and dependencies --------------------------------------- #

    def _graph(self, ctx: _Ctx) -> DependencyGraph:
        return DependencyGraph([(d.predecessor_id, d.successor_id) for d in self._client.dependencies(ctx.pid)])

    def _approval_dependency(self, ctx: _Ctx, item: ADOWorkItem) -> dict | None:
        """Structured: the item links a governance reference that has a designated approver."""
        gov = {a.reference_id: a for a in self._repo.manifest(ctx.pid).governance}
        for rid in item.related_ids:
            a = gov.get(rid)
            if a is None:
                continue
            ref_cite = self._cite(ctx, rid)
            return {"type": "APPROVAL", "approval_type": a.approval_type,
                    "approver": ctx.members.get(a.approver_id, {}).get("name", a.approver_id),
                    "approver_role": self._roles.get(a.approver_role_id, a.approver_role_id),
                    "sla_hours": a.sla_hours, "reference_id": rid if ref_cite else None,
                    "sla_note": SLA_NOTE, "_cites": ref_cite}
        return None

    def _escalation(self, ctx: _Ctx, keyword: str) -> tuple[list[dict], tuple[Citation, ...]]:
        lines, cites = [], ()
        for rec in self._repo.collection(ctx.pid, "sops"):
            if not isinstance(rec, SOP) or rec.access.resource != "escalation":
                continue
            unit = self._retrieval.open(ctx.identity, ctx.pid, rec.id)
            if unit is None or unit.view is not View.FULL:
                continue
            for step in rec.steps:
                if re.search(rf"\b{keyword}", step, re.I):
                    lines.append({"text": step, "source_id": rec.id})
            if lines:
                cites += (unit.citation,)
        return lines, cites

    def _blocker(self, ctx: _Ctx, item: ADOWorkItem, graph: DependencyGraph) -> tuple[dict, tuple[Citation, ...]]:
        """Full blocker analysis for one authorised blocked item (blockers FULL view)."""
        node = self._node(ctx, item)
        cites: tuple[Citation, ...] = ()
        upstream, hidden = [], 0
        for rid, hops in graph.upstream(item.record_id):
            it = self._item_by_record(ctx, rid)
            n = self._node(ctx, it) if it else {"visible": False}
            if not n["visible"]:
                hidden += 1
                continue
            n["hops"] = hops
            n["is_blocking"] = it.state_category != "DONE"      # a dependency is not automatically a blocker
            upstream.append(n)
        downstream = []
        for rid, hops in graph.downstream(item.record_id):
            it = self._item_by_record(ctx, rid)
            n = self._node(ctx, it) if it else {"visible": False}
            if not n["visible"]:
                hidden += 1
                continue
            n["hops"] = hops
            downstream.append(n)
        direct = [n for n in upstream if n["hops"] == 1]
        open_direct = [n for n in direct if n["is_blocking"]]
        # Root cause: the furthest unfinished visible upstream item, else the item itself.
        roots = [n for n in upstream if n["is_blocking"] and not any(
            p for p in graph.direct_predecessors(n["record_id"])
            if (pi := self._item_by_record(ctx, p)) and pi.state_category != "DONE")]
        root_item = self._item_by_record(ctx, roots[-1]["record_id"]) if roots else item
        approval = self._approval_dependency(ctx, root_item)
        if approval:
            cites += approval.pop("_cites")
        my_role = ctx.members.get(item.assignee_id or "", {}).get("role_id")
        cross = [n for n in upstream if n["is_blocking"] and n.get("owner_role")
                 and ctx.members.get(self._item_by_record(ctx, n["record_id"]).assignee_id or "", {}).get("role_id")
                 != my_role]
        children = [self._node(ctx, c) for c in ctx.items if c.parent_id == item.record_id]
        keyword = "compliance" if approval else "technical"
        escalation, esc_cites = self._escalation(ctx, keyword)
        cites += esc_cites
        context = [{"record_id": h.citation.record_id, "title": h.citation.title, "collection": h.collection}
                   for h in self._retrieval.related(ctx.identity, ctx.pid, item.record_id, max_hops=1, limit=5)
                   if h.collection != "work_items"]
        cites += tuple(c for r in context[:3] for c in self._cite(ctx, r["record_id"]))
        if approval and approval["reference_id"]:
            context = [c for c in context if c["record_id"] != approval["reference_id"]] + \
                [{"record_id": approval["reference_id"], "title": "Approval reference", "collection": "governance"}]
        analysis = {
            "item": node, "documented_reason": item.blocked_reason,
            "direct_blockers": direct, "blocking_now": [n["ado_id"] for n in open_direct],
            "upstream_chain": list(reversed(upstream)), "downstream_impacted": downstream,
            "hidden_dependencies": hidden, "root_cause": self._node(ctx, root_item) if roots else None,
            "approval_dependency": approval, "cross_role": bool(cross),
            "cross_role_with": sorted({n["owner_role"] for n in cross}), "child_tasks": children,
            "escalation": escalation, "supporting_context": context,
            "next_actions": self._next_actions(ctx, item, root_item if roots else None, approval, downstream,
                                               escalation),
        }
        return analysis, cites + self._cite(ctx, item.record_id)

    def _next_actions(self, ctx, item, root, approval, downstream, escalation) -> list[str]:
        acts = []
        if root is not None:
            m = ctx.members.get(root.assignee_id or "", {})
            acts.append(f"Unblock #{root.ado_id} first (owned by the {m.get('role', 'owning')} role); #{item.ado_id} "
                        f"depends on it.")
        if approval:
            ref = f" under {approval['reference_id']}" if approval["reference_id"] else ""
            target = f"#{(root or item).ado_id}"
            acts.append(f"Confirm the approval request{ref} for {target} is with {approval['approver']} "
                        f"({approval['approver_role']}); the documented SLA is {approval['sla_hours']} hours, "
                        "a target for the decision, not a guaranteed unblock time.")
            acts.append(f"After the decision, the item owner updates {target} in Azure DevOps. ProjectPulse "
                        "never changes work-item states.")
        if downstream:
            ids = ", ".join(f"#{n['ado_id']}" for n in downstream if n.get("ado_id"))
            acts.append(f"Plan around the downstream impact on {ids}.")
        if escalation:
            acts.append(f"If it stays unresolved, escalate as documented in {escalation[0]['source_id']}: "
                        f"{escalation[0]['text']}")
        return acts

    def _blocker_list(self, ctx: _Ctx) -> tuple[dict | None, tuple[Citation, ...]]:
        lvl = ctx.levels["blockers"]
        blocked = [i for i in ctx.items if i.state_category == "BLOCKED"]
        if lvl == "NONE":
            return None, ()
        if lvl == "AGGREGATE":
            return {"level": "AGGREGATE", "blocked_count": len(blocked)}, ()
        graph = self._graph(ctx)
        if lvl == "FIELDS":
            nodes = [n for n in (self._node(ctx, i, resource="sprint.blockers") for i in blocked) if n["visible"]]
            return ({"level": "FIELDS", "blocked_count": len(nodes), "items": nodes,
                     "note": "Blocker reasons, owners and policy detail are not available to your role."},
                    tuple(c for n in nodes if n.get("record_id") for c in self._cite(ctx, n["record_id"])))
        analyses, cites = [], ()
        for it in blocked:
            if self._view(ctx, it, "sprint.blockers").view is not View.FULL:
                continue
            a, c = self._blocker(ctx, it, graph)
            analyses.append(a)
            cites += c
        # Root blockers first: items that block other blocked items.
        analyses.sort(key=lambda a: (-len(a["downstream_impacted"]), a["item"]["ado_id"]))
        return {"level": "FULL", "blocked_count": len(analyses), "analyses": analyses}, _dedupe(cites)

    @staticmethod
    def _actions_from(blockers: dict | None) -> list[str]:
        if not blockers or blockers.get("level") != "FULL":
            return []
        seen, out = set(), []
        for a in blockers["analyses"]:
            for act in a["next_actions"]:
                if act not in seen:
                    seen.add(act)
                    out.append(act)
        return out

    def _blockers_answer(self, ctx: _Ctx, q: SprintQuery) -> SprintAnswer:
        people, unknown = self._people(ctx, q.text)
        if unknown and not people:
            return SprintAnswer("NOT_FOUND", f"I can't find a team member named {unknown[0].title()} in "
                                f"{ctx.project_name}, or the name matches more than one person.",
                                self._base_payload(ctx))
        blockers, cites = self._blocker_list(ctx)
        payload = self._base_payload(ctx)
        if blockers is None:
            return SprintAnswer("ACCESS_LIMITED", "Blocker information is not available to your role.", payload)
        notes = [OWNER_NOTE]
        if people or q.self_ref:
            targets = set(people or [ctx.identity.employee_id])
            permitted = blockers["level"] == "FULL" or any(
                self._assignee_visible(ctx, i) for i in ctx.items if i.assignee_id in targets)
            if not permitted:
                return SprintAnswer("ACCESS_LIMITED", "Per-person blocker views are not available to your role.",
                                    payload)
            if blockers["level"] == "FULL":
                blockers = {**blockers, "analyses": [a for a in blockers["analyses"]
                                                     if self._item_by_record(ctx, a["item"]["record_id"]).assignee_id
                                                     in targets]}
                blockers["blocked_count"] = len(blockers["analyses"])
            elif blockers["level"] == "FIELDS":
                keep = {i.ado_id for i in ctx.items if i.assignee_id in targets and self._assignee_visible(ctx, i)}
                blockers = {**blockers, "items": [n for n in blockers["items"] if n.get("ado_id") in keep]}
                blockers["blocked_count"] = len(blockers["items"])
        payload["blockers"] = blockers
        payload["risks"] = self._risks(ctx, ctx.pid, ctx.sprint, ctx.items, ctx.levels["blockers"])
        payload["recommended_actions"] = self._actions_from(blockers)
        if any(a.get("approval_dependency") for a in blockers.get("analyses", [])):
            notes += [SLA_NOTE, SEPARATE_NOTE]
        if blockers["level"] == "FIELDS":
            notes.append(blockers["note"])
        return SprintAnswer("BLOCKERS", self._blockers_headline(ctx, blockers, people), payload,
                            _dedupe(self._sprint_cites(ctx) + cites), tuple(notes))

    def _blockers_headline(self, ctx: _Ctx, b: dict, people) -> str:
        s = ctx.sprint.name
        if b["level"] == "AGGREGATE":
            return f"{s}: {b['blocked_count']} blocked work item(s) (aggregate view)."
        if b["level"] == "FIELDS":
            parts = [f"#{n.get('ado_id')} {n.get('title')}" + (f" (blocked by {', '.join(x for x in n['blocked_by'] if x)})"
                                                                if n.get("blocked_by") and any(n["blocked_by"]) else "")
                     for n in b["items"]]
            return f"{s}: {b['blocked_count']} blocked item(s): " + "; ".join(parts) + "." if parts else \
                f"{s}: no blocked items in your view."
        if not b["analyses"]:
            who = " for " + ", ".join(ctx.members[p]["name"] for p in people) if people else ""
            return f"{s}: no blocked work items{who}."
        parts = []
        for a in b["analyses"]:
            it = a["item"]
            if a["blocking_now"]:
                line = (f"#{it['ado_id']} ({it['owner_role']}) is blocked by "
                        + ", ".join(f"#{x}" for x in a["blocking_now"]))
                ap, root = a["approval_dependency"], a["root_cause"]
                if ap and root:
                    ref = f" under {ap['reference_id']}" if ap["reference_id"] else ""
                    line += (f", which waits on {ap['approver_role'].lower()} approval{ref} ({ap['approver']}; "
                             f"documented SLA {ap['sla_hours']}h)")
                parts.append(line)
            elif a["approval_dependency"]:
                ap = a["approval_dependency"]
                ref = f" under {ap['reference_id']}" if ap["reference_id"] else ""
                parts.append(f"#{it['ado_id']} ({it['owner_role']}) is waiting on {ap['approver_role'].lower()} "
                             f"approval{ref} ({ap['approver']}; documented SLA {ap['sla_hours']}h)")
            else:
                parts.append(f"#{it['ado_id']} ({it['owner_role']}) is blocked: {a['documented_reason'] or 'reason not documented'}")
        return f"{s}: {b['blocked_count']} blocked item(s). " + "; ".join(parts) + "."

    def _items(self, ctx: _Ctx, q: SprintQuery) -> SprintAnswer:
        payload = self._base_payload(ctx)
        results, cites, missing = [], (), []
        graph = self._graph(ctx)
        for ado in q.ado_ids[:5]:
            it = self._client.work_item(ctx.pid, ado)
            node = self._node(ctx, it) if it else {"visible": False}
            if not node["visible"]:
                missing.append(ado)
                continue
            entry = {"item": node, "in_this_sprint": it.sprint_id == ctx.sprint.sprint_id}
            if it.state_category == "BLOCKED" and ctx.levels["blockers"] == "FULL":
                saved = ctx.items
                if it.record_id not in {i.record_id for i in ctx.items}:
                    ctx.items = list(ctx.items) + [it]
                analysis, c = self._blocker(ctx, it, graph)
                ctx.items = saved
                entry["blocker"] = analysis
                cites += c
            elif ctx.levels["blockers"] in ("FULL", "FIELDS"):
                down = [self._node(ctx, x) for rid, _ in graph.downstream(it.record_id)
                        if (x := self._item_by_record(ctx, rid))]
                entry["downstream_impacted"] = [n for n in down if n["visible"]]
                entry["hidden_dependencies"] = sum(1 for n in down if not n["visible"])
                if ctx.levels["blockers"] == "FIELDS" and it.state_category == "BLOCKED":
                    entry["note"] = "The blocker reason and policy detail are not available to your role."
            cites += self._cite(ctx, it.record_id)
            results.append(entry)
        payload["items"] = results
        if missing:
            payload["unavailable"] = len(missing)
        if not results:
            msg = ("I can't show " + ", ".join(f"#{m}" for m in missing) + ": it is not in this project's sprint "
                   "data or it is not available to your role.")
            if ctx.levels["items"] == "AGGREGATE":
                msg += " Your role has aggregate sprint views only."
            return SprintAnswer("NOT_FOUND", msg, payload)
        heads = []
        for e in results:
            n = e["item"]
            h = f"#{n.get('ado_id')} {n.get('title', '')} is {n.get('state', 'in an unknown state')}"
            if n.get("assignee") and n.get("view") == "FULL":
                h += f" (owner: {n['assignee']}, {n['owner_role']})"
            b = e.get("blocker")
            if b:
                if b["blocking_now"]:
                    h += ", blocked by " + ", ".join(f"#{x}" for x in b["blocking_now"])
                if b["root_cause"] and b["root_cause"].get("ado_id") not in b["blocking_now"]:
                    h += f"; root cause #{b['root_cause']['ado_id']}"
                ap = b["approval_dependency"]
                if ap:
                    target = f"#{b['root_cause']['ado_id']}" if b["root_cause"] else "it"
                    ref = f" under {ap['reference_id']}" if ap["reference_id"] else ""
                    h += (f"; {target} waits on {ap['approver_role'].lower()} approval{ref} from {ap['approver']} "
                          f"(documented SLA {ap['sla_hours']}h)")
                if b["downstream_impacted"]:
                    h += "; downstream impact: " + ", ".join(f"#{d['ado_id']}" for d in b["downstream_impacted"])
            elif e.get("downstream_impacted"):
                h += "; downstream: " + ", ".join(f"#{d['ado_id']}" for d in e["downstream_impacted"])
            heads.append(h + ".")
        notes = [OWNER_NOTE]
        if any(e.get("blocker", {}).get("approval_dependency") for e in results):
            notes += [SLA_NOTE, SEPARATE_NOTE]
        payload["recommended_actions"] = [a for e in results for a in e.get("blocker", {}).get("next_actions", [])]
        return SprintAnswer("ITEM", " ".join(heads), payload, _dedupe(cites), tuple(notes))

    def _dependencies(self, ctx: _Ctx, q: SprintQuery) -> SprintAnswer:
        payload = self._base_payload(ctx)
        lvl = ctx.levels["blockers"]
        if lvl in ("NONE", "AGGREGATE"):
            m = compute_metrics(ctx.items, {e: x["role_id"] for e, x in ctx.members.items()})
            payload["dependencies"] = {"level": "AGGREGATE", "cross_role_dependencies": m.cross_role_dependencies}
            return SprintAnswer("DEPENDENCIES", f"{ctx.sprint.name}: {m.cross_role_dependencies} cross-role "
                                "dependency link(s) (aggregate view).", payload)
        graph = self._graph(ctx)
        scope = {i.record_id for i in ctx.items}
        edges, hidden = [], 0
        for p, s in sorted(set(graph.edges)):
            if p not in scope and s not in scope:
                continue
            pi, si = self._item_by_record(ctx, p), self._item_by_record(ctx, s)
            pn = self._node(ctx, pi) if pi else {"visible": False}
            sn = self._node(ctx, si) if si else {"visible": False}
            if not (pn["visible"] and sn["visible"]):
                hidden += 1
                continue
            e = {"from": pn, "to": sn, "relationship": f"#{sn['ado_id']} depends on #{pn['ado_id']}",
                 "blocking_now": pi.state_category != "DONE" and si.state_category == "BLOCKED"}
            if lvl == "FULL" and ctx.levels["items"] == "FULL":
                rp = ctx.members.get(pi.assignee_id or "", {}).get("role_id")
                rs = ctx.members.get(si.assignee_id or "", {}).get("role_id")
                e["cross_role"] = rp != rs
                if q.role_ids and len(q.role_ids) >= 2 and not ({rp, rs} >= set(q.role_ids[:2])):
                    continue
                if q.role_ids and len(q.role_ids) == 1 and q.role_ids[0] not in (rp, rs):
                    continue
            edges.append(e)
        payload["dependencies"] = {"level": lvl, "edges": edges, "hidden_links": hidden,
                                   "cycles": len(graph.cycles())}
        if not edges:
            head = f"{ctx.sprint.name}: no dependency links found" + (
                " between those roles." if q.role_ids else " in this sprint.")
        else:
            head = f"{ctx.sprint.name}: " + "; ".join(
                e["relationship"] + (f" ({e['from'].get('owner_role')} → {e['to'].get('owner_role')})"
                                     if e.get("cross_role") else "")
                + (", currently blocking" if e["blocking_now"] else ", not currently blocking") for e in edges) + "."
        notes = ["A dependency link is not automatically a blocker: it blocks only while the predecessor is "
                 "unfinished."]
        if hidden:
            notes.append(f"{hidden} dependency link(s) involve work items you are not authorised to view; they are "
                         "counted but not identified.")
        cites = tuple(c for e in edges for n in (e["from"], e["to"]) if n.get("record_id")
                      for c in self._cite(ctx, n["record_id"]))
        return SprintAnswer("DEPENDENCIES", head, payload, _dedupe(self._sprint_cites(ctx) + cites), tuple(notes))

    def _resolve_first(self, ctx: _Ctx, q: SprintQuery) -> SprintAnswer:
        payload = self._base_payload(ctx)
        if ctx.levels["items"] != "FULL" or ctx.levels["blockers"] != "FULL":
            return SprintAnswer("ACCESS_LIMITED", "Prioritised item recommendations need full work-item and blocker "
                                "views, which your role does not have.", payload)
        graph = self._graph(ctx)
        role_members = {e for e, m in ctx.members.items() if m["role_id"] in q.role_ids} if q.role_ids else \
            ({ctx.identity.employee_id} if q.self_ref else None)
        cands = [i for i in ctx.items if i.state_category != "DONE" and self._view(ctx, i).view is View.FULL
                 and (role_members is None or i.assignee_id in role_members)]

        def impact(i):
            return [rid for rid, _ in graph.downstream(i.record_id)
                    if (x := self._item_by_record(ctx, rid)) and x.state_category != "DONE"]
        # Rule (documented): most unfinished downstream items first, then Blocked before other states,
        # then ADO priority (1 = highest), then ADO ID. No similarity or model is involved.
        ranked = sorted(cands, key=lambda i: (-len(impact(i)), i.state_category != "BLOCKED", i.priority, i.ado_id))
        rows, cites = [], ()
        for i in ranked[:3]:
            imp = impact(i)
            reason = []
            if imp:
                reason.append("blocks " + ", ".join(f"#{self._item_by_record(ctx, r).ado_id}" for r in imp))
            if i.state_category == "BLOCKED":
                ap = self._approval_dependency(ctx, i)
                if ap:
                    cites += ap.pop("_cites")
                    reason.append(f"waiting on {ap['approver_role'].lower()} approval from {ap['approver']}")
                else:
                    reason.append("blocked")
            reason.append(f"priority {i.priority}")
            rows.append({"item": self._node(ctx, i), "reason": "; ".join(reason), "downstream_open": len(imp)})
            cites += self._cite(ctx, i.record_id)
        payload["resolve_first"] = rows
        payload["rule"] = ("Most unfinished downstream items first, then Blocked items, then ADO priority, then "
                           "ADO ID.")
        scope = " and ".join(f"the {TEAM_LABEL.get(r, self._roles[r])} team" for r in q.role_ids) if q.role_ids \
            else "the team"
        head = (f"{ctx.sprint.name}, suggested order for {scope}: " + "; ".join(
            f"#{r['item']['ado_id']} {r['item']['title']} ({r['reason']})" for r in rows) + ".") if rows else \
            f"{ctx.sprint.name}: nothing open for {scope}."
        return SprintAnswer("RESOLVE_FIRST", head, payload, _dedupe(self._sprint_cites(ctx) + cites),
                            (OWNER_NOTE, "This ordering is a transparent rule, not a prediction."))

    def _sprint_list(self, ctx: _Ctx) -> SprintAnswer:
        sprints = self._client.sprints(ctx.pid)
        views = [self._sprint_view(ctx, s) for s in sprints]
        if ctx.levels["calendar"] == "AGGREGATE":
            views = [v for v in views if v["timeframe"] == "current"]
        head = f"Sprints in {ctx.project_name}: " + ", ".join(
            v["name"] + (" (current)" if v["timeframe"] == "current" else "") for v in views) + "."
        return SprintAnswer("SPRINT_LIST", head, {"project": ctx.project_name, "sprints": views,
                                                  "data_source": self._source(), "access": dict(ctx.levels)})

    def _compare(self, ctx: _Ctx, q: SprintQuery) -> SprintAnswer:
        refs = list(dict.fromkeys(q.sprint_refs))
        if len(refs) == 1:
            refs = ["current", refs[0]]
        resolved = []
        for r in refs[:2]:
            s = self._resolve_sprint(ctx, (r,))
            if isinstance(s, SprintAnswer):
                return s
            resolved.append(s)
        if resolved[0].sprint_id == resolved[1].sprint_id:
            return SprintAnswer("CLARIFICATION", "Those references are the same sprint. Which two sprints should I "
                                "compare?", clarification_options=tuple(s.name for s in self._client.sprints(ctx.pid)))
        resolved.sort(key=lambda s: s.start_date)
        cols = []
        for s in resolved:
            ctx.sprint, ctx.items = s, list(self._client.sprint_items(ctx.pid, s.sprint_id))
            cols.append({"sprint": self._sprint_view(ctx, s), "metrics": self._metrics(ctx)})
        a, b = cols[0]["metrics"], cols[1]["metrics"]
        delta = {"total_items": b["total_items"] - a["total_items"], "done": b["by_state"]["DONE"] - a["by_state"]["DONE"]}
        if a.get("points") and b.get("points"):
            delta["completed_points"] = b["points"]["completed"] - a["points"]["completed"]
        notes = ["Values are as recorded now. An in-progress sprint is not final.",
                 "This is not velocity: the data has no sprint-start commitment snapshots, so no trend or forecast "
                 "is derived."]
        head = " vs ".join(
            f"{c['sprint']['name']} ({c['sprint']['timeframe']}): {c['metrics']['by_state']['DONE']}/"
            f"{c['metrics']['total_items']} done" + (f", {c['metrics']['points']['completed']}/"
                                                     f"{c['metrics']['points']['committed']} points"
                                                     if c["metrics"].get("points") else "") for c in cols) + "."
        ctx.sprint = resolved[-1]
        cites = () if ctx.levels["calendar"] not in ("FULL", "FIELDS") else \
            tuple(c for s in resolved for c in self._cite(ctx, s.sprint_id))
        return SprintAnswer("COMPARISON", head, {"project": ctx.project_name, "comparison": cols, "delta": delta,
                                                 "data_source": self._source(), "access": dict(ctx.levels)},
                            cites, notes=tuple(notes))

    # -- risks -------------------------------------------------------------- #

    def _risks(self, ctx: _Ctx | None, pid: str, sprint: ADOSprint, items: list[ADOWorkItem],
               level: str) -> list[dict]:
        """Rule-based indicators computed over ALL sprint items in the backend; projected per level."""
        role_of = self._role_of(pid)
        by_id = {i.record_id: i for i in items}
        gov = {a.reference_id for a in self._repo.manifest(pid).governance}
        fired: dict[str, list[ADOWorkItem]] = {}
        blocked = [i for i in items if i.state_category == "BLOCKED"]
        if blocked:
            fired["ACTIVE_BLOCKERS"] = blocked
        cross = [i for i in blocked for p in i.predecessor_ids
                 if p in by_id and by_id[p].state_category != "DONE"
                 and role_of.get(by_id[p].assignee_id or "") != role_of.get(i.assignee_id or "")]
        if cross:
            fired["CROSS_ROLE_DEPENDENCY"] = cross
        appr = [i for i in blocked if set(i.related_ids) & gov]
        if appr:
            fired["OUTSTANDING_APPROVAL_DEPENDENCY"] = appr
        today = self._clock().date()
        if sprint.timeframe == "current":
            left = working_days_left(today, date.fromisoformat(sprint.end_date))
            open_items = [i for i in items if i.state_category not in ("DONE", "REMOVED")]
            if left <= NEAR_END_WORKING_DAYS and open_items:
                fired["INCOMPLETE_NEAR_SPRINT_END"] = open_items
        in_scope = {i.record_id for i in items}
        unest = [i for i in items if i.story_points is None and not (i.parent_id and i.parent_id in in_scope)
                 and i.state_category != "REMOVED"]
        if unest:
            fired["MISSING_ESTIMATES"] = unest
        unknown = [i for i in items if i.state_category == "UNKNOWN"]
        if unknown:
            fired["UNKNOWN_STATES"] = unknown
        # Projection: indicators derived from owner roles or governance links are not shown to
        # allow-list (FIELDS) roles; approval links are not shown to aggregate-only roles.
        hidden = {"FIELDS": {"CROSS_ROLE_DEPENDENCY", "OUTSTANDING_APPROVAL_DEPENDENCY"},
                  "AGGREGATE": {"OUTSTANDING_APPROVAL_DEPENDENCY"}, "NONE": set(RISK_RULES)}.get(level, set())
        out = []
        for rid, its in fired.items():
            if rid in hidden:
                continue
            kind, rule = RISK_RULES[rid]
            row = {"id": rid, "kind": kind, "rule": rule, "count": len(its)}
            if ctx is not None and level == "FULL" and ctx.levels["items"] == "FULL":
                row["evidence"] = [f"#{i.ado_id}" for i in its if self._view(ctx, i).view is View.FULL]
            out.append(row)
        return out


def _dedupe(cites) -> tuple[Citation, ...]:
    seen, out = set(), []
    for c in cites:
        if c.record_id not in seen:
            seen.add(c.record_id)
            out.append(c)
    return tuple(out)
