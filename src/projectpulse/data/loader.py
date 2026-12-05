"""Load the synthetic JSON knowledge base into typed models.

INTERNAL MODULE. It returns *unfiltered* data. Only the service layer
(Phase 2+) may use it, and it applies project scoping and RBAC before anything
reaches a user. The UI must never import ``projectpulse.data`` directly; a test
in ``tests/test_architecture_guard.py`` enforces this.

On-disk layout::

    data/global/{roles,employees,personas,permission_matrix}.json
    data/projects/<slug>/manifest.json + one JSON file per collection
    data/fixtures/knowledge_gaps.json    (NOT part of the searchable KB)

Every file uses the same envelope::

    {"collection": "<name>", "synthetic": true, "notice": "...", "records": [...]}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

from projectpulse.data.schema import SchemaError, parse
from projectpulse.models import (
    SOP,
    ArchitectureDoc,
    DataContract,
    DecisionRecord,
    Employee,
    ExportRule,
    GlossaryTerm,
    Incident,
    KnowledgeEntry,
    KnowledgeGapScenario,
    OnboardingChecklist,
    OnboardingProgress,
    PermissionMatrix,
    Persona,
    Policy,
    ProjectManifest,
    RaciActivity,
    Record,
    ReleaseRecord,
    RiskIssue,
    Role,
    Sprint,
    Summary,
    Transcript,
    WorkItem,
)

#: Project collections, in file name -> model order.
COLLECTIONS: dict[str, type[Record]] = {
    "sops": SOP,
    "policies": Policy,
    "export_rules": ExportRule,
    "raci": RaciActivity,
    "sprints": Sprint,
    "work_items": WorkItem,
    "transcripts": Transcript,
    "architecture_docs": ArchitectureDoc,
    "decision_records": DecisionRecord,
    "risks_issues": RiskIssue,
    "incidents": Incident,
    "data_contracts": DataContract,
    "releases": ReleaseRecord,
    "onboarding_checklists": OnboardingChecklist,
    "onboarding_progress": OnboardingProgress,
    "glossary": GlossaryTerm,
    "kb_entries": KnowledgeEntry,
    "summaries": Summary,
}

#: Collections a future retriever may index (subject to RBAC). The knowledge-gap
#: fixture is deliberately absent: it lives outside data/projects/.
SEARCHABLE_COLLECTIONS: frozenset[str] = frozenset(COLLECTIONS)

GLOBAL_FILES: dict[str, type] = {
    "roles": Role,
    "employees": Employee,
    "personas": Persona,
    "permission_matrix": PermissionMatrix,
}


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    location: str = ""

    def __str__(self) -> str:
        loc = f" [{self.location}]" if self.location else ""
        return f"{self.code}: {self.message}{loc}"


@dataclass
class ProjectData:
    slug: str
    manifest: ProjectManifest | None
    collections: dict[str, tuple[Record, ...]] = field(default_factory=dict)

    @property
    def project_id(self) -> str | None:
        return self.manifest.id if self.manifest else None

    def records(self, include_manifest: bool = True) -> Iterator[Record]:
        if include_manifest and self.manifest is not None:
            yield self.manifest
        for recs in self.collections.values():
            yield from recs


@dataclass
class Dataset:
    root: Path
    roles: dict[str, Role] = field(default_factory=dict)
    employees: dict[str, Employee] = field(default_factory=dict)
    personas: tuple[Persona, ...] = ()
    permission_matrix: PermissionMatrix | None = None
    projects: dict[str, ProjectData] = field(default_factory=dict)
    knowledge_gaps: tuple[KnowledgeGapScenario, ...] = ()
    raw: dict[str, Any] = field(default_factory=dict)  # relative path -> parsed JSON
    load_issues: list[Issue] = field(default_factory=list)


def _read_envelope(path: Path, root: Path, ds: Dataset) -> list[Any] | None:
    rel = path.relative_to(root).as_posix()
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        ds.load_issues.append(Issue("JSON_INVALID", str(exc), rel))
        return None
    ds.raw[rel] = doc
    if not isinstance(doc, dict) or not isinstance(doc.get("records"), list):
        ds.load_issues.append(Issue("SCHEMA", "file must be an envelope with a 'records' list", rel))
        return None
    if doc.get("synthetic") is not True:
        ds.load_issues.append(Issue("NOT_SYNTHETIC", "file envelope must set synthetic: true", rel))
    if not doc.get("notice"):
        ds.load_issues.append(Issue("SCHEMA", "file envelope must carry a synthetic-data notice", rel))
    return doc["records"]


def _parse_records(cls: type, items: list[Any], rel: str, ds: Dataset) -> list[Any]:
    out = []
    for i, item in enumerate(items):
        rid = item.get("id", f"#{i}") if isinstance(item, dict) else f"#{i}"
        try:
            out.append(parse(cls, item, path=f"{rid}"))
        except SchemaError as exc:
            for err in exc.errors:
                ds.load_issues.append(Issue("SCHEMA", err, rel))
    return out


def load_dataset(root: Path) -> Dataset:
    """Load everything under ``root``. Problems are recorded in ``load_issues``;
    records that fail schema parsing are skipped."""
    root = Path(root)
    ds = Dataset(root=root)

    # Global files
    for name, cls in GLOBAL_FILES.items():
        path = root / "global" / f"{name}.json"
        if not path.is_file():
            ds.load_issues.append(Issue("MISSING_FILE", f"global/{name}.json not found"))
            continue
        items = _read_envelope(path, root, ds)
        if items is None:
            continue
        parsed = _parse_records(cls, items, f"global/{name}.json", ds)
        if name == "roles":
            ds.roles = {r.id: r for r in parsed}
        elif name == "employees":
            ds.employees = {e.id: e for e in parsed}
        elif name == "personas":
            ds.personas = tuple(parsed)
        elif name == "permission_matrix":
            if len(parsed) == 1:
                ds.permission_matrix = parsed[0]
            elif items:
                ds.load_issues.append(
                    Issue("SCHEMA", "permission_matrix must contain exactly one record")
                )

    # Projects
    projects_dir = root / "projects"
    for pdir in sorted(p for p in projects_dir.iterdir() if p.is_dir()) if projects_dir.is_dir() else []:
        slug = pdir.name
        manifest_path = pdir / "manifest.json"
        if not manifest_path.is_file():
            ds.load_issues.append(Issue("MISSING_FILE", "manifest.json not found", f"projects/{slug}"))
            continue
        project = ProjectData(slug=slug, manifest=None)
        items = _read_envelope(manifest_path, root, ds)
        if items is not None:
            parsed = _parse_records(ProjectManifest, items, f"projects/{slug}/manifest.json", ds)
            if len(parsed) == 1:
                project.manifest = parsed[0]
            else:
                ds.load_issues.append(
                    Issue("SCHEMA", "manifest.json must contain exactly one manifest",
                          f"projects/{slug}")
                )

        expected = {f"{c}.json" for c in COLLECTIONS} | {"manifest.json"}
        for extra in sorted(p.name for p in pdir.glob("*.json") if p.name not in expected):
            ds.load_issues.append(
                Issue("UNKNOWN_FILE", f"unexpected file {extra}", f"projects/{slug}")
            )

        for cname, cls in COLLECTIONS.items():
            path = pdir / f"{cname}.json"
            rel = f"projects/{slug}/{cname}.json"
            if not path.is_file():
                ds.load_issues.append(Issue("MISSING_FILE", f"{cname}.json not found", f"projects/{slug}"))
                project.collections[cname] = ()
                continue
            items = _read_envelope(path, root, ds)
            project.collections[cname] = tuple(
                _parse_records(cls, items, rel, ds) if items is not None else []
            )
        ds.projects[slug] = project

    # Fixtures (not searchable)
    gaps_path = root / "fixtures" / "knowledge_gaps.json"
    if gaps_path.is_file():
        items = _read_envelope(gaps_path, root, ds)
        if items is not None:
            ds.knowledge_gaps = tuple(
                _parse_records(KnowledgeGapScenario, items, "fixtures/knowledge_gaps.json", ds)
            )

    return ds
