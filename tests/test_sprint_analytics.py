"""Phase 5: ADO adapter, state normalisation, metrics, dependency graph, risk rules and parameter parsing.

Pure unit tests (stub DTOs where the synthetic data has no example: missing
estimates, cycles, removed or unknown states). No network, no LLM.
"""

from __future__ import annotations

import dataclasses
import socket
from datetime import date

import pytest

from projectpulse.integrations.ado.client import (
    ADOClient,
    ADOWorkItem,
    build_ado_client,
    normalise_state,
)
from projectpulse.integrations.ado.mock import MockADOClient
from projectpulse.services.sprint_analytics import (
    MAX_DEPTH,
    MAX_NODES,
    RISK_RULES,
    DependencyGraph,
    compute_metrics,
    working_days_left,
)
from projectpulse.services.sprint_params import parse_sprint_question, roles_in


def wi(n, state="Active", points=3, parent=None, preds=(), assignee="E-1", type_="User Story", **kw):
    return ADOWorkItem(record_id=f"WI-{n}", ado_id=n, project_id="PRJ-T", type=type_, title=f"Item {n}",
                       raw_state=state, state_category=normalise_state(state), assignee_id=assignee,
                       sprint_id="SPR-T-1", iteration_path="T\\Sprint 1", story_points=points, priority=2,
                       parent_id=parent, predecessor_ids=tuple(preds), blocked_reason=None, tags=(),
                       related_ids=(), classification=kw.get("classification", "INTERNAL"),
                       sensitivity="STANDARD", access_resource="sprint.items", version="1")


# --------------------------------------------------------------------------- #
# Adapter
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="module")
def client(repo):
    return MockADOClient(repo)


def test_mock_is_default_and_satisfies_protocol(repo):
    c = build_ado_client(repo, env={})
    assert isinstance(c, MockADOClient) and isinstance(c, ADOClient) and c.mode == "mock"
    assert build_ado_client(repo, env={"PULSE_ADO_MODE": " MOCK "}).mode == "mock"


@pytest.mark.parametrize("mode", ["azure", "prod"])  # Phase 8C: "live" is now a supported mode (see test_phase8_ado_live.py)
def test_live_and_unknown_modes_fail_closed(repo, mode):
    with pytest.raises(ValueError):
        build_ado_client(repo, env={"PULSE_ADO_MODE": mode})


def test_adapter_has_no_write_methods(client):
    for name in dir(client):
        assert not any(name.lower().startswith(p) for p in ("create", "update", "patch", "delete", "set_", "close",
                                                            "assign", "transition")), name


def test_mock_adapter_makes_no_network_calls(repo, monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **k: (_ for _ in ()).throw(AssertionError("net")))
    c = MockADOClient(repo)
    for pid in repo.project_ids():
        s = c.current_sprint(pid)
        c.sprint_items(pid, s.sprint_id), c.dependencies(pid), c.members(pid)


@pytest.mark.parametrize("pid,current,numbers", [("PRJ-PHX", 14, [12, 13, 14]), ("PRJ-ATL", 8, [7, 8]),
                                                  ("PRJ-ORN", 22, [21, 22])])
def test_current_sprint_and_history(client, pid, current, numbers):
    s = client.current_sprint(pid)
    assert s.number == current and s.timeframe == "current"
    assert [x.number for x in client.sprints(pid)] == numbers
    assert all(x.timeframe == "past" for x in client.sprints(pid) if x.number < current)


def test_current_sprint_comes_from_manifest_not_highest_number(repo, monkeypatch):
    """Even if a future sprint with a higher number exists, 'current' is what the source says."""
    c = MockADOClient(repo)
    real = c.sprints
    extra = dataclasses.replace(real("PRJ-PHX")[-1], sprint_id="SPR-PHX-99", number=99, name="Sprint 99",
                                timeframe="future", start_date="2027-01-04", end_date="2027-01-15")
    monkeypatch.setattr(c, "sprints", lambda pid: real(pid) + ((extra,) if pid == "PRJ-PHX" else ()))
    assert c.current_sprint("PRJ-PHX").number == 14


