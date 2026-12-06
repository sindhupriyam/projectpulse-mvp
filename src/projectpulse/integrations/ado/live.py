"""Optional, read-only live Azure DevOps adapter (Phase 8C), Azure DevOps Services REST API 7.1.

OFF by default (``PULSE_ADO_MODE=mock``). It implements the same ``ADOClient`` protocol as the mock, so the
Sprint Pulse service, its metrics and its permission checks are unchanged. It never writes: every request is
a GET, except the WIQL query, which is a read-only POST (WIQL has no GET form for an ad-hoc query).

Requests (all ``api-version=7.1``; the base URL is fixed to ``https://dev.azure.com/{organization}``; nothing
in a URL comes from chat text):

1. Current iteration: ``GET {org}/{project}/{team}/_apis/work/teamsettings/iterations?$timeframe=current``.
   Exactly one iteration is required. None, or more than one, gives "current sprint could not be
   determined" (no guess and no "highest number" rule).
2. All iterations (sprint list): the same endpoint without ``$timeframe``.
3. WIQL: ``POST {org}/{project}/{team}/_apis/wit/wiql`` with the explicit iteration path from step 1 or 2
   (single quotes doubled), never ``@CurrentIteration``, for User Story, Task and Bug items only.
4. Hydration: ``GET {org}/{project}/_apis/wit/workitems?ids=..&$expand=relations&errorPolicy=Omit`` in batches
   of at most 200 IDs. ADO rejects ``fields`` together with ``$expand``, so the adapter projects an allow-list
   of fields (``FIELDS``) in memory and discards everything else immediately.

Authentication: a PAT from ``PULSE_ADO_PAT`` with the **Work Items (Read)** scope (``vso.work``), sent with HTTP
Basic authentication (empty user name). The PAT is never logged, displayed or included in an error.

Security notes (also in docs/mvp_spec.md §18):

* A service PAT is NOT delegated authorisation. ProjectPulse still decides, per persona, what each user may
  see (deny by default, project-scoped matrix); ADO permissions of the PAT owner are an upper bound only.
* The demo persona switcher never grants access to real data. Live mode is for an authorised sandbox only.
* Project and identity mappings are explicit, validated configuration. An ADO user with no mapping becomes an
  unassigned owner, never a guess. Cross-project and unreadable links are dropped (fail closed).
* Live and synthetic sprint data are never mixed, and a live failure never falls back to mock data silently:
  every call raises ``ADOUnavailable`` with a safe reason code, which Sprint Pulse reports as such.
"""

from __future__ import annotations

import base64
import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Mapping

from projectpulse.integrations.ado.client import (ADODependency, ADOMember, ADOSprint, ADOWorkItem,
                                                  normalise_state)
from projectpulse.llm.transport import (HttpTransport, TransportError, UrllibTransport, quote_segment,
                                         redact, retry_after_seconds)

API_VERSION = "7.1"
BASE_URL = "https://dev.azure.com"
BATCH_SIZE = 200                                  # ADO maximum for GET work items
ITEM_TYPES = ("User Story", "Task", "Bug")
FIELDS = ("System.Id", "System.WorkItemType", "System.Title", "System.State", "System.AssignedTo",
          "System.IterationPath", "System.TeamProject", "System.Parent", "System.Tags",
          "Microsoft.VSTS.Scheduling.StoryPoints", "Microsoft.VSTS.Common.Priority")
DEPENDENCY_PREDECESSOR = "System.LinkTypes.Dependency-Reverse"
HIERARCHY_PARENT = "System.LinkTypes.Hierarchy-Reverse"
RETRYABLE = {429, 500, 502, 503, 504}
BACKOFF_CAP_S = 5.0
CACHE_TTL_S = 30.0
#: Phase 9: live mode must be deliberately declared a synthetic or non-sensitive sandbox, because the simulated
#: persona switcher is not real authentication and must never front real corporate data.
SANDBOX_CONFIRMATION = "synthetic-or-non-sensitive-sandbox"
_ORG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,49}$")
_NAME = re.compile(r"^[^/\\?#%:*<>|\"'\x00-\x1f]{1,128}$")
_WI_URL = re.compile(r"/_apis/wit/workItems/(\d+)$", re.I)


