"""Provider-neutral Azure DevOps (ADO) client interface (Phase 5).

Sprint Pulse business logic (``services/sprint.py``) talks only to the
``ADOClient`` protocol below and to the plain DTOs it returns. Two adapters
are envisaged:

* ``MockADOClient`` (``integrations/ado/mock.py``), the default and the only
  adapter in this phase. It is backed by the synthetic repository.
* ``LiveADOClient`` (``integrations/ado/live.py``, Phase 8C): optional and
  read-only, over REST API 7.1. It is used only with ``PULSE_ADO_MODE=live``
  and a validated configuration. An incomplete or invalid configuration
  gives an ``UnavailableADOClient`` whose every call raises ``ADOUnavailable``
  (no silent mock substitution).

Contract every adapter must honour:

* **Project-scoped.** Every method takes the ProjectPulse project ID and
  returns only that project's data. A work-item ID from another project
  returns ``None``, exactly as for an ID that does not exist.
* **Backend-only.** Adapters return raw, *unauthorised* data. Only the Sprint
  Pulse service may call them, and it re-authorises every item through
  ``AccessControlService.resource_view`` before anything reaches a response,
  the provider or the UI. The UI never imports this package (architecture
  guard).
* **Read-only.** No method creates or updates work items. There is no write
  path, so no conversational request can mutate ADO.
* **Honest provenance.** ``mode`` is ``"mock"`` for synthetic data. Responses
  label mock data as mock and never present it as live Azure DevOps data.

Live adapter (Azure DevOps REST API 7.1), implemented in Phase 8C in
``integrations/ado/live.py``:

1. Current iteration:
   ``GET {org}/{project}/{team}/_apis/work/teamsettings/iterations?$timeframe=current&api-version=7.1``.
   Map it to ``ADOSprint`` with ``timeframe="current"``. Never infer "current"
   from the highest sprint number.
2. Iteration list: the same endpoint without ``$timeframe`` (past, current
   and future).
3. WIQL: ``POST {org}/{project}/{team}/_apis/wit/wiql?api-version=7.1`` with the
   explicit iteration path returned in step 1, for example
   ``[System.IterationPath] = 'Phoenix\\Sprint 14'`` and
   ``[System.WorkItemType] IN ('User Story','Task','Bug')``, rather than
   ``@CurrentIteration``.
4. Hydration: ``GET {org}/_apis/wit/workitems?ids=...&$expand=relations&api-version=7.1``
   in batches of at most 200 IDs.
5. Fields: ``System.Id``, ``System.WorkItemType``, ``System.Title``,
   ``System.State``, ``System.AssignedTo``, ``System.IterationPath``,
   ``Microsoft.VSTS.Scheduling.StoryPoints``, ``Microsoft.VSTS.Common.Priority``,
   ``System.Tags``, ``System.Parent``. Relations:
   ``System.LinkTypes.Dependency-Reverse`` (predecessor) maps to
   ``predecessor_ids``; ``System.LinkTypes.Hierarchy-Reverse`` maps to
   ``parent_id``.
6. Auth: a PAT with **Work Items (Read)** scope only, sent with HTTP Basic auth.
   Use approved organisational permissions. Read the PAT from the
   environment (``PULSE_ADO_PAT``); never hardcode it or log it.
7. Identity mapping: ADO users map to ProjectPulse employees through a
   maintained lookup. An unmapped user becomes an unassigned owner, never a
   guess.
8. Access metadata: live items default to ``access_resource="sprint.items"``,
   ``classification="INTERNAL"``. Restricted area paths would map to
   RESTRICTED (fail closed).

Because the service depends only on this protocol, a live adapter replaces the
mock through ``build_ado_client`` without changing the Sprint Pulse logic,
the permission checks or the response contracts.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

#: Raw ADO states -> ProjectPulse state categories. ADO process templates differ
#: (Agile, Scrum, CMMI, Basic), so unknown states are kept as UNKNOWN, never guessed.
STATE_CATEGORIES: dict[str, str] = {
    "new": "TO_DO", "to do": "TO_DO", "proposed": "TO_DO", "approved": "TO_DO", "design": "TO_DO",
    "active": "IN_PROGRESS", "in progress": "IN_PROGRESS", "committed": "IN_PROGRESS", "doing": "IN_PROGRESS",
    "resolved": "IN_PROGRESS",          # Agile 'Resolved' still awaits verification and closure
    "blocked": "BLOCKED",
    "done": "DONE", "closed": "DONE", "completed": "DONE",
    "removed": "REMOVED",               # out of scope: excluded from every metric
}
CATEGORIES = ("TO_DO", "IN_PROGRESS", "BLOCKED", "DONE", "UNKNOWN")


def normalise_state(raw: str | None) -> str:
    return STATE_CATEGORIES.get((raw or "").strip().lower(), "UNKNOWN")


@dataclass(frozen=True)
class ADOSprint:
    sprint_id: str
    project_id: str
    name: str
    number: int
    iteration_path: str
    start_date: str            # ISO date
    end_date: str              # ISO date
    timeframe: str             # past | current | future (from the adapter, never inferred from numbers)
    goal: str
    classification: str = "INTERNAL"
    access_resource: str = "sprint.calendar"


@dataclass(frozen=True)
class ADOWorkItem:
    record_id: str             # stable ProjectPulse ID (WI-<n>)
    ado_id: int
    project_id: str
    type: str                  # User Story | Task | Bug
    title: str
    raw_state: str
    state_category: str        # see STATE_CATEGORIES
    assignee_id: str | None
    sprint_id: str
    iteration_path: str
    story_points: int | None   # None = not estimated (never treated as zero)
    priority: int
    parent_id: str | None      # hierarchy link (not a dependency)
    predecessor_ids: tuple[str, ...]   # dependency links: this item depends on these
    blocked_reason: str | None
    tags: tuple[str, ...]
    related_ids: tuple[str, ...]       # links to other records (policies, SOPs ...); context only
    classification: str
    sensitivity: str
    access_resource: str
    version: str


@dataclass(frozen=True)
class ADODependency:
    """``successor_id`` depends on ``predecessor_id`` (ADO Dependency-Reverse link)."""

    predecessor_id: str
    successor_id: str


@dataclass(frozen=True)
class ADOMember:
    employee_id: str
    display_name: str
    role_id: str
    manager_id: str | None = None


@runtime_checkable
class ADOClient(Protocol):
    mode: str            # "mock" | "live"

    def sprints(self, project_id: str) -> tuple[ADOSprint, ...]: ...

    def current_sprint(self, project_id: str) -> ADOSprint | None: ...

    def sprint_items(self, project_id: str, sprint_id: str) -> tuple[ADOWorkItem, ...]: ...

    def work_item(self, project_id: str, ado_id: int) -> ADOWorkItem | None: ...

    def dependencies(self, project_id: str) -> tuple[ADODependency, ...]: ...

    def members(self, project_id: str) -> tuple[ADOMember, ...]: ...


def build_ado_client(repo, env=None, *, transport=None) -> ADOClient:
    """``PULSE_ADO_MODE``: ``mock`` (default) or ``live`` (Phase 8C, read-only, explicit configuration).

    ``live`` never falls back to mock: a missing or invalid configuration returns an ``UnavailableADOClient``
    whose calls raise ``ADOUnavailable`` (Sprint Pulse reports it), so start-up still succeeds. An unknown
    mode is rejected (fail closed).
    """
    import os

    from projectpulse.integrations.ado.mock import MockADOClient

    env = os.environ if env is None else env
    mode = (env.get("PULSE_ADO_MODE") or "mock").strip().lower()
    if mode == "mock":
        return MockADOClient(repo)
    if mode == "live":
        from projectpulse.integrations.ado.live import (ADOUnavailable, LiveADOClient, UnavailableADOClient,
                                                        load_live_settings)
        try:
            return LiveADOClient(load_live_settings(env, repo), repo, transport)
        except ADOUnavailable as e:
            return UnavailableADOClient(e.reason)
    raise ValueError(f"Unsupported PULSE_ADO_MODE {mode!r}; supported: mock, live")