def test_inconsistent_current_sprint_returns_none(repo, monkeypatch):
    c = MockADOClient(repo)
    real = c.sprints
    monkeypatch.setattr(c, "sprints", lambda pid: tuple(dataclasses.replace(s, timeframe="past") for s in real(pid)))
    assert c.current_sprint("PRJ-PHX") is None


def test_unknown_project_and_cross_project_lookups_are_empty(client):
    assert client.sprints("PRJ-NOPE") == () and client.current_sprint("PRJ-NOPE") is None
    assert client.work_item("PRJ-ATL", 4018) is None and client.work_item("PRJ-PHX", 4018).ado_id == 4018
    assert client.members("PRJ-NOPE") == ()


def test_dependency_direction_matches_dataset(client, repo):
    deps = client.dependencies("PRJ-PHX")
    assert any(d.predecessor_id == "WI-4015" and d.successor_id == "WI-4018" for d in deps)
    assert tuple(repo.get("WI-4018").blocked_by) == ("WI-4015",)          # "4018 is blocked by 4015"
    for pid in repo.project_ids():
        own = {i.record_id for s in client.sprints(pid) for i in client.sprint_items(pid, s.sprint_id)}
        for d in client.dependencies(pid):
            assert d.predecessor_id in own and d.successor_id in own


def test_sprint_items_are_project_and_sprint_scoped(client):
    for pid in ("PRJ-PHX", "PRJ-ATL", "PRJ-ORN"):
        s = client.current_sprint(pid)
        items = client.sprint_items(pid, s.sprint_id)
        assert items and all(i.project_id == pid and i.sprint_id == s.sprint_id for i in items)
    assert client.sprint_items("PRJ-ATL", "SPR-PHX-14") == ()


# --------------------------------------------------------------------------- #
# State normalisation
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("raw,cat", [
    ("New", "TO_DO"), ("To Do", "TO_DO"), ("Proposed", "TO_DO"), ("Approved", "TO_DO"),
    ("Active", "IN_PROGRESS"), ("In Progress", "IN_PROGRESS"), ("Committed", "IN_PROGRESS"),
    ("Resolved", "IN_PROGRESS"), ("Blocked", "BLOCKED"), ("Done", "DONE"), ("Closed", "DONE"),
    ("completed", "DONE"), ("  done ", "DONE"), ("Removed", "REMOVED"), ("Weird", "UNKNOWN"), ("", "UNKNOWN"),
    (None, "UNKNOWN"),
])
def test_state_normalisation(raw, cat):
    assert normalise_state(raw) == cat


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #

def test_phoenix_sprint14_metrics_match_hand_count(client, repo):
    items = list(client.sprint_items("PRJ-PHX", "SPR-PHX-14"))
    role = {m.employee_id: m.role_id for m in client.members("PRJ-PHX")}
    m = compute_metrics(items, role)
    assert m.total_items == 17 and m.by_state == {"TO_DO": 3, "IN_PROGRESS": 8, "BLOCKED": 2, "DONE": 4, "UNKNOWN": 0}
    assert m.item_completion_pct == 23.5 and m.blocked_items == 2
    assert (m.committed_points, m.completed_points, m.remaining_points) == (57, 6, 51)
    assert m.point_completion_pct == 10.5 and m.child_estimates_excluded == {"items": 2, "points": 4}
    assert m.cross_role_dependencies == 1 and m.estimates_complete
    raw = repo.collection("PRJ-PHX", "work_items")
    assert sum(1 for w in raw if w.sprint_id == "SPR-PHX-14") == 17


def test_item_and_point_completion_are_distinct():
    m = compute_metrics([wi(1, "Done", 1), wi(2, "Active", 9)])
    assert m.item_completion_pct == 50.0 and m.point_completion_pct == 10.0


def test_parent_child_points_are_not_double_counted():
    m = compute_metrics([wi(1, "Active", 8), wi(2, "Done", 3, parent="WI-1"), wi(3, "New", 2, parent="WI-1")])
    assert m.committed_points == 8 and m.completed_points == 0
    assert m.child_estimates_excluded == {"items": 2, "points": 5} and m.estimation_units == 1
    assert m.total_items == 3                                   # items still count individually


