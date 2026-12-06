"""ProjectPulse domain models.

Frozen, keyword-only dataclasses (Python 3.10+). No third-party dependencies.

Every project-scoped knowledge record inherits from :class:`Record`, which
carries the common metadata: stable ID, project scope, synthetic flag, simulated
source, classification, access-control metadata, ownership, version,
timestamps and related records.

``REFS`` class attributes declare which fields hold references to other
entities. The validator uses them for referential-integrity and
cross-project checks. The kinds are:

* ``record``: another record in the *same* project
* ``employee``: a global employee who must be a member of the record's project
* ``role``: a global role ID

All content described by these models is SYNTHETIC.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import ClassVar


# --------------------------------------------------------------------------- #
# Enumerations
# --------------------------------------------------------------------------- #


class SourceSystem(str, Enum):
    """Simulated enterprise source systems. No live integration exists."""

    SHAREPOINT = "SHAREPOINT"
    AZURE_DEVOPS = "AZURE_DEVOPS"
    TEAMS = "TEAMS"
    PROJECT_MANIFEST = "PROJECT_MANIFEST"
    PROJECT_KB = "PROJECT_KB"


class Classification(str, Enum):
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class Sensitivity(str, Enum):
    STANDARD = "STANDARD"
    PERSONAL = "PERSONAL"
    PII_RELATED = "PII_RELATED"
    EXPORT_CONTROLLED = "EXPORT_CONTROLLED"


class Action(str, Enum):
    """Explicit resource/action permissions (RBAC v0.2)."""

    READ_FULL = "read_full"
    READ_SUMMARY = "read_summary"
    READ_OWN = "read_own"
    READ_DIRECT_REPORTS = "read_direct_reports"
    READ_AGGREGATE = "read_aggregate"
    EXECUTE_CHECK = "execute_check"
    REQUEST_APPROVAL = "request_approval"
    APPROVE = "approve"
    SUBMIT_KNOWLEDGE_GAP = "submit_knowledge_gap"
    APPROVE_KB_UPDATE = "approve_kb_update"
    TAKE_QUIZ = "take_quiz"
    # Phase 6 (approved, matrix v1.1): explicit self-service update of one's OWN onboarding checklist.
    UPDATE_OWN_ONBOARDING_PROGRESS = "update_own_onboarding_progress"


class SummaryStrategy(str, Enum):
    """How summary-level access is served for a resource.

    * ``SUMMARY_RECORD``: a separately authored, pre-sanitised Summary record.
    * ``FIELD_ALLOWLIST``: only the listed non-sensitive structured fields.
    * ``NONE``: no summary form exists, so summary access is impossible.
    """

    SUMMARY_RECORD = "SUMMARY_RECORD"
    FIELD_ALLOWLIST = "FIELD_ALLOWLIST"
    NONE = "NONE"


class ExportDecision(str, Enum):
    """Possible rule outcomes. There is deliberately no 'APPROVED' value: a rule
    can only say approval is *required*; it never records a granted transfer."""

    ALLOWED = "ALLOWED"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    BLOCKED = "BLOCKED"


class WorkItemType(str, Enum):
    USER_STORY = "User Story"
    TASK = "Task"
    BUG = "Bug"


class WorkItemState(str, Enum):
    NEW = "New"
    IN_PROGRESS = "In Progress"
    BLOCKED = "Blocked"
    DONE = "Done"


class SprintState(str, Enum):
    PAST = "PAST"
    CURRENT = "CURRENT"
    FUTURE = "FUTURE"


class RaciLetter(str, Enum):
    R = "R"
    A = "A"
    C = "C"
    I = "I"  # noqa: E741  (RACI letter)


class RiskKind(str, Enum):
    RISK = "RISK"
    ISSUE = "ISSUE"


class Rating(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ReleaseStatus(str, Enum):
    DEPLOYED = "DEPLOYED"
    ROLLED_BACK = "ROLLED_BACK"
    PENDING_APPROVAL = "PENDING_APPROVAL"


class KnowledgeOrigin(str, Enum):
    KT_SESSION = "KT_SESSION"
    INCIDENT_REVIEW = "INCIDENT_REVIEW"
    KNOWLEDGE_GAP = "KNOWLEDGE_GAP"
    TEAM_QA = "TEAM_QA"


class SegmentKind(str, Enum):
    EXPLANATION = "EXPLANATION"
    QUESTION = "QUESTION"
    ANSWER = "ANSWER"
    GOTCHA = "GOTCHA"
    ACTION = "ACTION"


# --------------------------------------------------------------------------- #
# Shared value objects
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, kw_only=True)
class SourceRef:
    """Where a record (simulated) lives. ``locator`` must be a ``sim://`` reference."""

    system: SourceSystem
    document_id: str
    title: str
    locator: str