class ADOUnavailable(Exception):
    """Live Azure DevOps could not be used. ``reason`` is a fixed, display-safe code."""

    REASONS = ("NOT_CONFIGURED", "SANDBOX_NOT_CONFIRMED", "INVALID_CONFIGURATION", "AUTH_FAILED", "NOT_FOUND", "RATE_LIMITED", "TIMEOUT",
               "NETWORK", "SERVICE_UNAVAILABLE", "BAD_REQUEST", "MALFORMED_RESPONSE", "PROJECT_NOT_MAPPED")

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class ProjectMapping:
    project: str                                   # ADO project name
    team: str                                      # ADO team name


@dataclass(frozen=True)
class LiveADOSettings:
    organization: str = field(repr=False)
    pat: str = field(repr=False)
    projects: Mapping[str, ProjectMapping] = field(default_factory=dict)      # ProjectPulse ID -> ADO
    identities: Mapping[str, str] = field(default_factory=dict, repr=False)   # ADO uniqueName -> employee
    timeout_s: float = 15.0
    max_retries: int = 1

    def status(self) -> dict:
        return {"mode": "live", "projects_mapped": sorted(self.projects), "identities_mapped": len(self.identities),
                "credentials_present": bool(self.pat)}


def _bounded(raw, default, lo, hi, cast):
    try:
        return max(lo, min(hi, cast(raw))) if raw not in (None, "") else default
    except (TypeError, ValueError):
        return default


def load_live_settings(env: Mapping[str, str], repo) -> LiveADOSettings:
    """Validated live configuration, or ``ADOUnavailable`` (NOT_CONFIGURED / INVALID_CONFIGURATION).

    ``PULSE_ADO_ORG``          organisation name (letters, digits, hyphens)
    ``PULSE_ADO_PAT``          Work Items (Read) PAT; never logged
    ``PULSE_ADO_PROJECT_MAP``  JSON ``{"PRJ-PHX": {"project": "...", "team": "..."}}``; known project IDs only
    ``PULSE_ADO_IDENTITY_MAP`` JSON ``{"user@example.invalid": "EMP-..."}``; known employees only (optional)
    ``PULSE_ADO_TIMEOUT_S`` (1-60, default 15), ``PULSE_ADO_MAX_RETRIES`` (0-3, default 1)
    ``PULSE_ADO_SANDBOX_CONFIRMATION`` must equal ``synthetic-or-non-sensitive-sandbox`` (Phase 9). Simulated
    personas are not authentication, so live mode is restricted to an approved sandbox; without the exact
    confirmation no request is made (SANDBOX_NOT_CONFIRMED).
    """
    org = (env.get("PULSE_ADO_ORG") or "").strip()
    pat = (env.get("PULSE_ADO_PAT") or "").strip()
    raw_map = (env.get("PULSE_ADO_PROJECT_MAP") or "").strip()
    if not org or not pat or not raw_map:
        raise ADOUnavailable("NOT_CONFIGURED")
    if (env.get("PULSE_ADO_SANDBOX_CONFIRMATION") or "").strip() != SANDBOX_CONFIRMATION:
        raise ADOUnavailable("SANDBOX_NOT_CONFIRMED")
    if not _ORG.match(org):
        raise ADOUnavailable("INVALID_CONFIGURATION")
    try:
        doc = json.loads(raw_map)
        ids = json.loads(env.get("PULSE_ADO_IDENTITY_MAP") or "{}")
    except ValueError:
        raise ADOUnavailable("INVALID_CONFIGURATION") from None
    if not isinstance(doc, dict) or not doc or not isinstance(ids, dict):
        raise ADOUnavailable("INVALID_CONFIGURATION")
    known = set(repo.project_ids())
    projects = {}
    for pid, m in doc.items():
        if pid not in known or not isinstance(m, dict):
            raise ADOUnavailable("INVALID_CONFIGURATION")
        project, team = str(m.get("project", "")).strip(), str(m.get("team", "")).strip()
        if not _NAME.match(project) or not _NAME.match(team):
            raise ADOUnavailable("INVALID_CONFIGURATION")
        projects[pid] = ProjectMapping(project, team)
    employees = set(repo.employees)
    identities = {}
    for user, emp in ids.items():
        if not isinstance(user, str) or emp not in employees:
            raise ADOUnavailable("INVALID_CONFIGURATION")
        identities[user.strip().lower()] = emp
    return LiveADOSettings(org, pat, projects, identities,
                           _bounded(env.get("PULSE_ADO_TIMEOUT_S"), 15.0, 1.0, 60.0, float),
                           _bounded(env.get("PULSE_ADO_MAX_RETRIES"), 1, 0, 3, int))