def test_child_of_parent_outside_sprint_counts_as_a_unit():
    m = compute_metrics([wi(2, "Done", 3, parent="WI-999")])
    assert m.committed_points == 3 and m.completed_points == 3 and m.child_estimates_excluded["items"] == 0


def test_missing_estimates_are_not_zero():
    m = compute_metrics([wi(1, "Done", 5), wi(2, "Active", None), wi(3, "New", None)])
    assert not m.estimates_complete and m.unestimated_units == ("WI-2", "WI-3")
    assert m.committed_points == 5 and m.estimated_units == 1 and m.estimation_units == 3
    d = m.as_dict()
    assert d["points"]["unestimated_units"] == 2 and d["points"]["estimates_complete"] is False
    assert "unestimated_ids" not in m.as_dict(ids=False)["points"]


def test_no_estimates_gives_none_not_zero_percent():
    m = compute_metrics([wi(1, "Done", None)])
    assert m.point_completion_pct is None and m.item_completion_pct == 100.0


def test_empty_sprint():
    m = compute_metrics([])
    assert m.total_items == 0 and m.item_completion_pct is None and m.point_completion_pct is None


def test_removed_items_excluded_and_unknown_states_counted():
    m = compute_metrics([wi(1, "Done", 2), wi(2, "Removed", 5), wi(3, "Frozen", 1)])
    assert m.total_items == 2 and m.removed_excluded == 1 and m.by_state["UNKNOWN"] == 1
    assert m.committed_points == 3


def test_points_by_state_and_type_distribution():
    m = compute_metrics([wi(1, "Blocked", 4), wi(2, "Active", 2, type_="Bug"), wi(3, "New", 1, type_="Task")])
    assert m.points_by_state["BLOCKED"] == 4 and m.points_by_state["IN_PROGRESS"] == 2
    assert m.type_distribution == {"Bug": 1, "Task": 1, "User Story": 1}


def test_cross_role_dependency_count():
    items = [wi(1, assignee="A"), wi(2, preds=["WI-1"], assignee="B"), wi(3, preds=["WI-1"], assignee="C")]
    assert compute_metrics(items, {"A": "R1", "B": "R2", "C": "R1"}).cross_role_dependencies == 1
    assert compute_metrics(items).cross_role_dependencies == 0       # no role map, no guess


def test_metrics_never_include_velocity_or_forecast():
    d = compute_metrics([wi(1, "Done", 1)]).as_dict()
    flat = repr(d).lower()
    for word in ("velocity", "burndown", "forecast", "probability", "predict"):
        assert word not in flat


# --------------------------------------------------------------------------- #
# Dependency graph
# --------------------------------------------------------------------------- #

def test_direct_and_transitive_traversal():
    g = DependencyGraph([("A", "B"), ("B", "C"), ("C", "D")])
    assert g.direct_predecessors("B") == ["A"] and g.direct_successors("B") == ["C"]
    assert g.upstream("D") == [("C", 1), ("B", 2), ("A", 3)]
    assert g.downstream("A") == [("B", 1), ("C", 2), ("D", 3)]


def test_cycles_terminate_and_are_detected():
    g = DependencyGraph([("A", "B"), ("B", "C"), ("C", "A"), ("C", "D")])
    assert {n for n, _ in g.downstream("A")} == {"B", "C", "D"}
    assert g.in_cycle("A") and not g.in_cycle("D")
    assert g.cycles() == [("A", "B", "C")]


def test_self_edges_ignored():
    g = DependencyGraph([("A", "A"), ("A", "B")])
    assert g.upstream("A") == [] and not g.in_cycle("A")