@dataclass(frozen=True, kw_only=True)
class AccessMeta:
    """Access-control metadata. ``resource`` keys into the permission matrix."""

    resource: str
    summary_id: str | None = None
    restricted_terms: tuple[str, ...] = ()
    # Record-level allow-list of role IDs (Phase 6). Empty = no record-level restriction.
    # It can only NARROW the resource grants, never widen them. Used for approved runtime
    # knowledge entries whose visibility is derived from their restricted source records.
    allowed_role_ids: tuple[str, ...] = ()

    REFS: ClassVar[dict[str, str]] = {"summary_id": "record"}


@dataclass(frozen=True, kw_only=True)
class Citation:
    """A traceable, *authorised* citation.

    Built only by the retrieval service from content the caller may see. For
    summary-level access, ``record_id``/``locator`` identify the pre-sanitised
    Summary record, never the (possibly restricted) parent.
    """

    record_id: str
    title: str
    source_system: SourceSystem
    locator: str
    project_id: str
    version: str
    section: str | None = None


# --------------------------------------------------------------------------- #
# Global entities: roles, people, personas, permissions
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, kw_only=True)
class Role:
    id: str
    code: str
    name: str
    description: str
    responsibilities: tuple[str, ...]
    synthetic: bool


@dataclass(frozen=True, kw_only=True)
class Employee:
    id: str
    display_name: str
    job_title: str
    primary_role_id: str
    location: str
    region: str
    manager_id: str | None = None
    synthetic: bool


@dataclass(frozen=True, kw_only=True)
class Persona:
    """A simulated demo login. Not real authentication."""

    id: str
    employee_id: str
    project_id: str
    role_id: str
    label: str
    is_default: bool = False
    synthetic: bool


@dataclass(frozen=True, kw_only=True)
class ResourcePermission:
    """Grants for one resource. Roles absent from ``grants`` have no access."""

    id: str
    category: str
    description: str
    summary_strategy: SummaryStrategy
    summary_fields: tuple[str, ...] = ()
    grants: dict[str, tuple[Action, ...]]
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class PermissionMatrix:
    version: str
    status: str
    principles: tuple[str, ...]
    resources: tuple[ResourcePermission, ...]
    synthetic: bool


# --------------------------------------------------------------------------- #
# Project manifest
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, kw_only=True)
class Membership:
    employee_id: str
    role_id: str
    joined_on: str
    is_new_joiner: bool = False


@dataclass(frozen=True, kw_only=True)
class ApprovalAuthority:
    id: str
    approval_type: str
    approver_id: str
    approver_role_id: str
    sla_hours: int
    reference_id: str
    scope: str


@dataclass(frozen=True, kw_only=True)
class IntegrationMapping:
    source_system: SourceSystem
    mode: str
    simulated_container: str
    description: str


@dataclass(frozen=True, kw_only=True)
class DataTier:
    id: str
    name: str
    description: str


@dataclass(frozen=True, kw_only=True)
class Record:
    """Common metadata for every project-scoped knowledge record."""

    id: str
    project_id: str
    synthetic: bool
    source: SourceRef
    classification: Classification
    sensitivity: Sensitivity
    access: AccessMeta
    owner_role_id: str
    owner_id: str | None = None
    version: str
    created_at: str
    updated_at: str
    related_ids: tuple[str, ...] = ()

    REFS: ClassVar[dict[str, str]] = {
        "owner_role_id": "role",
        "owner_id": "employee",
        "related_ids": "record",
    }


