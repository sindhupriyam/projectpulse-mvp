"""Simulated export approval-request workflow (Phase 3, demo only).

Four things stay separate:

    run an export check  ->  request approval  ->  approve or reject  ->  (transfer: NEVER executed)

* ``submit`` needs ``request_approval`` on ``export.approval``. The request is
  bound to the project, the requesting employee, the exact evaluated
  parameters, the decision ID, the rule, policy and ruleset versions, the
  designated authority and the mandatory controls (which must be acknowledged).
* ``decide`` needs ``approve`` on ``export.approval`` AND the caller must be the
  designated approver named by the project's governance authority for that
  rule. A role-level grant alone is not enough. Self-approval, cross-project
  approval, re-deciding, and approving a stale or changed decision are refused.
* Records are local JSON under the git-ignored ``data/runtime/`` directory,
  written atomically. Nothing is sent anywhere; an APPROVED record does not mean
  that any transfer happened.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable

from projectpulse.core.access_control import AccessControlService
from projectpulse.core.identity import Identity
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.models import Action, ExportDecision
from projectpulse.services.compliance import ComplianceService, ExportQuery

NOTICE = ("SIMULATED DEMO RECORDS. Synthetic approval requests for fictional data; no real approval, "
          "notification or data transfer has occurred.")


class ApprovalState(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class ApprovalOutcome(str, Enum):
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    NOT_PERMITTED = "NOT_PERMITTED"
    NOT_FOUND = "NOT_FOUND"
    STALE_DECISION = "STALE_DECISION"
    BLOCKED_TRANSFER = "BLOCKED_TRANSFER"
    APPROVAL_NOT_REQUIRED = "APPROVAL_NOT_REQUIRED"
    CONTROLS_NOT_ACKNOWLEDGED = "CONTROLS_NOT_ACKNOWLEDGED"
    DUPLICATE_REQUEST = "DUPLICATE_REQUEST"
    NOT_DESIGNATED_APPROVER = "NOT_DESIGNATED_APPROVER"
    SELF_APPROVAL = "SELF_APPROVAL"
    ALREADY_DECIDED = "ALREADY_DECIDED"
    STORE_ERROR = "STORE_ERROR"


@dataclass(frozen=True)
class ApprovalRequest:
    request_id: str
    project_id: str
    decision_id: str
    data_tier: str
    source_region: str
    target_region: str
    rule_id: str
    rule_version: str
    policy_id: str
    policy_version: str
    ruleset_version: str
    required_controls: tuple[str, ...]
    controls_acknowledged: bool
    approval_authority_id: str
    approver_employee_id: str
    approval_sla_hours: int
    requester_employee_id: str
    requester_persona_id: str
    state: ApprovalState
    created_at: str
    decided_at: str | None = None
    decided_by_employee_id: str | None = None
    decision_note: str = ""
    transfer_executed: bool = False
    synthetic: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["state"] = self.state.value
        d["required_controls"] = list(self.required_controls)
        return d

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "ApprovalRequest":
        return ApprovalRequest(**{**d, "state": ApprovalState(d["state"]),
                                  "required_controls": tuple(d["required_controls"])})


@dataclass(frozen=True)
class ApprovalResult:
    outcome: ApprovalOutcome
    request: ApprovalRequest | None = None

    @property
    def ok(self) -> bool:
        return self.outcome in (ApprovalOutcome.SUBMITTED, ApprovalOutcome.APPROVED, ApprovalOutcome.REJECTED)


class ApprovalStoreError(Exception):
    pass


class ApprovalStore:
    """Atomic JSON file store. One file, read on every operation (no stale cache)."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def load(self) -> list[ApprovalRequest]:
        if not self.path.exists():
            return []
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            return [ApprovalRequest.from_dict(r) for r in doc["records"]]
        except (ValueError, KeyError, TypeError) as exc:
            raise ApprovalStoreError(f"unreadable approval store: {type(exc).__name__}") from exc

    def transact(self, fn: Callable[[list[ApprovalRequest]], tuple[list[ApprovalRequest] | None, Any]]) -> Any:
        """Apply ``fn(records) -> (new_records_or_None, result)`` atomically."""
        with self._lock:
            records = self.load()
            new, result = fn(records)
            if new is not None:
                self._write(new)
            return result

    def _write(self, records: list[ApprovalRequest]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        doc = {"collection": "export_approval_requests", "synthetic": True, "notice": NOTICE,
               "records": [r.to_dict() for r in records]}
        fd, tmp = tempfile.mkstemp(prefix=".approvals-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(doc, fh, indent=2, sort_keys=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise


class ApprovalService:
    def __init__(self, repo: KnowledgeRepository, access: AccessControlService, compliance: ComplianceService,
                 store: ApprovalStore, clock: Callable[[], datetime] | None = None):
        self._repo = repo
        self._access = access
        self._compliance = compliance
        self._store = store
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def _now(self) -> str:
        return self._clock().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # -- submit ---------------------------------------------------------- #

    def submit(self, identity: Identity, project_id: str, query: ExportQuery, decision_id: str, *,
               acknowledge_controls: bool) -> ApprovalResult:
        if not self._access.check(identity, project_id, "export.approval", Action.REQUEST_APPROVAL).allowed:
            return ApprovalResult(ApprovalOutcome.NOT_PERMITTED)
        decision = self._compliance.decide(project_id, query)       # fresh, deterministic re-evaluation
        if decision.decision_id != decision_id:
            return ApprovalResult(ApprovalOutcome.STALE_DECISION)
        if decision.status is ExportDecision.BLOCKED:
            return ApprovalResult(ApprovalOutcome.BLOCKED_TRANSFER)
        if decision.status is not ExportDecision.APPROVAL_REQUIRED:
            return ApprovalResult(ApprovalOutcome.APPROVAL_NOT_REQUIRED)
        if not acknowledge_controls:
            return ApprovalResult(ApprovalOutcome.CONTROLS_NOT_ACKNOWLEDGED)

        def tx(records):
            for r in records:
                if (r.decision_id == decision.decision_id and r.requester_employee_id == identity.employee_id
                        and r.state in (ApprovalState.PENDING, ApprovalState.APPROVED)):
                    return None, ApprovalResult(ApprovalOutcome.DUPLICATE_REQUEST, r)
            code = self._repo.manifest(project_id).code
            n = 1 + sum(1 for r in records if r.project_id == project_id)
            req = ApprovalRequest(
                request_id=f"APR-{code}-{n:04d}", project_id=project_id, decision_id=decision.decision_id,
                data_tier=decision.data_tier, source_region=decision.source_region,
                target_region=decision.target_region, rule_id=decision.rule_id, rule_version=decision.rule_version,
                policy_id=decision.policy_id, policy_version=decision.policy_version,
                ruleset_version=decision.ruleset_version, required_controls=decision.required_controls,
                controls_acknowledged=True, approval_authority_id=decision.approval_authority_id,
                approver_employee_id=decision.approver_id, approval_sla_hours=decision.approval_sla_hours,
                requester_employee_id=identity.employee_id, requester_persona_id=identity.persona_id,
                state=ApprovalState.PENDING, created_at=self._now())
            return records + [req], ApprovalResult(ApprovalOutcome.SUBMITTED, req)

        return self._safe(tx)

    # -- decide ---------------------------------------------------------- #

    def decide(self, identity: Identity, project_id: str, request_id: str, *, approve: bool,
               note: str = "") -> ApprovalResult:
        if not self._access.check(identity, project_id, "export.approval", Action.APPROVE).allowed:
            return ApprovalResult(ApprovalOutcome.NOT_PERMITTED)

        def tx(records):
            idx = next((i for i, r in enumerate(records)
                        if r.request_id == request_id and r.project_id == project_id), None)
            if idx is None:
                return None, ApprovalResult(ApprovalOutcome.NOT_FOUND)   # also cross-project
            req = records[idx]
            if req.requester_employee_id == identity.employee_id:
                return None, ApprovalResult(ApprovalOutcome.SELF_APPROVAL)
            authority = next((a for a in self._repo.manifest(project_id).governance
                              if a.id == req.approval_authority_id), None)
            if (authority is None or authority.approver_id != identity.employee_id
                    or req.approver_employee_id != identity.employee_id):
                return None, ApprovalResult(ApprovalOutcome.NOT_DESIGNATED_APPROVER)
            if req.state is not ApprovalState.PENDING:
                return None, ApprovalResult(ApprovalOutcome.ALREADY_DECIDED, req)
            current = self._compliance.decide(project_id, ExportQuery(req.data_tier, req.source_region,
                                                                      req.target_region))
            if (current.decision_id != req.decision_id or current.status is not ExportDecision.APPROVAL_REQUIRED
                    or current.required_controls != req.required_controls):
                return None, ApprovalResult(ApprovalOutcome.STALE_DECISION, req)
            new = replace(req, state=ApprovalState.APPROVED if approve else ApprovalState.REJECTED,
                          decided_at=self._now(), decided_by_employee_id=identity.employee_id,
                          decision_note=(note or "")[:500])
            records = list(records)
            records[idx] = new
            return records, ApprovalResult(ApprovalOutcome.APPROVED if approve else ApprovalOutcome.REJECTED, new)

        return self._safe(tx)

    # -- queries ---------------------------------------------------------- #

    def visible_requests(self, identity: Identity, project_id: str) -> tuple[ApprovalRequest, ...]:
        """Own requests, plus requests assigned to the caller as designated approver."""
        if not self._access.membership(identity, project_id).allowed:
            return ()
        can_approve = self._access.check(identity, project_id, "export.approval", Action.APPROVE).allowed
        try:
            records = self._store.load()
        except ApprovalStoreError:
            return ()
        return tuple(r for r in records if r.project_id == project_id and (
            r.requester_employee_id == identity.employee_id
            or (can_approve and r.approver_employee_id == identity.employee_id)))

    def request_for_decision(self, identity: Identity, project_id: str, decision_id: str) -> ApprovalRequest | None:
        matches = [r for r in self.visible_requests(identity, project_id) if r.decision_id == decision_id]
        return matches[-1] if matches else None

    def _safe(self, tx) -> ApprovalResult:
        try:
            return self._store.transact(tx)
        except ApprovalStoreError:
            return ApprovalResult(ApprovalOutcome.STORE_ERROR)