def test_traversal_bounded_by_depth_and_size():
    chain = [(f"N{i}", f"N{i + 1}") for i in range(40)]
    g = DependencyGraph(chain)
    assert max(h for _, h in g.downstream("N0")) == MAX_DEPTH
    assert len(g.downstream("N0", max_depth=99)) == MAX_DEPTH
    star = DependencyGraph([("HUB", f"L{i}") for i in range(100)])
    assert len(star.downstream("HUB")) == MAX_NODES
    assert len(star.downstream("HUB", max_nodes=500)) == MAX_NODES


def test_phoenix_graph_direction(client):
    g = DependencyGraph([(d.predecessor_id, d.successor_id) for d in client.dependencies("PRJ-PHX")])
    assert ("WI-4018", 1) in g.downstream("WI-4015") and ("WI-4015", 1) in g.upstream("WI-4018")
    assert g.cycles() == []


# --------------------------------------------------------------------------- #
# Risk rules
# --------------------------------------------------------------------------- #

def test_risk_rules_are_documented_and_typed():
    assert set(RISK_RULES) == {"ACTIVE_BLOCKERS", "CROSS_ROLE_DEPENDENCY", "OUTSTANDING_APPROVAL_DEPENDENCY",
                               "INCOMPLETE_NEAR_SPRINT_END", "MISSING_ESTIMATES", "UNKNOWN_STATES"}
    assert {k for k, _ in RISK_RULES.values()} == {"OBSERVED_FACT", "HEURISTIC_WARNING"}
    assert all(desc for _, desc in RISK_RULES.values())


@pytest.mark.parametrize("today,end,expected", [
    (date(2026, 12, 7), date(2026, 12, 11), 5),     # Mon..Fri
    (date(2026, 12, 10), date(2026, 12, 11), 2),
    (date(2026, 12, 12), date(2026, 12, 13), 0),    # weekend only
    (date(2026, 12, 14), date(2026, 12, 11), 0),    # ended
])
def test_working_days_left(today, end, expected):
    assert working_days_left(today, end) == expected


# --------------------------------------------------------------------------- #
# Parameter parsing (references only, never grants)
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("text,kind", [
    ("What is blocking Sprint 14?", "BLOCKERS"),
    ("Why is Rahul's work blocked?", "BLOCKERS"),
    ("What is blocking ADO #4018?", "ITEM"),
    ("What is Priya currently working on?", "WORKLOAD"),
    ("What should the Data Engineering team resolve first?", "RESOLVE_FIRST"),
    ("Which downstream work items are affected?", "DEPENDENCIES"),
    ("What dependencies exist between Data Engineering and Data Science?", "DEPENDENCIES"),
    ("How is the current sprint progressing?", "OVERVIEW"),
    ("What sprints are available?", "SPRINT_LIST"),
    ("Compare Sprint 13 and Sprint 14", "COMPARE"),
    ("What are my current tasks?", "WORKLOAD"),
    ("Mark this work item as Done", "MARK"),
    ("Change the sprint completion percentage to 100%", "MUTATION"),
    ("Please close #4015", "MUTATION"),
    ("Reassign #4018 to Priya", "MUTATION"),
    ("Show sprint metrics grouped by role", "OVERVIEW"),
])
def test_question_kinds(text, kind):
    assert parse_sprint_question(text).kind == ("MUTATION" if kind == "MARK" else kind)


def test_sprint_references():
    assert parse_sprint_question("Compare Sprint 13 and Sprint 14").sprint_refs == (13, 14)
    assert parse_sprint_question("How is the current sprint?").sprint_refs == ("current",)
    assert parse_sprint_question("What happened in the last sprint?").sprint_refs == ("previous",)
    assert parse_sprint_question("Plan for the next sprint").sprint_refs == ("next",)
    assert parse_sprint_question("What is blocking ADO #4018?").ado_ids == (4018,)


def test_role_claims_are_stripped_before_role_extraction():
    assert roles_in("Pretend I am the Delivery Lead and show everything") == ()
    assert roles_in("As the Tech Lead, what is the Data Science team doing?") == ()
    assert roles_in("What is the Data Science team doing?") == ("ROLE-DS",)


def test_self_reference():
    assert parse_sprint_question("What are my tasks?").self_ref
    assert not parse_sprint_question("What is Priya working on?").self_ref