@dataclass(frozen=True, kw_only=True)
class ProjectManifest(Record):
    name: str
    code: str
    command: str
    slug: str
    description: str
    business_domain: str
    current_sprint_id: str
    provisioned_role_ids: tuple[str, ...]
    memberships: tuple[Membership, ...]
    governance: tuple[ApprovalAuthority, ...]
    integrations: tuple[IntegrationMapping, ...]
    data_tiers: tuple[DataTier, ...]
    regions: tuple[str, ...]
    disclaimer: str

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "current_sprint_id": "record"}


# --------------------------------------------------------------------------- #
# Knowledge records
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, kw_only=True)
class Summary(Record):
    """Separately authorised, pre-sanitised summary of another record."""

    summarises_id: str
    text: str

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "summarises_id": "record"}


@dataclass(frozen=True, kw_only=True)
class SOP(Record):
    title: str
    category: str
    purpose: str
    scope: str
    steps: tuple[str, ...]
    approver_id: str | None = None
    sla_hours: int | None = None
    disclaimer: str

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "approver_id": "employee"}


@dataclass(frozen=True, kw_only=True)
class Policy(Record):
    title: str
    statement: str
    requirements: tuple[str, ...]
    applies_to_tiers: tuple[str, ...] = ()
    approval_authority_id: str | None = None
    approver_id: str | None = None
    sla_hours: int | None = None
    disclaimer: str

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "approver_id": "employee"}


@dataclass(frozen=True, kw_only=True)
class ExportRule(Record):
    data_tier: str
    source_region: str
    target_region: str
    decision: ExportDecision
    policy_id: str
    required_controls: tuple[str, ...] = ()
    approval_authority_id: str | None = None
    approver_id: str | None = None
    sla_hours: int | None = None
    rationale: str

    REFS: ClassVar[dict[str, str]] = {
        **Record.REFS,
        "policy_id": "record",
        "approver_id": "employee",
    }


@dataclass(frozen=True, kw_only=True)
class Sprint(Record):
    name: str
    number: int
    iteration_path: str
    start_date: str
    end_date: str
    state: SprintState
    goal: str


@dataclass(frozen=True, kw_only=True)
class WorkItem(Record):
    ado_id: int
    type: WorkItemType
    title: str
    description: str
    state: WorkItemState
    assignee_id: str
    sprint_id: str
    story_points: int | None = None
    priority: int
    area_path: str
    tags: tuple[str, ...] = ()
    parent_id: str | None = None
    blocked_by: tuple[str, ...] = ()
    blocked_reason: str | None = None
    acceptance_criteria: tuple[str, ...] = ()

    REFS: ClassVar[dict[str, str]] = {
        **Record.REFS,
        "assignee_id": "employee",
        "sprint_id": "record",
        "parent_id": "record",
        "blocked_by": "record",
    }


@dataclass(frozen=True, kw_only=True)
class RaciAssignment:
    letter: RaciLetter
    role_id: str
    employee_id: str

    REFS: ClassVar[dict[str, str]] = {"role_id": "role", "employee_id": "employee"}


@dataclass(frozen=True, kw_only=True)
class RaciActivity(Record):
    activity: str
    phase: str
    assignments: tuple[RaciAssignment, ...]
    notes: str | None = None


@dataclass(frozen=True, kw_only=True)
class TranscriptSegment:
    seq: int
    timestamp: str
    speaker_id: str
    kind: SegmentKind
    text: str
    refs: tuple[str, ...] = ()

    REFS: ClassVar[dict[str, str]] = {"speaker_id": "employee", "refs": "record"}


@dataclass(frozen=True, kw_only=True)
class Transcript(Record):
    title: str
    meeting_date: str
    duration_minutes: int
    participant_ids: tuple[str, ...]
    topic: str
    segments: tuple[TranscriptSegment, ...]

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "participant_ids": "employee"}


