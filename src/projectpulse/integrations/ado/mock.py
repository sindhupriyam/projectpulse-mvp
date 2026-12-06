"""Mock Azure DevOps adapter backed by the synthetic repository (the default).

Returns DTOs for one project at a time. It performs no authorisation (it is
backend-only; see ``client.py``) and has no write methods.
"""

from __future__ import annotations

from projectpulse.integrations.ado.client import (
    ADODependency,
    ADOMember,
    ADOSprint,
    ADOWorkItem,
    normalise_state,
)
from projectpulse.models import Sprint, WorkItem


class MockADOClient:
    mode = "mock"

    def __init__(self, repo):
        self._repo = repo

    # -- sprints ------------------------------------------------------------ #

    def _sprint(self, s: Sprint) -> ADOSprint:
        return ADOSprint(s.id, s.project_id, s.name, s.number, s.iteration_path, s.start_date, s.end_date,
                         s.state.value.lower(), s.goal, s.classification.value, s.access.resource)

    def sprints(self, project_id: str) -> tuple[ADOSprint, ...]:
        if project_id not in self._repo.project_ids():
            return ()
        out = [self._sprint(s) for s in self._repo.collection(project_id, "sprints") if isinstance(s, Sprint)]
        return tuple(sorted(out, key=lambda s: (s.start_date, s.sprint_id)))

    def current_sprint(self, project_id: str) -> ADOSprint | None:
        """The sprint the project manifest marks as current (the mock stand-in for
        ``teamsettings/iterations?$timeframe=current``). It is cross-checked against the
        sprint's own state. Inconsistent data returns None instead of a guess."""
        if project_id not in self._repo.project_ids():
            return None
        sid = self._repo.manifest(project_id).current_sprint_id
        match = [s for s in self.sprints(project_id) if s.sprint_id == sid]
        if len(match) != 1 or match[0].timeframe != "current":
            return None
        return match[0]

    # -- work items ---------------------------------------------------------- #

    def _item(self, w: WorkItem) -> ADOWorkItem:
        sprint = self._repo.get(w.sprint_id)
        return ADOWorkItem(
            record_id=w.id, ado_id=w.ado_id, project_id=w.project_id, type=w.type.value, title=w.title,
            raw_state=w.state.value, state_category=normalise_state(w.state.value), assignee_id=w.assignee_id,
            sprint_id=w.sprint_id, iteration_path=getattr(sprint, "iteration_path", ""),
            story_points=w.story_points, priority=w.priority, parent_id=w.parent_id,
            predecessor_ids=tuple(w.blocked_by), blocked_reason=w.blocked_reason, tags=tuple(w.tags),
            related_ids=tuple(w.related_ids), classification=w.classification.value,
            sensitivity=w.sensitivity.value, access_resource=w.access.resource, version=w.version)

    def _items(self, project_id: str) -> list[WorkItem]:
        if project_id not in self._repo.project_ids():
            return []
        return [w for w in self._repo.collection(project_id, "work_items") if isinstance(w, WorkItem)]

    def sprint_items(self, project_id: str, sprint_id: str) -> tuple[ADOWorkItem, ...]:
        return tuple(sorted((self._item(w) for w in self._items(project_id) if w.sprint_id == sprint_id),
                            key=lambda i: i.ado_id))

    def work_item(self, project_id: str, ado_id: int) -> ADOWorkItem | None:
        for w in self._items(project_id):
            if w.ado_id == ado_id:
                return self._item(w)
        return None                        # unknown and other-project IDs look the same

    def dependencies(self, project_id: str) -> tuple[ADODependency, ...]:
        items = {w.id for w in self._items(project_id)}
        deps = {ADODependency(p, w.id) for w in self._items(project_id) for p in w.blocked_by
                if p in items}             # cross-project links are dropped at the adapter
        return tuple(sorted(deps, key=lambda d: (d.predecessor_id, d.successor_id)))

    def members(self, project_id: str) -> tuple[ADOMember, ...]:
        if project_id not in self._repo.project_ids():
            return ()
        emps = self._repo.employees
        return tuple(ADOMember(m.employee_id, emps[m.employee_id].display_name, m.role_id,
                               emps[m.employee_id].manager_id)
                     for m in self._repo.manifest(project_id).memberships if m.employee_id in emps)
