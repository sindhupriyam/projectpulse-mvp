"""Semantic validation of the synthetic knowledge base.

``validate_dataset(root)`` returns a :class:`ValidationReport`. Each problem is an
:class:`Issue` with a stable ``code``, so negative tests can assert the exact
failure. Checks:

=========================  ====================================================
Code                       Meaning
=========================  ====================================================
SCHEMA / JSON_INVALID      Required fields, types, enums, unknown fields
MISSING_FILE/UNKNOWN_FILE  Expected collection files present, no strays
DUPLICATE_ID               IDs are globally unique
DANGLING_REF               A reference does not resolve
CROSS_PROJECT_REF          A reference resolves, but to another project
PROJECT_MISMATCH           Record's project_id differs from its folder's project
NOT_A_MEMBER               Referenced employee is not a member of the project
UNKNOWN_ROLE               Role ID not defined
ROLE_NOT_PROVISIONED       Role used on a project that does not provision it
UNKNOWN_RESOURCE           access.resource not in the permission matrix
PERMISSION_INVALID         Matrix inconsistency (strategy/fields/grants)
PERSONA_INVALID            Persona not backed by membership, or default wrong
RACI_INVALID               Not exactly one A, no R, or role/employee mismatch
SPRINT_INVALID             Sprint / work-item relationship problems
DEPENDENCY_CYCLE           Work-item blocked_by graph has a cycle
GOVERNANCE_INVALID         Approver/authority/policy inconsistencies
EXPORT_COVERAGE            Tier x region x region matrix incomplete
EXPORT_DUPLICATE           Two rules for the same combination
EXPORT_INVALID             Rule internally inconsistent
NOT_SYNTHETIC              synthetic flag missing or false
CLASSIFICATION_INVALID     Classification/sensitivity metadata inconsistent
SOURCE_INVALID             Source metadata not a valid simulated reference
TIMESTAMP_INVALID          Bad ISO-8601 timestamp or updated < created
SUMMARY_MISSING            Summary-strategy record without a summary
SUMMARY_INVALID            Summary not linked correctly to its parent
SUMMARY_LEAK               Restricted term appears in summary-level content
FORBIDDEN_CONTENT          URL, email, secret-like string or real org name
KNOWLEDGE_GAP_LEAK         Gap answer is already present in searchable data
KNOWLEDGE_GAP_INVALID      Gap fixture inconsistent
=========================  ====================================================
"""

from __future__ import annotations

import dataclasses
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterator

from projectpulse.data.loader import (
    COLLECTIONS,
    SEARCHABLE_COLLECTIONS,
    Dataset,
    Issue,
    ProjectData,
    load_dataset,
)
from projectpulse.models import (
    SOP,
    Action,
    DataContract,
    ExportDecision,
    ExportRule,
    KnowledgeEntry,
    OnboardingChecklist,
    OnboardingProgress,
    Policy,
    RaciActivity,
    RaciLetter,
    Record,
    ReleaseRecord,
    ReleaseStatus,
    Sensitivity,
    Classification,
    Sprint,
    SprintState,
    Summary,
    SummaryStrategy,
    WorkItem,
    WorkItemState,
)

# --------------------------------------------------------------------------- #
# Forbidden-content patterns (secrets, real URLs, real organisations)
# --------------------------------------------------------------------------- #

FORBIDDEN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("URL", re.compile(r"(?i)\b(?:https?|ftp)://|\bwww\.")),
    ("corporate domain", re.compile(
        r"(?i)\b[\w-]+\.(?:sharepoint\.com|visualstudio\.com)\b|\bdev\.azure\.com\b"
        r"|\bteams\.microsoft\.com\b")),
    ("email address", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("credential assignment", re.compile(
        r"(?i)\b(?:password|passwd|pwd|api[_-]?key|client[_-]?secret|access[_-]?token"
        r"|personal[_-]?access[_-]?token|pat)\s*[:=]\s*['\"]?[A-Za-z0-9/+_\-]{8,}")),
    ("ADO PAT-like string", re.compile(r"\b[a-z2-7]{52}\b")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("storage connection string", re.compile(r"(?i)AccountKey=|SharedAccessSignature=")),
    ("real organisation name", re.compile(r"(?i)rolls[\s\-]?royce|\bairr\b")),
    # Phase 3 redaction guard: no vault paths, secret-store names, credential-like
    # identifiers or internal file paths in synthetic content (even simulated ones).
    ("vault path", re.compile(r"(?i)\b[a-z][\w.+-]*vault://")),
    ("credential-like identifier", re.compile(
        r"(?i)\b[a-z0-9]+(?:-[a-z0-9]+)+-(?:kv|key|salt|secret|client|breakglass)(?:-[a-z0-9]+)*\b")),
    ("internal file path", re.compile(r"(?i)\b[\w-]+/[\w./-]*\.(?:csv|parquet|json|ya?ml|pem|pfx|key)\b")),
)

ISO_TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SIM_LOCATOR = re.compile(r"^sim://[a-z\-]+/[a-z0-9\-]+/[a-z0-9_\-]+/[A-Za-z0-9.\-]+(#[a-z0-9\-]+)?$")


@dataclass
class ValidationReport:
    issues: list[Issue] = field(default_factory=list)
    counts: dict[str, dict[str, int]] = field(default_factory=dict)
    global_counts: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.issues

    def codes(self) -> set[str]:
        return {i.code for i in self.issues}


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _iter_refs(obj: Any, path: str) -> Iterator[tuple[str, str, str]]:
    """Yield (path, kind, referenced_id) using each dataclass's REFS declaration."""
    refs: dict[str, str] = getattr(type(obj), "REFS", {})
    for f in dataclasses.fields(obj):
        val = getattr(obj, f.name)
        kind = refs.get(f.name)
        if kind:
            for v in val if isinstance(val, tuple) else (val,):
                if v is not None:
                    yield f"{path}.{f.name}", kind, v
        elif dataclasses.is_dataclass(val) and not isinstance(val, type):
            yield from _iter_refs(val, f"{path}.{f.name}")
        elif isinstance(val, tuple):
            for i, item in enumerate(val):
                if dataclasses.is_dataclass(item) and not isinstance(item, type):
                    yield from _iter_refs(item, f"{path}.{f.name}[{i}]")


def _strings(obj: Any) -> Iterator[str]:
    """All string values inside a dataclass / JSON structure."""
    if isinstance(obj, str):
        yield obj
    elif dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        for f in dataclasses.fields(obj):
            yield from _strings(getattr(obj, f.name))
    elif isinstance(obj, (list, tuple)):
        for x in obj:
            yield from _strings(x)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)