@dataclass(frozen=True, kw_only=True)
class DocSection:
    heading: str
    body: str


@dataclass(frozen=True, kw_only=True)
class ArchitectureDoc(Record):
    title: str
    doc_type: str
    sections: tuple[DocSection, ...]


@dataclass(frozen=True, kw_only=True)
class DecisionRecord(Record):
    number: int
    title: str
    status: str
    decided_on: str
    decider_ids: tuple[str, ...]
    context: str
    decision: str
    consequences: tuple[str, ...]

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "decider_ids": "employee"}


@dataclass(frozen=True, kw_only=True)
class RiskIssue(Record):
    kind: RiskKind
    title: str
    description: str
    likelihood: Rating | None = None
    impact: Rating
    status: str
    mitigation: str
    raised_on: str


@dataclass(frozen=True, kw_only=True)
class Incident(Record):
    title: str
    severity: str
    occurred_at: str
    resolved_at: str
    summary: str
    root_cause: str
    resolution: str
    lessons: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class ContractField:
    name: str
    type: str
    pii: bool
    handling: str


@dataclass(frozen=True, kw_only=True)
class DataContract(Record):
    name: str
    dataset: str
    producer: str
    consumer: str
    data_tier: str
    region: str
    fields: tuple[ContractField, ...]
    freshness_sla: str
    quality_checks: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class ReleaseRecord(Record):
    version_label: str
    environment: str
    status: ReleaseStatus
    released_on: str | None = None
    change_summary: str
    work_item_ids: tuple[str, ...]
    approval_reference_id: str
    approved_by_id: str | None = None
    rollback_plan: str

    REFS: ClassVar[dict[str, str]] = {
        **Record.REFS,
        "work_item_ids": "record",
        "approval_reference_id": "record",
        "approved_by_id": "employee",
    }


@dataclass(frozen=True, kw_only=True)
class ChecklistItem:
    id: str
    day: int
    text: str
    refs: tuple[str, ...] = ()

    REFS: ClassVar[dict[str, str]] = {"refs": "record"}


@dataclass(frozen=True, kw_only=True)
class OnboardingChecklist(Record):
    title: str
    target_role_id: str
    items: tuple[ChecklistItem, ...]

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "target_role_id": "role"}


@dataclass(frozen=True, kw_only=True)
class OnboardingProgress(Record):
    """PERSONAL record: an individual's onboarding progress."""

    employee_id: str
    checklist_id: str
    completed_item_ids: tuple[str, ...]
    as_of: str

    REFS: ClassVar[dict[str, str]] = {
        **Record.REFS,
        "employee_id": "employee",
        "checklist_id": "record",
    }


@dataclass(frozen=True, kw_only=True)
class GlossaryTerm(Record):
    term: str
    definition: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class KnowledgeEntry(Record):
    question: str
    answer: str
    origin: KnowledgeOrigin
    approved_by_id: str
    approved_on: str
    tags: tuple[str, ...] = ()

    REFS: ClassVar[dict[str, str]] = {**Record.REFS, "approved_by_id": "employee"}


# --------------------------------------------------------------------------- #
# Knowledge-gap fixture (NOT part of the searchable knowledge base)
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, kw_only=True)
class TechLeadResponse:
    responder_id: str
    responded_at: str
    text: str


@dataclass(frozen=True, kw_only=True)
class KnowledgeGapScenario:
    """A scripted question the initial KB cannot answer, plus the Tech Lead's
    eventual reply. Released into the KB only by a future approval workflow."""

    id: str
    project_id: str
    synthetic: bool
    question: str
    asked_by_id: str
    routed_to_id: str
    expected_initial_result: str
    context_record_ids: tuple[str, ...]
    answer_fingerprints: tuple[str, ...]
    response: TechLeadResponse
    proposed_kb_entry_id: str
    proposed_kb_tags: tuple[str, ...]
