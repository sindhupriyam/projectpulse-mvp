"""Dedicated projections for aggregate-only and team-level access.

Aggregate permissions (``read_aggregate``) never return records. These
services compute counts and status distributions inside the backend and return
plain numbers. There are no record IDs, employee names, raw text or restricted
titles.

The Factory Lead portfolio path iterates only over projects where the persona
holds an explicit, provisioned membership, and checks
``portfolio.aggregate:read_aggregate`` on each one. It does not widen the
single-project retrieval boundary: retrieval is never involved.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from projectpulse.core.access_control import AccessControlService
from projectpulse.core.identity import Identity
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.models import Action, ReleaseStatus, WorkItem, WorkItemState

_AGG = frozenset({Action.READ_AGGREGATE, Action.READ_FULL})


@dataclass(frozen=True)
class BlockerView:
    """Blocked work in the current sprint at the level the persona may see."""

    level: str                       # FULL | SUMMARY | AGGREGATE
    sprint: str
    blocked_count: int
    items: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class ProjectAggregate:
    project_id: str
    project_name: str
    sections: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PortfolioAggregate:
    projects: tuple[ProjectAggregate, ...]


class ProjectionService:
    def __init__(self, repo: KnowledgeRepository, access: AccessControlService):
        self._repo = repo
        self._access = access

    def _current_items(self, project_id: str) -> tuple[str, list[WorkItem]]:
        sprint_id = self._repo.manifest(project_id).current_sprint_id
        sprint = self._repo.get(sprint_id)
        items = [w for w in self._repo.collection(project_id, "work_items") if w.sprint_id == sprint_id]
        return sprint.name, items

    # -- team-level blockers ---------------------------------------------- #

    def blockers(self, identity: Identity, project_id: str) -> BlockerView | None:
        acts = self._access.granted_actions(identity, project_id, "sprint.blockers")
        if not acts:
            return None
        sprint_name, items = self._current_items(project_id)
        blocked = [w for w in items if w.state is WorkItemState.BLOCKED]
        blocked.sort(key=lambda w: w.ado_id)
        names = {e.id: e.display_name for e in self._repo.employees.values()}
        if Action.READ_FULL in acts:
            rows = tuple({
                "ado_id": w.ado_id, "title": w.title, "state": w.state.value,
                "assignee": names.get(w.assignee_id), "blocked_by": [f"#{b.removeprefix('WI-')}" for b in w.blocked_by],
                "blocked_reason": w.blocked_reason, "record_id": w.id,
            } for w in blocked)
            return BlockerView("FULL", sprint_name, len(blocked), rows)
        if Action.READ_SUMMARY in acts:
            allowed = self._access.resource("sprint.blockers").summary_fields
            rows = []
            for w in blocked:
                row = {}
                for f in allowed:
                    v = getattr(w, f)
                    row[f] = [f"#{b.removeprefix('WI-')}" for b in v] if f == "blocked_by" else getattr(v, "value", v)
                rows.append(row)
            return BlockerView("SUMMARY", sprint_name, len(blocked), tuple(rows))
        if Action.READ_AGGREGATE in acts:
            return BlockerView("AGGREGATE", sprint_name, len(blocked))
        return None

    # -- aggregates --------------------------------------------------------- #

    def _may_aggregate(self, identity: Identity, project_id: str, resource: str) -> bool:
        return bool(self._access.granted_actions(identity, project_id, resource) & _AGG)

    def project_aggregate(self, identity: Identity, project_id: str) -> ProjectAggregate | None:
        if not self._access.membership(identity, project_id).allowed:
            return None
        m = self._repo.manifest(project_id)
        sections: dict[str, Any] = {}
        if self._may_aggregate(identity, project_id, "sprint.items"):
            sprint_name, items = self._current_items(project_id)
            sec: dict[str, Any] = {
                "sprint": sprint_name,
                "work_items": len(items),
                "by_state": dict(sorted(Counter(w.state.value for w in items).items())),
            }
            if self._may_aggregate(identity, project_id, "sprint.points"):
                # Estimation units only (Phase 5 rule): a child task's estimate is part of its parent's when the
                # parent is in the same sprint, so it is not added again. Unestimated items are not zero.
                ids = {w.id for w in items}
                units = [w for w in items if not (w.parent_id and w.parent_id in ids)]
                sec["points_total"] = sum(w.story_points for w in units if w.story_points is not None)
                sec["points_done"] = sum(w.story_points for w in units
                                         if w.story_points is not None and w.state is WorkItemState.DONE)
                sec["unestimated_items"] = sum(w.story_points is None for w in units)
            sections["sprint"] = sec
        if self._may_aggregate(identity, project_id, "risks"):
            open_items = [r for r in self._repo.collection(project_id, "risks_issues") if r.status.lower() != "closed"]
            sections["risks"] = {
                "open": len(open_items),
                "by_impact": dict(sorted(Counter(r.impact.value for r in open_items).items())),
            }
        if self._may_aggregate(identity, project_id, "incidents"):
            inc = self._repo.collection(project_id, "incidents")
            sections["incidents"] = {"total": len(inc), "by_severity": dict(sorted(Counter(i.severity for i in inc).items()))}
        if self._may_aggregate(identity, project_id, "releases"):
            rel = self._repo.collection(project_id, "releases")
            sections["releases"] = {
                "by_status": dict(sorted(Counter(r.status.value for r in rel).items())),
                "pending_approval": sum(r.status is ReleaseStatus.PENDING_APPROVAL for r in rel),
            }
        if Action.READ_AGGREGATE in self._access.granted_actions(identity, project_id, "onboarding.progress"):
            prog = self._repo.collection(project_id, "onboarding_progress")
            totals = {c.id: len(c.items) for c in self._repo.collection(project_id, "onboarding_checklists")}
            pct = [len(p.completed_item_ids) / totals[p.checklist_id] for p in prog if totals.get(p.checklist_id)]
            sections["onboarding"] = {"people_tracked": len(prog),
                                      "mean_completion_pct": round(100 * sum(pct) / len(pct)) if pct else None}
        if Action.READ_AGGREGATE in self._access.granted_actions(identity, project_id, "handover.quiz_results"):
            sections["readiness"] = {"available": False, "note": "Quiz results are produced from Phase 6."}
        if Action.READ_AGGREGATE in self._access.granted_actions(identity, project_id, "knowledge_gap"):
            sections["knowledge_gaps"] = {"available": False, "note": "Knowledge-gap workflow arrives in Phase 6."}
        if not sections:
            return None
        return ProjectAggregate(m.id, m.name, sections)

    def portfolio(self, identity: Identity) -> PortfolioAggregate | None:
        projects = []
        for pid in identity.authorised_project_ids:
            if not self._access.check(identity, pid, "portfolio.aggregate", Action.READ_AGGREGATE).allowed:
                continue
            agg = self.project_aggregate(identity, pid)
            if agg is not None:
                projects.append(agg)
        return PortfolioAggregate(tuple(projects)) if projects else None
