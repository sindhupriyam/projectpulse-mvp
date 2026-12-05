"""Validated, read-only access to the synthetic knowledge base.

!!! INTERNAL / UNFILTERED !!!

``KnowledgeRepository`` returns every record of every project with NO role or
project filtering. It is the raw material for the Phase 2 authorised service
layer (``projectpulse.core``), which applies:

1. project scoping (deny by default; the persona must be a project member)
2. RBAC resource/action checks from the permission matrix
3. summary substitution (pre-sanitised Summary records or allow-listed fields)

UI code (``app.py``, ``ui/``) must never import this module. This is enforced
by ``tests/test_architecture_guard.py``.

The knowledge-gap fixtures are exposed separately via
:meth:`KnowledgeRepository.knowledge_gap_fixtures` and are NOT part of
:meth:`searchable_records`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from projectpulse.data.loader import SEARCHABLE_COLLECTIONS, Dataset, load_dataset
from projectpulse.data.paths import data_root
from projectpulse.data.validation import _Validator
from projectpulse.models import (
    Employee,
    KnowledgeGapScenario,
    PermissionMatrix,
    Persona,
    ProjectManifest,
    Record,
    Role,
)


class DataValidationError(Exception):
    def __init__(self, issues):
        self.issues = issues
        preview = "\n".join(f"  - {i}" for i in issues[:20])
        more = f"\n  ... and {len(issues) - 20} more" if len(issues) > 20 else ""
        super().__init__(f"synthetic dataset failed validation ({len(issues)} issues):\n{preview}{more}")


class KnowledgeRepository:
    """Unfiltered, validated, immutable view of the dataset (internal use only)."""

    def __init__(self, dataset: Dataset):
        self._ds = dataset
        self._by_id: dict[str, Record] = {
            rec.id: rec for p in dataset.projects.values() for rec in p.records()
        }
        self._by_project_id = {
            p.manifest.id: p for p in dataset.projects.values() if p.manifest
        }

    @classmethod
    def load(cls, root: Path | str | None = None) -> "KnowledgeRepository":
        """Load and validate. Raises :class:`DataValidationError` on any issue."""
        ds = load_dataset(Path(root) if root else data_root())
        issues = _Validator(ds).run()
        if issues:
            raise DataValidationError(issues)
        return cls(ds)

    # -- global ------------------------------------------------------------ #
    @property
    def roles(self) -> dict[str, Role]:
        return dict(self._ds.roles)

    @property
    def employees(self) -> dict[str, Employee]:
        return dict(self._ds.employees)

    @property
    def personas(self) -> tuple[Persona, ...]:
        return self._ds.personas

    @property
    def permission_matrix(self) -> PermissionMatrix:
        assert self._ds.permission_matrix is not None
        return self._ds.permission_matrix

    # -- projects ---------------------------------------------------------- #
    def project_ids(self) -> list[str]:
        return sorted(self._by_project_id)

    def manifest(self, project_id: str) -> ProjectManifest:
        return self._by_project_id[project_id].manifest  # type: ignore[return-value]

    def collection(self, project_id: str, name: str) -> tuple[Record, ...]:
        return self._by_project_id[project_id].collections[name]

    def get(self, record_id: str) -> Record | None:
        return self._by_id.get(record_id)

    def searchable_records(self, project_id: str) -> Iterator[Record]:
        """All records a future retriever may index for one project (pre-RBAC)."""
        project = self._by_project_id[project_id]
        for name in sorted(SEARCHABLE_COLLECTIONS):
            yield from project.collections.get(name, ())

    def knowledge_gap_fixtures(self, project_id: str) -> tuple[KnowledgeGapScenario, ...]:
        """Scripted gap scenarios. Never searchable; consumed by the Phase 6 workflow."""
        return tuple(g for g in self._ds.knowledge_gaps if g.project_id == project_id)
