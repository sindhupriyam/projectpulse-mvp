"""Day-1 checklists and onboarding progress (Phase 6).

Templates are the generated ``onboarding_checklists`` records (never modified).
Progress = the generated seed record for an employee (if any), overridden by
that employee's runtime record in ``data/runtime/onboarding_progress.json``.
Templates and individual progress are stored separately.

Access (approved matrix v1.0, ``onboarding.checklists`` / ``onboarding.progress``):

* templates: ``read_full`` on ``onboarding.checklists`` (every role except the Factory Lead);
* own progress: ``read_own``; direct reports: ``read_direct_reports`` (People
  Manager, actual reports only); aggregate: ``read_aggregate`` (Delivery Lead,
  Tech Lead), with groups smaller than ``MIN_AGG_GROUP`` suppressed.

Changing progress is an explicit, confirmed action on ONE item of the caller's
OWN checklist and needs the dedicated ``update_own_onboarding_progress`` grant
(matrix v1.1, approved in Phase 6); a read permission never implies it. No one,
including a People Manager, can change another employee's progress: the action
has no target-employee parameter at all. Asking about an item never marks it complete.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Callable

from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.identity import Identity
from projectpulse.models import Action, OnboardingChecklist, OnboardingProgress

MIN_AGG_GROUP = 2


class ProgressOutcome(str, Enum):
    OK = "OK"
    UPDATED = "UPDATED"
    UNCHANGED = "UNCHANGED"
    NOT_PERMITTED = "NOT_PERMITTED"
    NO_CHECKLIST = "NO_CHECKLIST"
    UNKNOWN_ITEM = "UNKNOWN_ITEM"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    STORE_ERROR = "STORE_ERROR"


@dataclass
class ProgressResult:
    outcome: ProgressOutcome
    data: dict = field(default_factory=dict)


class OnboardingProgressService:
    def __init__(self, repo, access: AccessControlService, store, clock: Callable[[], datetime] | None = None):
        self._repo = repo
        self._access = access
        self._store = store                     # JsonRecordStore("onboarding_progress")
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def _now(self) -> str:
        return self._clock().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _names(self) -> dict[str, str]:
        return {e.id: e.display_name for e in self._repo.employees.values()}

    # -- templates ------------------------------------------------------- #

    def checklist_for_role(self, identity: Identity, pid: str, role_id: str | None = None) -> OnboardingChecklist | None:
        """The checklist template for a role (default: the caller's), if the caller may read it."""
        role_id = role_id or identity.role_id
        for rec in self._repo.collection(pid, "onboarding_checklists"):
            if isinstance(rec, OnboardingChecklist) and rec.target_role_id == role_id:
                if self._access.record_access(identity, pid, rec).view is View.FULL:
                    return rec
                return None
        return None

    # -- effective progress ---------------------------------------------- #

    def _seed(self, pid: str, employee_id: str) -> OnboardingProgress | None:
        return next((r for r in self._repo.collection(pid, "onboarding_progress")
                     if isinstance(r, OnboardingProgress) and r.employee_id == employee_id), None)

    def _runtime(self, pid: str, employee_id: str, checklist_id: str) -> dict | None:
        return next((r for r in self._store.load() if r["project_id"] == pid and r["employee_id"] == employee_id
                     and r["checklist_id"] == checklist_id), None)

    def _effective(self, pid: str, employee_id: str, checklist: OnboardingChecklist) -> tuple[set[str], str, str]:
        rt = self._runtime(pid, employee_id, checklist.id)
        if rt is not None:
            return set(rt["completed_item_ids"]), rt["updated_at"], "runtime"
        seed = self._seed(pid, employee_id)
        if seed is not None and seed.checklist_id == checklist.id:
            return set(seed.completed_item_ids), seed.as_of, "seed"
        return set(), "", "none"

    def _view(self, pid: str, employee_id: str, checklist: OnboardingChecklist) -> dict:
        done, as_of, source = self._effective(pid, employee_id, checklist)
        items = [{"item_id": i.id, "day": i.day, "text": i.text, "refs": list(i.refs), "completed": i.id in done}
                 for i in checklist.items]
        n = sum(1 for i in items if i["completed"])
        return {"employee": self._names().get(employee_id, employee_id), "checklist_id": checklist.id,
                "title": checklist.title, "items": items, "completed": n, "total": len(items),
                "completion_pct": round(100.0 * n / len(items), 1) if items else None,
                "as_of": as_of, "source": source}

    def _role_of(self, pid: str, employee_id: str) -> str | None:
        return next((m.role_id for m in self._repo.manifest(pid).memberships if m.employee_id == employee_id), None)

    def _tracked(self, pid: str) -> set[str]:
        seed = {r.employee_id for r in self._repo.collection(pid, "onboarding_progress")
                if isinstance(r, OnboardingProgress)}
        return seed | {r["employee_id"] for r in self._store.load() if r["project_id"] == pid}

    # -- reads ------------------------------------------------------------ #

    def my_progress(self, identity: Identity, pid: str) -> ProgressResult:
        if Action.READ_OWN not in self._access.granted_actions(identity, pid, "onboarding.progress"):
            return ProgressResult(ProgressOutcome.NOT_PERMITTED)
        checklist = self.checklist_for_role(identity, pid)
        if checklist is None:
            return ProgressResult(ProgressOutcome.NO_CHECKLIST,
                                  {"note": "There is no Day-1 checklist template for your role on this project."})
        return ProgressResult(ProgressOutcome.OK, {"level": "OWN", "progress": [self._view(pid, identity.employee_id,
                                                                                          checklist)]})

    def report_progress(self, identity: Identity, pid: str) -> ProgressResult:
        """Direct reports' progress (People Manager). Only actual reports who are project members."""
        if Action.READ_DIRECT_REPORTS not in self._access.granted_actions(identity, pid, "onboarding.progress"):
            return ProgressResult(ProgressOutcome.NOT_PERMITTED)
        emps = self._repo.employees
        members = {m.employee_id for m in self._repo.manifest(pid).memberships}
        out = []
        for emp_id in sorted(self._tracked(pid)):
            e = emps.get(emp_id)
            if e is None or e.manager_id != identity.employee_id or emp_id not in members:
                continue
            role = self._role_of(pid, emp_id)
            checklist = next((r for r in self._repo.collection(pid, "onboarding_checklists")
                              if isinstance(r, OnboardingChecklist) and r.target_role_id == role), None)
            if checklist is not None:
                out.append(self._view(pid, emp_id, checklist))
        return ProgressResult(ProgressOutcome.OK, {"level": "DIRECT_REPORTS", "progress": out})

    def aggregate(self, identity: Identity, pid: str) -> ProgressResult:
        if Action.READ_AGGREGATE not in self._access.granted_actions(identity, pid, "onboarding.progress"):
            return ProgressResult(ProgressOutcome.NOT_PERMITTED)
        pcts = []
        for emp_id in sorted(self._tracked(pid)):
            role = self._role_of(pid, emp_id)
            checklist = next((r for r in self._repo.collection(pid, "onboarding_checklists")
                              if isinstance(r, OnboardingChecklist) and r.target_role_id == role), None)
            if checklist is not None:
                pcts.append(self._view(pid, emp_id, checklist)["completion_pct"] or 0.0)
        if len(pcts) < MIN_AGG_GROUP:
            return ProgressResult(ProgressOutcome.OK, {"level": "AGGREGATE", "suppressed": True,
                                                       "note": f"Fewer than {MIN_AGG_GROUP} tracked joiners: "
                                                               "aggregate suppressed."})
        return ProgressResult(ProgressOutcome.OK, {
            "level": "AGGREGATE", "suppressed": False, "tracked_joiners": len(pcts),
            "mean_completion_pct": round(sum(pcts) / len(pcts), 1),
            "fully_complete": sum(1 for p in pcts if p >= 100.0)})

    # -- explicit action -------------------------------------------------- #

    def set_item(self, identity: Identity, pid: str, item_id: str, completed: bool, *,
                 confirm: bool) -> ProgressResult:
        """Mark ONE item of the caller's own checklist complete or incomplete (explicit, confirmed)."""
        if not self._access.check(identity, pid, "onboarding.progress",
                                  Action.UPDATE_OWN_ONBOARDING_PROGRESS).allowed:
            return ProgressResult(ProgressOutcome.NOT_PERMITTED)
        checklist = self.checklist_for_role(identity, pid)
        if checklist is None:
            return ProgressResult(ProgressOutcome.NO_CHECKLIST)
        if item_id not in {i.id for i in checklist.items}:
            return ProgressResult(ProgressOutcome.UNKNOWN_ITEM)
        if not confirm:
            return ProgressResult(ProgressOutcome.CONFIRMATION_REQUIRED)
        emp = identity.employee_id
        base_done, _, _ = self._effective(pid, emp, checklist)
        now = self._now()

        def fn(records):
            rec = next((r for r in records if r["project_id"] == pid and r["employee_id"] == emp
                        and r["checklist_id"] == checklist.id), None)
            done = set(rec["completed_item_ids"]) if rec else set(base_done)
            if (item_id in done) == bool(completed):
                return None, ProgressOutcome.UNCHANGED
            done = done | {item_id} if completed else done - {item_id}
            event = {"item_id": item_id, "completed": bool(completed), "at": now, "by": emp}
            if rec is None:
                rec = {"project_id": pid, "employee_id": emp, "checklist_id": checklist.id,
                       "seeded_from": "seed" if self._seed(pid, emp) else "none", "history": []}
                records = records + [rec]
            rec["completed_item_ids"] = sorted(done)
            rec["updated_at"] = now
            rec["history"] = rec.get("history", []) + [event]
            return records, ProgressOutcome.UPDATED

        try:
            outcome = self._store.transact(fn)
        except Exception:                                   # noqa: BLE001 - store failure: nothing changed
            return ProgressResult(ProgressOutcome.STORE_ERROR)
        return ProgressResult(outcome, {"level": "OWN", "progress": [self._view(pid, emp, checklist)]})