def _status_error(status: int) -> ADOUnavailable:
    if status in (401, 403):
        return ADOUnavailable("AUTH_FAILED")       # includes the HTML sign-in redirect for a bad PAT (203)
    if status == 404:
        return ADOUnavailable("NOT_FOUND")
    if status == 429:
        return ADOUnavailable("RATE_LIMITED")
    if status >= 500:
        return ADOUnavailable("SERVICE_UNAVAILABLE")
    return ADOUnavailable("BAD_REQUEST")


def wiql_literal(value: str) -> str:
    """A WIQL string literal: single quotes doubled, control characters refused."""
    if any(ord(c) < 32 for c in value):
        raise ADOUnavailable("MALFORMED_RESPONSE")
    return "'" + value.replace("'", "''") + "'"


def _sprint_number(name: str) -> int:
    m = re.search(r"(\d+)\s*$", name or "")
    return int(m.group(1)) if m else 0


class LiveADOClient:
    """``ADOClient`` over the Azure DevOps REST API 7.1. Read-only; members come from ProjectPulse fixtures."""

    mode = "live"

    def __init__(self, settings: LiveADOSettings, repo, transport: HttpTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self._s = settings
        self._repo = repo
        self._transport = transport or UrllibTransport()
        self._sleep = sleep
        self._clock = clock
        self._cache: dict[str, tuple[float, object]] = {}
        self.requests = 0                                     # observable for tests
        self.retrieved_at: str | None = None                  # ISO time of the last successful response

    # ------------------------------------------------------------------ #
    # HTTP
    # ------------------------------------------------------------------ #

    def _headers(self) -> dict:
        token = base64.b64encode(f":{self._s.pat}".encode()).decode()
        return {"Authorization": f"Basic {token}", "Accept": "application/json"}

    def _call(self, method: str, url: str, body: dict | None = None):
        key = method + " " + url + " " + (json.dumps(body, sort_keys=True) if body else "")
        hit = self._cache.get(key)
        if hit and self._clock() - hit[0] < CACHE_TTL_S:
            return hit[1]
        data = json.dumps(body).encode() if body is not None else None
        headers = self._headers()
        if data is not None:
            headers["Content-Type"] = "application/json"
        last = None
        for attempt in range(self._s.max_retries + 1):
            self.requests += 1
            try:
                resp = self._transport.request(method, url, headers, data, self._s.timeout_s)
            except TransportError as e:
                last = ADOUnavailable(e.kind)
                self._backoff(attempt, None)
                continue
            if resp.status in RETRYABLE:
                last = _status_error(resp.status)
                self._backoff(attempt, retry_after_seconds(resp.headers, BACKOFF_CAP_S))
                continue
            if resp.status == 203 or resp.status != 200:          # 203: sign-in page for a bad PAT
                raise _status_error(401 if resp.status == 203 else resp.status)
            try:
                doc = resp.json()
            except (ValueError, UnicodeDecodeError):
                raise ADOUnavailable("MALFORMED_RESPONSE") from None
            if not isinstance(doc, dict):
                raise ADOUnavailable("MALFORMED_RESPONSE")
            self._cache[key] = (self._clock(), doc)
            self.retrieved_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            return doc
        raise last or ADOUnavailable("SERVICE_UNAVAILABLE")

    def _backoff(self, attempt: int, retry_after: float | None) -> None:
        if attempt < self._s.max_retries:
            self._sleep(retry_after if retry_after is not None else min(BACKOFF_CAP_S, 0.5 * (2 ** attempt)))

    def _mapping(self, pid: str) -> ProjectMapping:
        m = self._s.projects.get(pid)
        if m is None:
            raise ADOUnavailable("PROJECT_NOT_MAPPED")
        return m

    def _team_url(self, pid: str, path: str) -> str:
        m = self._mapping(pid)
        return (f"{BASE_URL}/{quote_segment(self._s.organization)}/{quote_segment(m.project)}/"
                f"{quote_segment(m.team)}/_apis/{path}")

    def _project_url(self, pid: str, path: str) -> str:
        m = self._mapping(pid)
        return f"{BASE_URL}/{quote_segment(self._s.organization)}/{quote_segment(m.project)}/_apis/{path}"

    def safe_error(self, exc: Exception) -> str:
        return redact(str(exc), (self._s.pat,))

    # ------------------------------------------------------------------ #
    # Iterations
    # ------------------------------------------------------------------ #

    def _iterations(self, pid: str, current: bool) -> list[ADOSprint]:
        query = ("$timeframe=current&" if current else "") + f"api-version={API_VERSION}"
        doc = self._call("GET", self._team_url(pid, f"work/teamsettings/iterations?{query}"))
        rows = doc.get("value")
        if not isinstance(rows, list):
            raise ADOUnavailable("MALFORMED_RESPONSE")
        out = []
        for it in rows:
            if not isinstance(it, dict) or not it.get("id") or not it.get("path"):
                raise ADOUnavailable("MALFORMED_RESPONSE")
            attrs = it.get("attributes") or {}
            frame = str(attrs.get("timeFrame") or "").lower()
            out.append(ADOSprint(
                sprint_id=f"ADO-ITR-{it['id']}", project_id=pid, name=str(it.get("name") or it["path"]),
                number=_sprint_number(str(it.get("name") or "")), iteration_path=str(it["path"]),
                start_date=str(attrs.get("startDate") or "")[:10], end_date=str(attrs.get("finishDate") or "")[:10],
                timeframe=frame if frame in ("past", "current", "future") else "unknown",
                goal="", classification="INTERNAL", access_resource="sprint.calendar"))
        return out

    def sprints(self, project_id: str) -> tuple[ADOSprint, ...]:
        return tuple(sorted(self._iterations(project_id, current=False), key=lambda s: (s.start_date, s.sprint_id)))

    def current_sprint(self, project_id: str) -> ADOSprint | None:
        rows = [s for s in self._iterations(project_id, current=True) if s.timeframe == "current"]
        return rows[0] if len(rows) == 1 else None            # none or several: not determined, never guessed

    # ------------------------------------------------------------------ #
    # Work items
    # ------------------------------------------------------------------ #

    def _wiql_ids(self, pid: str, iteration_path: str) -> list[int]:
        types = ", ".join(wiql_literal(t) for t in ITEM_TYPES)
        query = ("SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = @project "
                 f"AND [System.IterationPath] = {wiql_literal(iteration_path)} "
                 f"AND [System.WorkItemType] IN ({types}) ORDER BY [System.Id]")
        doc = self._call("POST", self._team_url(pid, f"wit/wiql?api-version={API_VERSION}"), {"query": query})
        rows = doc.get("workItems")
        if not isinstance(rows, list):
            raise ADOUnavailable("MALFORMED_RESPONSE")
        return [int(r["id"]) for r in rows if isinstance(r, dict) and isinstance(r.get("id"), int)]

    def _hydrate(self, pid: str, ids: list[int]) -> list[dict]:
        out = []
        for i in range(0, len(ids), BATCH_SIZE):
            batch = ",".join(str(x) for x in ids[i:i + BATCH_SIZE])
            doc = self._call("GET", self._project_url(
                pid, f"wit/workitems?ids={batch}&$expand=relations&errorPolicy=Omit&api-version={API_VERSION}"))
            rows = doc.get("value")
            if not isinstance(rows, list):
                raise ADOUnavailable("MALFORMED_RESPONSE")
            out += [r for r in rows if isinstance(r, dict) and isinstance(r.get("fields"), dict)]   # Omit -> null
        return out

    def _linked_id(self, rel: dict) -> int | None:
        m = _WI_URL.search(str(rel.get("url") or ""))
        return int(m.group(1)) if m else None

    def _to_item(self, pid: str, raw: dict, sprints_by_path: dict[str, str]) -> ADOWorkItem | None:
        f = {k: raw["fields"].get(k) for k in FIELDS}             # allow-list projection
        mapping = self._mapping(pid)
        if str(f.get("System.TeamProject") or "") != mapping.project:
            return None                                          # another project's item: as if absent
        if f.get("System.WorkItemType") not in ITEM_TYPES:
            return None
        ado_id = raw.get("id")
        if not isinstance(ado_id, int):
            return None
        who = f.get("System.AssignedTo")
        unique = (who.get("uniqueName") if isinstance(who, dict) else None) or ""
        assignee = self._s.identities.get(unique.strip().lower())          # unmapped -> None, never a guess
        points = f.get("Microsoft.VSTS.Scheduling.StoryPoints")
        points = int(points) if isinstance(points, (int, float)) and not isinstance(points, bool) else None
        prio = f.get("Microsoft.VSTS.Common.Priority")
        rels = [r for r in (raw.get("relations") or []) if isinstance(r, dict)]
        preds = tuple(sorted({f"WI-{x}" for r in rels if r.get("rel") == DEPENDENCY_PREDECESSOR
                              for x in [self._linked_id(r)] if x}))
        parent = f.get("System.Parent")
        if not isinstance(parent, int):
            parent = next((self._linked_id(r) for r in rels if r.get("rel") == HIERARCHY_PARENT), None)
        tags = tuple(t.strip() for t in str(f.get("System.Tags") or "").split(";") if t.strip())
        path = str(f.get("System.IterationPath") or "")
        raw_state = str(f.get("System.State") or "")
        return ADOWorkItem(
            record_id=f"WI-{ado_id}", ado_id=ado_id, project_id=pid, type=f["System.WorkItemType"],
            title=str(f.get("System.Title") or ""), raw_state=raw_state, state_category=normalise_state(raw_state),
            assignee_id=assignee, sprint_id=sprints_by_path.get(path, ""), iteration_path=path,
            story_points=points, priority=int(prio) if isinstance(prio, int) else 0,
            parent_id=f"WI-{parent}" if parent else None, predecessor_ids=preds, blocked_reason=None, tags=tags,
            related_ids=(), classification="INTERNAL", sensitivity="STANDARD", access_resource="sprint.items",
            version=str(raw.get("rev") or ""))

    def _paths(self, pid: str) -> dict[str, str]:
        return {s.iteration_path: s.sprint_id for s in self.sprints(pid)}

    def sprint_items(self, project_id: str, sprint_id: str) -> tuple[ADOWorkItem, ...]:
        sprint = next((s for s in self.sprints(project_id) if s.sprint_id == sprint_id), None)
        if sprint is None:
            return ()
        paths = {sprint.iteration_path: sprint.sprint_id}
        items = [self._to_item(project_id, r, paths) for r in self._hydrate(project_id, self._wiql_ids(
            project_id, sprint.iteration_path))]
        items = [i for i in items if i is not None and i.iteration_path == sprint.iteration_path]
        known = {i.record_id for i in items}
        # Parents and predecessors outside this sprint are resolved only to check they are in this project.
        outside = sorted({int(x[3:]) for i in items for x in (*i.predecessor_ids, i.parent_id or "")
                          if x and x not in known})
        allowed = known | {i.record_id for i in (self._to_item(project_id, r, self._paths(project_id))
                                                 for r in self._hydrate(project_id, outside)) if i is not None}
        return tuple(sorted((_drop_foreign(i, allowed) for i in items), key=lambda i: i.ado_id))

    def work_item(self, project_id: str, ado_id: int) -> ADOWorkItem | None:
        if not isinstance(ado_id, int) or ado_id <= 0:
            return None
        rows = self._hydrate(project_id, [ado_id])
        item = self._to_item(project_id, rows[0], self._paths(project_id)) if rows else None
        return item                                       # other-project and unknown IDs look the same

    def dependencies(self, project_id: str) -> tuple[ADODependency, ...]:
        """Dependency links of the current sprint's items, both ends verified to be in this project."""
        sprint = self.current_sprint(project_id)
        if sprint is None:
            return ()
        items = self.sprint_items(project_id, sprint.sprint_id)
        deps = {ADODependency(p, i.record_id) for i in items for p in i.predecessor_ids}
        return tuple(sorted(deps, key=lambda d: (d.predecessor_id, d.successor_id)))

    def members(self, project_id: str) -> tuple[ADOMember, ...]:
        """ProjectPulse memberships (the authorisation source), never ADO team membership."""
        if project_id not in self._repo.project_ids():
            return ()
        emps = self._repo.employees
        return tuple(ADOMember(m.employee_id, emps[m.employee_id].display_name, m.role_id,
                               emps[m.employee_id].manager_id)
                     for m in self._repo.manifest(project_id).memberships if m.employee_id in emps)


def _drop_foreign(item: ADOWorkItem, allowed: set[str]) -> ADOWorkItem:
    """Remove links to items outside this project (or unreadable): they are not shown, not even as IDs."""
    from dataclasses import replace
    preds = tuple(p for p in item.predecessor_ids if p in allowed)
    parent = item.parent_id if item.parent_id in allowed else None
    return replace(item, predecessor_ids=preds, parent_id=parent) if (
        preds != item.predecessor_ids or parent != item.parent_id) else item


class UnavailableADOClient:
    """Live mode that could not be configured. Every call fails with the reason; no mock substitution."""

    mode = "live"
    retrieved_at = None

    def __init__(self, reason: str):
        self.reason = reason

    def _fail(self, *a, **k):
        raise ADOUnavailable(self.reason)

    sprints = current_sprint = sprint_items = work_item = dependencies = members = _fail
