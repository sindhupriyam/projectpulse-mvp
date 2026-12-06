"""Deterministic sprint analytics: metrics, dependency graph and risk rules (Phase 5).

Pure functions over adapter DTOs. No access control, no retrieval, no LLM:
the caller (``services/sprint.py``) decides which items a persona may see and
passes only those, or passes all items when only aggregate numbers leave the
backend.

Metric definitions (also in docs/mvp_spec.md §15):

* **Scope**: the work items whose iteration is the sprint. Items whose state
  is ``Removed`` are excluded from every metric and counted in
  ``removed_excluded``.
* **State category**: ``normalise_state`` maps raw ADO states to TO_DO,
  IN_PROGRESS, BLOCKED, DONE or UNKNOWN. Unknown states are counted, never
  guessed.
* ``total_items``: the in-scope items.
* ``item_completion_pct``: DONE items / total_items x 100, one decimal. It is
  None when there are no items.
* **Estimation units**: in-scope items whose parent is NOT also in scope. A
  child task's estimate is part of its parent's estimate, so when the parent
  is in the sprint the child's points are excluded from totals
  (``child_estimates_excluded``). This prevents double counting. Children of
  parents outside the sprint count as units.
* ``committed_points``: the sum of estimates of estimated units in the
  sprint's CURRENT scope. The synthetic data has no sprint-start snapshot, so
  this is not the original commitment.
* ``completed_points``: estimated units in DONE. ``remaining_points`` =
  committed - completed.
* ``points_by_state``: estimated units per state category.
* ``point_completion_pct``: completed / committed x 100. It is None when
  nothing is estimated.
* ``unestimated_units``: units with no estimate. They are NOT zero effort, so
  ``estimates_complete`` is False and point figures cover estimated units
  only.
* ``blocked_items``: items in BLOCKED.
* ``type_distribution``: in-scope items per work-item type.
* ``cross_role_dependencies``: dependency links inside the scope whose
  predecessor and successor owners hold different project roles.

Not computed, because the data cannot support it: velocity (no historical
commitment snapshots), burndown (no daily state history) and delivery
forecasts.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from projectpulse.integrations.ado.client import CATEGORIES, ADOWorkItem

MAX_DEPTH = 5          # dependency traversal hops
MAX_NODES = 25         # nodes returned by one traversal
NEAR_END_WORKING_DAYS = 2


@dataclass(frozen=True)
class SprintMetrics:
    total_items: int
    by_state: dict[str, int]
    removed_excluded: int
    item_completion_pct: float | None
    type_distribution: dict[str, int]
    blocked_items: int
    estimation_units: int
    estimated_units: int
    unestimated_units: tuple[str, ...]
    estimates_complete: bool
    committed_points: int
    completed_points: int
    remaining_points: int
    points_by_state: dict[str, int]
    point_completion_pct: float | None
    child_estimates_excluded: dict[str, int]
    cross_role_dependencies: int

    def as_dict(self, *, points: bool = True, ids: bool = True) -> dict:
        d = {"total_items": self.total_items, "by_state": dict(self.by_state),
             "removed_excluded": self.removed_excluded, "item_completion_pct": self.item_completion_pct,
             "type_distribution": dict(self.type_distribution), "blocked_items": self.blocked_items,
             "cross_role_dependencies": self.cross_role_dependencies}
        if points:
            d["points"] = {
                "estimation_units": self.estimation_units, "estimated_units": self.estimated_units,
                "unestimated_units": len(self.unestimated_units),
                "estimates_complete": self.estimates_complete,
                "committed": self.committed_points, "completed": self.completed_points,
                "remaining": self.remaining_points, "by_state": dict(self.points_by_state),
                "point_completion_pct": self.point_completion_pct,
                "child_estimates_excluded": dict(self.child_estimates_excluded),
                "committed_basis": "current sprint scope (no sprint-start snapshot in the data)",
            }
            if ids:
                d["points"]["unestimated_ids"] = list(self.unestimated_units)
        return d


def _pct(n: int, d: int) -> float | None:
    return round(100.0 * n / d, 1) if d else None


def compute_metrics(items: list[ADOWorkItem], role_of: dict[str, str] | None = None) -> SprintMetrics:
    scope = [i for i in items if i.state_category != "REMOVED"]
    removed = len(items) - len(scope)
    by_state = {c: 0 for c in CATEGORIES}
    for i in scope:
        by_state[i.state_category] = by_state.get(i.state_category, 0) + 1
    in_scope = {i.record_id for i in scope}
    units = [i for i in scope if not (i.parent_id and i.parent_id in in_scope)]
    children = [i for i in scope if i.parent_id and i.parent_id in in_scope]
    estimated = [u for u in units if u.story_points is not None]
    unestimated = tuple(sorted(u.record_id for u in units if u.story_points is None))
    pts_state = {c: 0 for c in CATEGORIES}
    for u in estimated:
        pts_state[u.state_category] = pts_state.get(u.state_category, 0) + u.story_points
    committed = sum(u.story_points for u in estimated)
    completed = pts_state.get("DONE", 0)
    cross = 0
    if role_of:
        for i in scope:
            for p in i.predecessor_ids:
                pred = next((x for x in scope if x.record_id == p), None)
                if pred and role_of.get(pred.assignee_id or "") and \
                        role_of.get(pred.assignee_id or "") != role_of.get(i.assignee_id or ""):
                    cross += 1
    return SprintMetrics(
        total_items=len(scope), by_state=by_state, removed_excluded=removed,
        item_completion_pct=_pct(by_state["DONE"], len(scope)),
        type_distribution=dict(sorted(Counter(i.type for i in scope).items())),
        blocked_items=by_state["BLOCKED"], estimation_units=len(units), estimated_units=len(estimated),
        unestimated_units=unestimated, estimates_complete=not unestimated,
        committed_points=committed, completed_points=completed, remaining_points=committed - completed,
        points_by_state=pts_state, point_completion_pct=_pct(completed, committed),
        child_estimates_excluded={"items": len(children),
                                  "points": sum(c.story_points or 0 for c in children)},
        cross_role_dependencies=cross)


# --------------------------------------------------------------------------- #
# Dependency graph
# --------------------------------------------------------------------------- #

@dataclass
class DependencyGraph:
    """Directed graph: predecessor -> successor ("successor depends on predecessor").

    Traversal is iterative and bounded (``MAX_DEPTH``, ``MAX_NODES``) and visits
    each node once, so cycles cannot cause infinite loops."""

    edges: list[tuple[str, str]]
    _succ: dict[str, list[str]] = field(default_factory=dict, init=False)
    _pred: dict[str, list[str]] = field(default_factory=dict, init=False)

    def __post_init__(self):
        for p, s in sorted(set(self.edges)):
            if p == s:
                continue                    # self-dependency: ignored
            self._succ.setdefault(p, []).append(s)
            self._pred.setdefault(s, []).append(p)

    def direct_predecessors(self, node: str) -> list[str]:
        return list(self._pred.get(node, []))

    def direct_successors(self, node: str) -> list[str]:
        return list(self._succ.get(node, []))

    def _walk(self, start: str, nxt: dict[str, list[str]], max_depth: int, max_nodes: int) -> list[tuple[str, int]]:
        seen, out, frontier = {start}, [], [start]
        for depth in range(1, max(0, min(max_depth, MAX_DEPTH)) + 1):
            new = []
            for n in frontier:
                for m in nxt.get(n, []):
                    if m in seen:
                        continue
                    seen.add(m)
                    out.append((m, depth))
                    new.append(m)
                    if len(out) >= min(max_nodes, MAX_NODES):
                        return out
            frontier = new
            if not frontier:
                break
        return out

    def upstream(self, node: str, max_depth: int = MAX_DEPTH, max_nodes: int = MAX_NODES) -> list[tuple[str, int]]:
        """Transitive predecessors as (node, hops), nearest first."""
        return self._walk(node, self._pred, max_depth, max_nodes)

    def downstream(self, node: str, max_depth: int = MAX_DEPTH, max_nodes: int = MAX_NODES) -> list[tuple[str, int]]:
        """Transitive successors (work impacted if ``node`` slips), nearest first."""
        return self._walk(node, self._succ, max_depth, max_nodes)

    def in_cycle(self, node: str) -> bool:
        return any(m == node for s in self._succ.get(node, [])
                   for m, _ in self._walk(s, self._succ, MAX_DEPTH, MAX_NODES))

    def cycles(self) -> list[tuple[str, ...]]:
        """Distinct dependency cycles (each as a sorted tuple of members), bounded."""
        found = set()
        for start in sorted(self._succ):
            stack = [(start, (start,))]
            while stack:
                n, path = stack.pop()
                if len(path) > MAX_DEPTH + 1:
                    continue
                for m in self._succ.get(n, []):
                    if m == start:
                        found.add(tuple(sorted(path)))
                    elif m not in path:
                        stack.append((m, path + (m,)))
        return sorted(found)


# --------------------------------------------------------------------------- #
# Risk rules (transparent heuristics; never probabilities or predictions)
# --------------------------------------------------------------------------- #

RISK_RULES = {
    "ACTIVE_BLOCKERS": ("OBSERVED_FACT", "At least one in-scope item is in the Blocked state."),
    "CROSS_ROLE_DEPENDENCY": ("OBSERVED_FACT",
                              "A blocked item depends on an unfinished item owned by a different project role."),
    "OUTSTANDING_APPROVAL_DEPENDENCY": ("OBSERVED_FACT",
                                        "A blocked item is linked to a governance reference that has a "
                                        "designated approver (manifest governance), so it waits on an approval."),
    "INCOMPLETE_NEAR_SPRINT_END": ("HEURISTIC_WARNING",
                                   f"The current sprint ends within {NEAR_END_WORKING_DAYS} working days and "
                                   "items are not Done."),
    "MISSING_ESTIMATES": ("HEURISTIC_WARNING",
                          "At least one estimation unit has no story points, so point figures are incomplete."),
    "UNKNOWN_STATES": ("HEURISTIC_WARNING", "At least one item has a state ProjectPulse cannot classify."),
}


def working_days_left(today: date, end: date) -> int:
    """Mon-Fri days from ``today`` to ``end`` inclusive (0 when the sprint has ended)."""
    n, d = 0, today
    while d <= end:
        if d.weekday() < 5:
            n += 1
        d += timedelta(days=1)
    return n
