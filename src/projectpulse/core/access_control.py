"""Central access-control service (simulated backend authorisation).

Decision order for every check, failing closed at the first failure:

    1. action is a known Action            -> UNKNOWN_ACTION
    2. resource exists in the matrix       -> UNKNOWN_RESOURCE
    3. a project is in scope               -> NO_PROJECT / UNKNOWN_PROJECT
    4. persona holds a membership there    -> NOT_A_MEMBER
    5. that role is provisioned there      -> ROLE_NOT_PROVISIONED
    6. the matrix grants (role, action)    -> NO_GRANT
    7. record-level rules (record checks)  -> CROSS_PROJECT / NOT_OWNER /
                                              NOT_DIRECT_REPORT / NO_SUMMARY

``reason`` codes are INTERNAL. User-facing messages are generic (see
``public_denial_message``) so denials never reveal restricted metadata.

This enforces the synthetic permission matrix inside one Python process. It is
NOT production security: there is no authentication, no tamper-proof audit log,
and no protection against code running in the same process. In production the
same decisions would sit behind an authenticated service boundary.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from projectpulse.core.identity import Identity
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.models import (
    Action,
    Classification,
    Record,
    ResourcePermission,
    Sensitivity,
    Summary,
    SummaryStrategy,
)

READ_ACTIONS = frozenset({
    Action.READ_FULL, Action.READ_SUMMARY, Action.READ_OWN,
    Action.READ_DIRECT_REPORTS, Action.READ_AGGREGATE,
})


class Reason(str, Enum):
    ALLOWED = "ALLOWED"
    UNKNOWN_ACTION = "UNKNOWN_ACTION"
    UNKNOWN_RESOURCE = "UNKNOWN_RESOURCE"
    NO_PROJECT = "NO_PROJECT"
    UNKNOWN_PROJECT = "UNKNOWN_PROJECT"
    NOT_A_MEMBER = "NOT_A_MEMBER"
    ROLE_NOT_PROVISIONED = "ROLE_NOT_PROVISIONED"
    NO_GRANT = "NO_GRANT"
    CROSS_PROJECT = "CROSS_PROJECT"
    NOT_OWNER = "NOT_OWNER"
    NOT_DIRECT_REPORT = "NOT_DIRECT_REPORT"
    NO_SUMMARY = "NO_SUMMARY"


@dataclass(frozen=True)
class AccessDecision:
    allowed: bool
    action: str
    resource: str
    project_id: str | None
    reason: Reason


class View(str, Enum):
    """How a single record may be shown to the caller."""

    FULL = "FULL"          # whole record (read_full, or permitted own/direct-report record)
    SUMMARY = "SUMMARY"    # only its pre-sanitised Summary record
    FIELDS = "FIELDS"      # only allow-listed structured fields
    NONE = "NONE"


@dataclass(frozen=True)
class RecordAccess:
    view: View
    reason: Reason
    summary: Summary | None = None
    fields: tuple[str, ...] = ()


def public_denial_message() -> str:
    """The only denial text shown to users: reveals nothing about the target."""
    return "You are not authorised to access that with your current persona and project."


class AccessControlService:
    def __init__(self, repo: KnowledgeRepository):
        self._repo = repo
        self._resources: dict[str, ResourcePermission] = {r.id: r for r in repo.permission_matrix.resources}
        self._employees = repo.employees

    # -- primitives -------------------------------------------------------- #

    def resource(self, resource_id: str) -> ResourcePermission | None:
        return self._resources.get(resource_id)

    def membership(self, identity: Identity | None, project_id: str | None) -> AccessDecision:
        """Is ``identity`` a member of ``project_id`` with a provisioned role?"""
        return self._membership(identity, project_id, action="membership", resource="project")

    def _membership(self, identity, project_id, *, action: str, resource: str) -> AccessDecision:
        def deny(reason: Reason) -> AccessDecision:
            return AccessDecision(False, action, resource, project_id, reason)

        if identity is None:
            return deny(Reason.NOT_A_MEMBER)
        if not project_id:
            return deny(Reason.NO_PROJECT)
        if project_id not in self._repo.project_ids():
            return deny(Reason.UNKNOWN_PROJECT)
        manifest = self._repo.manifest(project_id)
        held = {m.role_id for m in manifest.memberships if m.employee_id == identity.employee_id}
        if identity.role_id not in held:
            return deny(Reason.NOT_A_MEMBER)
        if identity.role_id not in manifest.provisioned_role_ids:
            return deny(Reason.ROLE_NOT_PROVISIONED)
        return AccessDecision(True, action, resource, project_id, Reason.ALLOWED)

    def check(self, identity: Identity | None, project_id: str | None, resource: str,
              action: Action | str) -> AccessDecision:
        """Resource/action check (no record content involved)."""
        action_value = action.value if isinstance(action, Action) else str(action)
        try:
            act = Action(action_value)
        except ValueError:
            return AccessDecision(False, action_value, resource, project_id, Reason.UNKNOWN_ACTION)
        res = self._resources.get(resource)
        if res is None:
            return AccessDecision(False, act.value, resource, project_id, Reason.UNKNOWN_RESOURCE)
        member = self._membership(identity, project_id, action=act.value, resource=resource)
        if not member.allowed:
            return member
        if act not in res.grants.get(identity.role_id, ()):
            return AccessDecision(False, act.value, resource, project_id, Reason.NO_GRANT)
        return AccessDecision(True, act.value, resource, project_id, Reason.ALLOWED)

    def granted_actions(self, identity: Identity | None, project_id: str | None, resource: str) -> frozenset[Action]:
        """Actions on ``resource`` for this identity on this project (empty if not a member)."""
        if not self.membership(identity, project_id).allowed:
            return frozenset()
        res = self._resources.get(resource)
        return frozenset(res.grants.get(identity.role_id, ())) if res else frozenset()

    # -- record-level ------------------------------------------------------ #

    def record_access(self, identity: Identity | None, project_id: str | None, record: Record) -> RecordAccess:
        """How (if at all) ``record`` may be shown. Combines membership, resource
        grants and record-level rules. Summary records are never directly
        viewable: they are reached only through their parent's SUMMARY view."""
        if isinstance(record, Summary):
            return RecordAccess(View.NONE, Reason.NO_GRANT)
        if record.project_id != project_id:
            return RecordAccess(View.NONE, Reason.CROSS_PROJECT)
        member = self.membership(identity, project_id)
        if not member.allowed:
            return RecordAccess(View.NONE, member.reason)
        res = self._resources.get(record.access.resource)
        if res is None:
            return RecordAccess(View.NONE, Reason.UNKNOWN_RESOURCE)
        granted = set(res.grants.get(identity.role_id, ()))
        # Record-level allow-list (Phase 6): narrows the resource grant, never widens it.
        # Denied before any view is chosen, so not even a summary or field view is served.
        if record.access.allowed_role_ids and identity.role_id not in record.access.allowed_role_ids:
            return RecordAccess(View.NONE, Reason.NO_GRANT)

        # Personal records: only the subject, or the subject's actual manager.
        if record.sensitivity is Sensitivity.PERSONAL:
            subject = getattr(record, "employee_id", None)
            if subject is None:
                return RecordAccess(View.NONE, Reason.NOT_OWNER)
            if Action.READ_OWN in granted and subject == identity.employee_id:
                return RecordAccess(View.FULL, Reason.ALLOWED)
            if Action.READ_DIRECT_REPORTS in granted:
                emp = self._employees.get(subject)
                if emp is not None and emp.manager_id == identity.employee_id:
                    return RecordAccess(View.FULL, Reason.ALLOWED)
                return RecordAccess(View.NONE, Reason.NOT_DIRECT_REPORT)
            return RecordAccess(View.NONE, Reason.NOT_OWNER if Action.READ_OWN in granted else Reason.NO_GRANT)

        if Action.READ_FULL in granted:
            return RecordAccess(View.FULL, Reason.ALLOWED)
        if Action.READ_SUMMARY in granted:
            if res.summary_strategy is SummaryStrategy.SUMMARY_RECORD:
                summary = self._repo.get(record.access.summary_id) if record.access.summary_id else None
                if not isinstance(summary, Summary) or summary.summarises_id != record.id:
                    return RecordAccess(View.NONE, Reason.NO_SUMMARY)
                return RecordAccess(View.SUMMARY, Reason.ALLOWED, summary=summary)
            if res.summary_strategy is SummaryStrategy.FIELD_ALLOWLIST:
                if record.classification is Classification.RESTRICTED:
                    return RecordAccess(View.NONE, Reason.NO_GRANT)
                return RecordAccess(View.FIELDS, Reason.ALLOWED, fields=res.summary_fields)
            return RecordAccess(View.NONE, Reason.NO_SUMMARY)
        # read_own / read_aggregate on non-personal records do not expose
        # individual records here: they are served by dedicated projections.
        return RecordAccess(View.NONE, Reason.NO_GRANT)

    def resource_view(self, identity: Identity | None, project_id: str | None, *, owner_project_id: str,
                      resource: str, classification: str, sensitivity: str = "STANDARD") -> RecordAccess:
        """``record_access`` for adapter DTOs (for example ADO work items) that are not
        repository records. The rules are the same: same project only, membership, a
        resource grant, FIELDS only for non-RESTRICTED content, and personal data
        never (DTOs carry no subject). Summary-record strategies do not apply, so they
        give NONE."""
        if owner_project_id != project_id:
            return RecordAccess(View.NONE, Reason.CROSS_PROJECT)
        member = self.membership(identity, project_id)
        if not member.allowed:
            return RecordAccess(View.NONE, member.reason)
        res = self._resources.get(resource)
        if res is None:
            return RecordAccess(View.NONE, Reason.UNKNOWN_RESOURCE)
        if sensitivity == Sensitivity.PERSONAL.value:
            return RecordAccess(View.NONE, Reason.NOT_OWNER)
        granted = set(res.grants.get(identity.role_id, ()))
        if Action.READ_FULL in granted:
            return RecordAccess(View.FULL, Reason.ALLOWED)
        if Action.READ_SUMMARY in granted and res.summary_strategy is SummaryStrategy.FIELD_ALLOWLIST:
            if classification == Classification.RESTRICTED.value:
                return RecordAccess(View.NONE, Reason.NO_GRANT)
            return RecordAccess(View.FIELDS, Reason.ALLOWED, fields=res.summary_fields)
        return RecordAccess(View.NONE, Reason.NO_GRANT)