def _content_strings(rec: Record) -> Iterator[str]:
    """String content of a record excluding the access-metadata itself."""
    for f in dataclasses.fields(rec):
        if f.name == "access":
            continue
        yield from _strings(getattr(rec, f.name))


def _parse_ts(value: str) -> datetime | None:
    if not ISO_TS.match(value):
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def _parse_date(value: str) -> date | None:
    if not ISO_DATE.match(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


# --------------------------------------------------------------------------- #
# Validator
# --------------------------------------------------------------------------- #


class _Validator:
    def __init__(self, ds: Dataset):
        self.ds = ds
        self.issues: list[Issue] = list(ds.load_issues)
        self.matrix = {r.id: r for r in ds.permission_matrix.resources} if ds.permission_matrix else {}
        # record id -> (project slug, record)
        self.index: dict[str, tuple[str, Record]] = {}
        # project_id -> {employee_id: role_id}
        self.members: dict[str, dict[str, str]] = {}
        self.project_by_id: dict[str, ProjectData] = {}

    def err(self, code: str, message: str, location: str = "") -> None:
        self.issues.append(Issue(code, message, location))

    # -- orchestration ----------------------------------------------------- #

    def run(self) -> list[Issue]:
        self.check_unique_ids()
        self.check_synthetic_flags()
        self.check_roles_and_employees()
        self.check_permission_matrix()
        for project in self.ds.projects.values():
            self.check_manifest(project)
        for project in self.ds.projects.values():
            self.check_project_records(project)
        self.check_personas()
        self.check_summary_allowlist_fields()
        self.check_knowledge_gaps()
        self.check_forbidden_content()
        return self.issues

    # -- identity ---------------------------------------------------------- #

    def check_unique_ids(self) -> None:
        seen: dict[str, str] = {}

        def register(rid: str, loc: str) -> None:
            if rid in seen:
                self.err("DUPLICATE_ID", f"id '{rid}' also defined in {seen[rid]}", loc)
            else:
                seen[rid] = loc

        for rel, doc in sorted(self.ds.raw.items()):
            for rec in doc.get("records", []) if isinstance(doc, dict) else []:
                if isinstance(rec, dict) and isinstance(rec.get("id"), str):
                    register(rec["id"], rel)
        for project in self.ds.projects.values():
            if project.manifest:
                for auth in project.manifest.governance:
                    register(auth.id, f"projects/{project.slug}/manifest.json")
            for chk in project.collections.get("onboarding_checklists", ()):
                for item in chk.items:
                    register(item.id, f"projects/{project.slug}/onboarding_checklists.json")
        if self.ds.permission_matrix:
            for res in self.ds.permission_matrix.resources:
                register(res.id, "global/permission_matrix.json")

        for project in self.ds.projects.values():
            for rec in project.records():
                self.index.setdefault(rec.id, (project.slug, rec))
            if project.manifest:
                self.project_by_id[project.manifest.id] = project

    def check_synthetic_flags(self) -> None:
        def chk(obj: Any, loc: str) -> None:
            if getattr(obj, "synthetic", None) is not True:
                self.err("NOT_SYNTHETIC", f"{getattr(obj, 'id', obj)} is not flagged synthetic", loc)

        for r in self.ds.roles.values():
            chk(r, "global/roles.json")
        for e in self.ds.employees.values():
            chk(e, "global/employees.json")
        for p in self.ds.personas:
            chk(p, "global/personas.json")
        if self.ds.permission_matrix:
            chk(self.ds.permission_matrix, "global/permission_matrix.json")
        for project in self.ds.projects.values():
            for rec in project.records():
                chk(rec, f"projects/{project.slug}")
        for g in self.ds.knowledge_gaps:
            chk(g, "fixtures/knowledge_gaps.json")

    # -- global entities --------------------------------------------------- #

    def check_roles_and_employees(self) -> None:
        codes = Counter(r.code for r in self.ds.roles.values())
        for code, n in codes.items():
            if n > 1:
                self.err("DUPLICATE_ID", f"role code '{code}' used {n} times", "global/roles.json")
        for e in self.ds.employees.values():
            if e.primary_role_id not in self.ds.roles:
                self.err("UNKNOWN_ROLE", f"{e.id}.primary_role_id '{e.primary_role_id}'", "global/employees.json")
            if e.manager_id is not None and e.manager_id not in self.ds.employees:
                self.err("DANGLING_REF", f"{e.id}.manager_id '{e.manager_id}'", "global/employees.json")
            if e.manager_id == e.id:
                self.err("DANGLING_REF", f"{e.id} cannot manage themselves", "global/employees.json")

    def check_permission_matrix(self) -> None:
        loc = "global/permission_matrix.json"
        if not self.ds.permission_matrix:
            self.err("MISSING_FILE", "permission matrix not loaded", loc)
            return
        for res in self.ds.permission_matrix.resources:
            for role_id, actions in res.grants.items():
                if role_id not in self.ds.roles:
                    self.err("UNKNOWN_ROLE", f"{res.id} grants to unknown role '{role_id}'", loc)
                if not actions:
                    self.err("PERMISSION_INVALID", f"{res.id}.{role_id} has an empty grant; omit the role instead", loc)
                if len(set(actions)) != len(actions):
                    self.err("PERMISSION_INVALID", f"{res.id}.{role_id} repeats an action", loc)
                if Action.READ_SUMMARY in actions and res.summary_strategy is SummaryStrategy.NONE:
                    self.err("PERMISSION_INVALID", f"{res.id} grants read_summary but has no summary strategy", loc)
                if Action.READ_FULL in actions and Action.READ_SUMMARY in actions:
                    self.err("PERMISSION_INVALID", f"{res.id}.{role_id} has both read_full and read_summary", loc)
            if res.summary_strategy is SummaryStrategy.FIELD_ALLOWLIST and not res.summary_fields:
                self.err("PERMISSION_INVALID", f"{res.id} uses FIELD_ALLOWLIST without summary_fields", loc)
            if res.summary_strategy is not SummaryStrategy.FIELD_ALLOWLIST and res.summary_fields:
                self.err("PERMISSION_INVALID", f"{res.id} lists summary_fields but strategy is {res.summary_strategy.value}", loc)

    # -- project manifest -------------------------------------------------- #

    def check_manifest(self, project: ProjectData) -> None:
        m = project.manifest
        loc = f"projects/{project.slug}/manifest.json"
        if m is None:
            return
        if m.project_id != m.id:
            self.err("PROJECT_MISMATCH", f"manifest project_id '{m.project_id}' != id '{m.id}'", loc)
        if m.slug != project.slug:
            self.err("PROJECT_MISMATCH", f"manifest slug '{m.slug}' != folder '{project.slug}'", loc)
        for rid in m.provisioned_role_ids:
            if rid not in self.ds.roles:
                self.err("UNKNOWN_ROLE", f"provisioned role '{rid}'", loc)
        members: dict[str, str] = {}
        for ms in m.memberships:
            if ms.employee_id not in self.ds.employees:
                self.err("DANGLING_REF", f"membership employee '{ms.employee_id}'", loc)
            if ms.role_id not in self.ds.roles:
                self.err("UNKNOWN_ROLE", f"membership role '{ms.role_id}'", loc)
            elif ms.role_id not in m.provisioned_role_ids:
                self.err("ROLE_NOT_PROVISIONED", f"{ms.employee_id} holds {ms.role_id}, not provisioned on {m.id}", loc)
            if ms.employee_id in members:
                self.err("DUPLICATE_ID", f"employee '{ms.employee_id}' has two memberships", loc)
            members[ms.employee_id] = ms.role_id
            if _parse_date(ms.joined_on) is None:
                self.err("TIMESTAMP_INVALID", f"joined_on '{ms.joined_on}'", loc)
        self.members[m.id] = members
        for tier_id, n in Counter(t.id for t in m.data_tiers).items():
            if n > 1:
                self.err("DUPLICATE_ID", f"data tier '{tier_id}' repeated", loc)
        if len(set(m.regions)) != len(m.regions):
            self.err("DUPLICATE_ID", "regions repeated", loc)

    def check_governance(self, project: ProjectData) -> None:
        m = project.manifest
        loc = f"projects/{project.slug}/manifest.json"
        members = self.members.get(m.id, {})
        for auth in m.governance:
            role = members.get(auth.approver_id)
            if role is None:
                self.err("NOT_A_MEMBER", f"{auth.id} approver '{auth.approver_id}' not a member of {m.id}", loc)
            elif role != auth.approver_role_id:
                self.err("GOVERNANCE_INVALID", f"{auth.id} approver holds {role}, expected {auth.approver_role_id}", loc)
            if auth.sla_hours <= 0:
                self.err("GOVERNANCE_INVALID", f"{auth.id} sla_hours must be positive", loc)
            self._resolve_record(project, auth.reference_id, f"{auth.id}.reference_id", loc)

    # -- project records --------------------------------------------------- #

    def check_project_records(self, project: ProjectData) -> None:
        m = project.manifest
        if m is None:
            return
        self.check_governance(project)
        loc_base = f"projects/{project.slug}"
        members = self.members.get(m.id, {})

        for cname, recs in [("manifest", (m,))] + list(project.collections.items()):
            loc = f"{loc_base}/{cname}.json"
            for rec in recs:
                self.check_common(project, rec, loc)
                for path, kind, ref in _iter_refs(rec, rec.id):
                    if kind == "record":
                        self._resolve_record(project, ref, path, loc)
                    elif kind == "employee":
                        if ref not in self.ds.employees:
                            self.err("DANGLING_REF", f"{path} -> employee '{ref}'", loc)
                        elif ref not in members:
                            self.err("NOT_A_MEMBER", f"{path} -> '{ref}' is not a member of {m.id}", loc)
                    elif kind == "role" and ref not in self.ds.roles:
                        self.err("UNKNOWN_ROLE", f"{path} -> '{ref}'", loc)

        col = project.collections
        self.check_summaries(project, col.get("summaries", ()))
        self.check_raci(project, col.get("raci", ()))
        self.check_sprints_and_work_items(project, col.get("sprints", ()), col.get("work_items", ()))
        self.check_policies(project, col.get("policies", ()), col.get("sops", ()))
        self.check_export_rules(project, col.get("export_rules", ()))
        self.check_releases(project, col.get("releases", ()))
        self.check_kb(project, col.get("kb_entries", ()))
        self.check_onboarding(project, col.get("onboarding_checklists", ()), col.get("onboarding_progress", ()))
        self.check_data_contracts(project, col.get("data_contracts", ()))

    def _resolve_record(self, project: ProjectData, ref: str, path: str, loc: str) -> Record | None:
        hit = self.index.get(ref)
        if hit is None:
            self.err("DANGLING_REF", f"{path} -> '{ref}' does not exist", loc)
            return None
        slug, rec = hit
        if slug != project.slug:
            self.err("CROSS_PROJECT_REF", f"{path} -> '{ref}' belongs to project '{slug}'", loc)
            return None
        return rec

    def check_common(self, project: ProjectData, rec: Record, loc: str) -> None:
        m = project.manifest
        if rec.project_id != m.id:
            self.err("PROJECT_MISMATCH", f"{rec.id}.project_id '{rec.project_id}' in folder of {m.id}", loc)
        # Source metadata
        src = rec.source
        expected_doc = rec.summarises_id if isinstance(rec, Summary) else rec.id
        if src.document_id != expected_doc:
            self.err("SOURCE_INVALID", f"{rec.id}.source.document_id '{src.document_id}' != '{expected_doc}'", loc)
        if not SIM_LOCATOR.match(src.locator):
            self.err("SOURCE_INVALID", f"{rec.id}.source.locator '{src.locator}' is not a sim:// reference", loc)
        elif f"/{project.slug}/" not in src.locator:
            self.err("SOURCE_INVALID", f"{rec.id}.source.locator does not point into project '{project.slug}'", loc)
        # Access metadata
        res = self.matrix.get(rec.access.resource)
        if res is None:
            self.err("UNKNOWN_RESOURCE", f"{rec.id}.access.resource '{rec.access.resource}'", loc)
        # Classification
        if rec.sensitivity is Sensitivity.PERSONAL and rec.classification is Classification.INTERNAL:
            self.err("CLASSIFICATION_INVALID", f"{rec.id} is PERSONAL but classified INTERNAL", loc)
        if rec.access.restricted_terms and rec.classification is Classification.INTERNAL:
            self.err("CLASSIFICATION_INVALID", f"{rec.id} declares restricted terms but is INTERNAL", loc)
        # Summary linkage requirement
        if (
            res is not None
            and res.summary_strategy is SummaryStrategy.SUMMARY_RECORD
            and not isinstance(rec, Summary)
            and rec.access.summary_id is None
        ):
            self.err("SUMMARY_MISSING", f"{rec.id} uses {res.id} (summary-record strategy) but has no summary_id", loc)
        # Timestamps
        c, u = _parse_ts(rec.created_at), _parse_ts(rec.updated_at)
        if c is None or u is None:
            self.err("TIMESTAMP_INVALID", f"{rec.id} created/updated must be YYYY-MM-DDTHH:MM:SSZ", loc)
        elif u < c:
            self.err("TIMESTAMP_INVALID", f"{rec.id} updated_at precedes created_at", loc)

    def check_summaries(self, project: ProjectData, summaries: tuple[Summary, ...]) -> None:
        loc = f"projects/{project.slug}/summaries.json"
        restricted_terms = {
            t.lower(): r.id
            for r in project.records()
            for t in r.access.restricted_terms
        }
        summarised: set[str] = set()
        for s in summaries:
            parent_hit = self.index.get(s.summarises_id)
            if parent_hit is None or parent_hit[0] != project.slug:
                continue  # already reported by reference checks
            parent = parent_hit[1]
            summarised.add(parent.id)
            if parent.access.summary_id != s.id:
                self.err("SUMMARY_INVALID", f"{s.id} summarises {parent.id} but parent points to '{parent.access.summary_id}'", loc)
            if s.access.resource != parent.access.resource:
                self.err("SUMMARY_INVALID", f"{s.id} resource differs from parent {parent.id}", loc)
            if s.access.summary_id is not None or s.access.restricted_terms:
                self.err("SUMMARY_INVALID", f"{s.id} must not carry its own summary_id/restricted_terms", loc)
            if s.classification is Classification.RESTRICTED:
                self.err("CLASSIFICATION_INVALID", f"summary {s.id} must not be RESTRICTED", loc)
            text = s.text.lower()
            for term, owner in restricted_terms.items():
                if term in text:
                    self.err("SUMMARY_LEAK", f"{s.id} contains restricted term from {owner}", loc)
        for rec in project.records():
            sid = rec.access.summary_id
            if sid is not None and not isinstance(rec, Summary):
                target = self.index.get(sid)
                if target is not None and not isinstance(target[1], Summary):
                    self.err("SUMMARY_INVALID", f"{rec.id}.access.summary_id '{sid}' is not a Summary", f"projects/{project.slug}")

    def check_summary_allowlist_fields(self) -> None:
        used: dict[str, set[type]] = defaultdict(set)
        for project in self.ds.projects.values():
            for rec in project.records():
                used[rec.access.resource].add(type(rec))
        for res in self.matrix.values():
            if res.summary_strategy is not SummaryStrategy.FIELD_ALLOWLIST:
                continue
            for cls in used.get(res.id, ()):
                names = {f.name for f in dataclasses.fields(cls)}
                for fname in res.summary_fields:
                    if fname not in names:
                        self.err("PERMISSION_INVALID", f"{res.id} summary field '{fname}' not on {cls.__name__}", "global/permission_matrix.json")
        # Restricted terms must not appear in allow-listed fields
        for project in self.ds.projects.values():
            for rec in project.records():
                res = self.matrix.get(rec.access.resource)
                if not res or res.summary_strategy is not SummaryStrategy.FIELD_ALLOWLIST:
                    continue
                for fname in res.summary_fields:
                    for s in _strings(getattr(rec, fname, None)):
                        for term in rec.access.restricted_terms:
                            if term.lower() in s.lower():
                                self.err("SUMMARY_LEAK", f"{rec.id}.{fname} exposes a restricted term at summary level", f"projects/{project.slug}")

    def check_raci(self, project: ProjectData, acts: tuple[RaciActivity, ...]) -> None:
        loc = f"projects/{project.slug}/raci.json"
        members = self.members.get(project.manifest.id, {})
        for act in acts:
            letters = Counter(a.letter for a in act.assignments)
            if letters[RaciLetter.A] != 1:
                self.err("RACI_INVALID", f"{act.id} must have exactly one Accountable (has {letters[RaciLetter.A]})", loc)
            if letters[RaciLetter.R] < 1:
                self.err("RACI_INVALID", f"{act.id} must have at least one Responsible", loc)
            pairs = Counter((a.letter, a.employee_id) for a in act.assignments)
            for (letter, emp), n in pairs.items():
                if n > 1:
                    self.err("RACI_INVALID", f"{act.id} repeats {letter.value} for {emp}", loc)
            for a in act.assignments:
                held = members.get(a.employee_id)
                if held is not None and held != a.role_id:
                    self.err("RACI_INVALID", f"{act.id}: {a.employee_id} assigned as {a.role_id} but holds {held}", loc)

    def check_sprints_and_work_items(self, project: ProjectData, sprints: tuple[Sprint, ...], items: tuple[WorkItem, ...]) -> None:
        loc = f"projects/{project.slug}"
        m = project.manifest
        sprint_ids = {s.id for s in sprints}
        current = [s for s in sprints if s.state is SprintState.CURRENT]
        if len(current) != 1:
            self.err("SPRINT_INVALID", f"{m.id} must have exactly one CURRENT sprint (has {len(current)})", loc)
        elif current[0].id != m.current_sprint_id:
            self.err("SPRINT_INVALID", f"manifest current_sprint_id '{m.current_sprint_id}' != CURRENT sprint '{current[0].id}'", loc)
        for s in sprints:
            start, end = _parse_date(s.start_date), _parse_date(s.end_date)
            if start is None or end is None or end <= start:
                self.err("SPRINT_INVALID", f"{s.id} has invalid start/end dates", loc)
            if str(s.number) not in s.iteration_path:
                self.err("SPRINT_INVALID", f"{s.id} iteration_path does not include sprint number", loc)

        by_id = {w.id: w for w in items}
        ado_ids = Counter(w.ado_id for w in items)
        for ado, n in ado_ids.items():
            if n > 1:
                self.err("DUPLICATE_ID", f"ADO id {ado} used {n} times in {m.id}", loc)
        for w in items:
            if w.id != f"WI-{w.ado_id}":
                self.err("SPRINT_INVALID", f"{w.id} does not match ado_id {w.ado_id}", loc)
            if w.sprint_id not in sprint_ids and w.sprint_id in self.index:
                self.err("SPRINT_INVALID", f"{w.id}.sprint_id '{w.sprint_id}' is not a sprint of {m.id}", loc)
            if w.state is WorkItemState.BLOCKED and not (w.blocked_reason or w.blocked_by):
                self.err("SPRINT_INVALID", f"{w.id} is Blocked without blocked_reason or blocked_by", loc)
            if w.state is not WorkItemState.BLOCKED and w.blocked_reason:
                self.err("SPRINT_INVALID", f"{w.id} has blocked_reason but state is {w.state.value}", loc)
            if w.story_points is not None and w.story_points < 0:
                self.err("SPRINT_INVALID", f"{w.id} has negative story points", loc)
            if w.id in w.blocked_by:
                self.err("DEPENDENCY_CYCLE", f"{w.id} is blocked by itself", loc)
            for dep in w.blocked_by:
                if dep in self.index and dep not in by_id and self.index[dep][0] == project.slug:
                    self.err("SPRINT_INVALID", f"{w.id}.blocked_by '{dep}' is not a work item", loc)
            if w.parent_id and w.parent_id in self.index and w.parent_id not in by_id and self.index[w.parent_id][0] == project.slug:
                self.err("SPRINT_INVALID", f"{w.id}.parent_id '{w.parent_id}' is not a work item", loc)
            if w.parent_id and w.parent_id in by_id and by_id[w.parent_id].sprint_id != w.sprint_id:
                self.err("SPRINT_INVALID", f"{w.id} is in a different sprint from its parent", loc)

        # Cycle detection on blocked_by (+ parent links) with iterative DFS
        graph = {w.id: [d for d in w.blocked_by if d in by_id] for w in items}
        WHITE, GREY, BLACK = 0, 1, 2
        colour = dict.fromkeys(graph, WHITE)
        for start in sorted(graph):
            if colour[start] != WHITE:
                continue
            stack: list[tuple[str, Iterator[str]]] = [(start, iter(graph[start]))]
            colour[start] = GREY
            while stack:
                node, it = stack[-1]
                nxt = next(it, None)
                if nxt is None:
                    colour[node] = BLACK
                    stack.pop()
                elif colour[nxt] == GREY:
                    cycle = [n for n, _ in stack] + [nxt]
                    self.err("DEPENDENCY_CYCLE", " -> ".join(cycle[cycle.index(nxt):]), loc)
                elif colour[nxt] == WHITE:
                    colour[nxt] = GREY
                    stack.append((nxt, iter(graph[nxt])))

    def check_policies(self, project: ProjectData, policies: tuple[Policy, ...], sops: tuple[SOP, ...]) -> None:
        loc = f"projects/{project.slug}/policies.json"
        m = project.manifest
        auths = {a.id: a for a in m.governance}
        tiers = {t.id for t in m.data_tiers}
        for p in policies:
            for t in p.applies_to_tiers:
                if t not in tiers:
                    self.err("GOVERNANCE_INVALID", f"{p.id} applies to unknown tier '{t}'", loc)
            if p.approval_authority_id is None:
                if p.approver_id or p.sla_hours:
                    self.err("GOVERNANCE_INVALID", f"{p.id} names an approver/SLA without an approval authority", loc)
                continue
            auth = auths.get(p.approval_authority_id)
            if auth is None:
                self.err("GOVERNANCE_INVALID", f"{p.id} authority '{p.approval_authority_id}' not in manifest governance", loc)
                continue
            if p.approver_id != auth.approver_id or p.sla_hours != auth.sla_hours:
                self.err("GOVERNANCE_INVALID", f"{p.id} approver/SLA disagree with authority {auth.id}", loc)
        sop_loc = f"projects/{project.slug}/sops.json"
        for s in sops:
            if (s.approver_id is None) != (s.sla_hours is None):
                self.err("GOVERNANCE_INVALID", f"{s.id} must give both approver_id and sla_hours, or neither", sop_loc)

    def check_export_rules(self, project: ProjectData, rules: tuple[ExportRule, ...]) -> None:
        loc = f"projects/{project.slug}/export_rules.json"
        m = project.manifest
        tiers = [t.id for t in m.data_tiers]
        regions = list(m.regions)
        auths = {a.id: a for a in m.governance}
        seen: dict[tuple[str, str, str], str] = {}
        for r in rules:
            key = (r.data_tier, r.source_region, r.target_region)
            if key in seen:
                self.err("EXPORT_DUPLICATE", f"{r.id} duplicates {seen[key]} for {key}", loc)
            else:
                seen[key] = r.id
            if r.data_tier not in tiers or r.source_region not in regions or r.target_region not in regions:
                self.err("EXPORT_INVALID", f"{r.id} uses tier/region outside the manifest: {key}", loc)
            policy_hit = self.index.get(r.policy_id)
            if policy_hit and policy_hit[0] == project.slug and not isinstance(policy_hit[1], Policy):
                self.err("EXPORT_INVALID", f"{r.id}.policy_id '{r.policy_id}' is not a policy", loc)
            elif policy_hit and isinstance(policy_hit[1], Policy) and r.data_tier not in policy_hit[1].applies_to_tiers:
                self.err("EXPORT_INVALID", f"{r.id} cites {r.policy_id}, which does not cover tier {r.data_tier}", loc)
            if r.decision is ExportDecision.APPROVAL_REQUIRED:
                auth = auths.get(r.approval_authority_id or "")
                if auth is None or r.approver_id is None or r.sla_hours is None:
                    self.err("EXPORT_INVALID", f"{r.id} APPROVAL_REQUIRED needs authority, approver and SLA", loc)
                elif r.approver_id != auth.approver_id or r.sla_hours != auth.sla_hours:
                    self.err("EXPORT_INVALID", f"{r.id} approver/SLA disagree with authority {auth.id}", loc)
            else:
                if r.approval_authority_id or r.approver_id or r.sla_hours is not None:
                    self.err("EXPORT_INVALID", f"{r.id} is {r.decision.value} but names an approver/SLA", loc)
        for t in tiers:
            for s in regions:
                for d in regions:
                    if (t, s, d) not in seen:
                        self.err("EXPORT_COVERAGE", f"no rule for tier={t} source={s} target={d}", loc)

    def check_releases(self, project: ProjectData, releases: tuple[ReleaseRecord, ...]) -> None:
        loc = f"projects/{project.slug}/releases.json"
        for r in releases:
            ref = self.index.get(r.approval_reference_id)
            if ref and not isinstance(ref[1], SOP):
                self.err("GOVERNANCE_INVALID", f"{r.id} approval reference must be an SOP", loc)
            if r.status is ReleaseStatus.PENDING_APPROVAL:
                if r.approved_by_id is not None or r.released_on is not None:
                    self.err("GOVERNANCE_INVALID", f"{r.id} is PENDING_APPROVAL but records an approval/release date", loc)
            elif r.approved_by_id is None or r.released_on is None:
                self.err("GOVERNANCE_INVALID", f"{r.id} is {r.status.value} without approver and release date", loc)
            if ref and isinstance(ref[1], SOP) and r.approved_by_id and ref[1].approver_id != r.approved_by_id:
                self.err("GOVERNANCE_INVALID", f"{r.id} approved by someone other than {ref[1].id}'s approver", loc)

    def _role_has_action(self, role_id: str | None, action: Action) -> bool:
        return any(action in res.grants.get(role_id or "", ()) for res in self.matrix.values())

    def check_kb(self, project: ProjectData, entries: tuple[KnowledgeEntry, ...]) -> None:
        loc = f"projects/{project.slug}/kb_entries.json"
        members = self.members.get(project.manifest.id, {})
        for e in entries:
            role = members.get(e.approved_by_id)
            if role and not self._role_has_action(role, Action.APPROVE_KB_UPDATE):
                self.err("GOVERNANCE_INVALID", f"{e.id} approved by {e.approved_by_id} ({role}), which lacks approve_kb_update", loc)

    def check_onboarding(self, project: ProjectData, checklists: tuple[OnboardingChecklist, ...], progress: tuple[OnboardingProgress, ...]) -> None:
        loc = f"projects/{project.slug}"
        prov = set(project.manifest.provisioned_role_ids)
        items_by_chk = {c.id: {i.id for i in c.items} for c in checklists}
        for c in checklists:
            if c.target_role_id in self.ds.roles and c.target_role_id not in prov:
                self.err("ROLE_NOT_PROVISIONED", f"{c.id} targets {c.target_role_id}, not provisioned", loc)
            for i in c.items:
                if i.day < 1:
                    self.err("SCHEMA", f"{i.id} day must be >= 1", loc)
        for p in progress:
            if p.sensitivity is not Sensitivity.PERSONAL:
                self.err("CLASSIFICATION_INVALID", f"{p.id} onboarding progress must be PERSONAL", loc)
            allowed = items_by_chk.get(p.checklist_id, set())
            for item in p.completed_item_ids:
                if item not in allowed:
                    self.err("DANGLING_REF", f"{p.id} completed item '{item}' not in {p.checklist_id}", loc)

    def check_data_contracts(self, project: ProjectData, contracts: tuple[DataContract, ...]) -> None:
        loc = f"projects/{project.slug}/data_contracts.json"
        m = project.manifest
        tiers = {t.id for t in m.data_tiers}
        for c in contracts:
            if c.data_tier not in tiers:
                self.err("GOVERNANCE_INVALID", f"{c.id} data_tier '{c.data_tier}' not in manifest", loc)
            if c.region not in m.regions:
                self.err("GOVERNANCE_INVALID", f"{c.id} region '{c.region}' not in manifest", loc)
            if any(f.pii for f in c.fields) and c.sensitivity is Sensitivity.STANDARD:
                self.err("CLASSIFICATION_INVALID", f"{c.id} has PII fields but sensitivity STANDARD", loc)

    # -- personas ---------------------------------------------------------- #

    def check_personas(self) -> None:
        loc = "global/personas.json"
        defaults = [p for p in self.ds.personas if p.is_default]
        if len(defaults) != 1:
            self.err("PERSONA_INVALID", f"exactly one default persona required (found {len(defaults)})", loc)
        covered: set[tuple[str, str]] = set()
        for p in self.ds.personas:
            if p.project_id not in self.project_by_id:
                self.err("DANGLING_REF", f"{p.id}.project_id '{p.project_id}'", loc)
                continue
            if p.employee_id not in self.ds.employees:
                self.err("DANGLING_REF", f"{p.id}.employee_id '{p.employee_id}'", loc)
                continue
            held = self.members.get(p.project_id, {}).get(p.employee_id)
            if held is None:
                self.err("NOT_A_MEMBER", f"{p.id}: {p.employee_id} is not a member of {p.project_id}", loc)
            elif held != p.role_id:
                self.err("PERSONA_INVALID", f"{p.id}: {p.employee_id} holds {held} on {p.project_id}, not {p.role_id}", loc)
            covered.add((p.project_id, p.role_id))
        for pid, project in self.project_by_id.items():
            for rid in project.manifest.provisioned_role_ids:
                if (pid, rid) not in covered:
                    self.err("PERSONA_INVALID", f"no demo persona for {rid} on {pid}", loc)

    # -- knowledge gap ----------------------------------------------------- #

    def check_knowledge_gaps(self) -> None:
        loc = "fixtures/knowledge_gaps.json"
        for g in self.ds.knowledge_gaps:
            project = self.project_by_id.get(g.project_id)
            if project is None:
                self.err("DANGLING_REF", f"{g.id}.project_id '{g.project_id}'", loc)
                continue
            members = self.members.get(g.project_id, {})
            if g.asked_by_id not in members:
                self.err("NOT_A_MEMBER", f"{g.id}.asked_by_id '{g.asked_by_id}'", loc)
            for emp in (g.routed_to_id, g.response.responder_id):
                if emp not in members:
                    self.err("NOT_A_MEMBER", f"{g.id} responder '{emp}'", loc)
                elif not self._role_has_action(members[emp], Action.APPROVE_KB_UPDATE):
                    self.err("KNOWLEDGE_GAP_INVALID", f"{g.id} routed to {emp}, who cannot approve KB updates", loc)
            for rid in g.context_record_ids:
                self._resolve_record(project, rid, f"{g.id}.context_record_ids", loc)
            if g.proposed_kb_entry_id in self.index:
                self.err("KNOWLEDGE_GAP_LEAK", f"{g.id} proposed KB entry '{g.proposed_kb_entry_id}' already exists", loc)
            if g.expected_initial_result != "NO_KB_MATCH":
                self.err("KNOWLEDGE_GAP_INVALID", f"{g.id} expected_initial_result must be NO_KB_MATCH", loc)
            if not g.answer_fingerprints:
                self.err("KNOWLEDGE_GAP_INVALID", f"{g.id} needs answer_fingerprints", loc)
            searchable = [
                s.lower()
                for cname in SEARCHABLE_COLLECTIONS
                for rec in project.collections.get(cname, ())
                for s in _content_strings(rec)
            ]
            for fp in g.answer_fingerprints:
                if fp.lower() not in g.response.text.lower():
                    self.err("KNOWLEDGE_GAP_INVALID", f"{g.id} fingerprint '{fp}' not in its own response", loc)
                if any(fp.lower() in s for s in searchable):
                    self.err("KNOWLEDGE_GAP_LEAK", f"{g.id} answer fingerprint '{fp}' already in searchable data", loc)

    # -- content hygiene --------------------------------------------------- #

    def check_forbidden_content(self) -> None:
        for rel, doc in sorted(self.ds.raw.items()):
            for s in _strings(doc):
                for label, pat in FORBIDDEN_PATTERNS:
                    if pat.search(s):
                        snippet = s if len(s) <= 60 else s[:57] + "..."
                        self.err("FORBIDDEN_CONTENT", f"{label}: {snippet!r}", rel)


def validate_dataset(root: Path | str) -> ValidationReport:
    ds = load_dataset(Path(root))
    issues = _Validator(ds).run()
    counts = {
        slug: {"manifest": 1 if p.manifest else 0, **{c: len(p.collections.get(c, ())) for c in COLLECTIONS}}
        for slug, p in ds.projects.items()
    }
    global_counts = {
        "roles": len(ds.roles),
        "employees": len(ds.employees),
        "personas": len(ds.personas),
        "permission_resources": len(ds.permission_matrix.resources) if ds.permission_matrix else 0,
        "knowledge_gap_fixtures": len(ds.knowledge_gaps),
    }
    return ValidationReport(issues=issues, counts=counts, global_counts=global_counts)
