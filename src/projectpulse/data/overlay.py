"""Approved-knowledge overlay: baseline synthetic KB + validated, APPROVED runtime entries (Phase 6).

!!! INTERNAL / UNFILTERED (like ``repository.py``) !!!

``KnowledgeOverlay`` wraps a ``KnowledgeRepository`` and adds the knowledge
entries that the human-approval workflow has published to
``data/runtime/knowledge_entries.json``. Everything else is delegated
unchanged. The generated baseline JSON is never modified.

Only records whose ``status`` is ``APPROVED`` are loaded, and each one is
re-validated on every (re)load. An invalid entry is skipped, never partially
published:

* strict schema parse into ``KnowledgeEntry``;
* the project exists, and the entry's ID does not collide with any baseline record;
* ``kb.entries`` resource, no summary record (summary-only roles therefore get nothing);
* origin ``KNOWLEDGE_GAP``, approver is a project member;
* related records exist in the same project;
* no forbidden content (the synthetic-data validator's patterns: secrets, URLs,
  vault paths, credential-like identifiers ...).

Pending, rejected or unapproved proposals live in the knowledge-gap request
store and are never read here. ``corpus_version`` changes whenever the set of
published entries changes, so retrieval can refresh its derived state.

This is a local demonstration persistence layer, not a production
knowledge-management system.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Iterator

from projectpulse.data.repository import KnowledgeRepository
from projectpulse.data.schema import SchemaError, parse
from projectpulse.data.validation import FORBIDDEN_PATTERNS, _content_strings
from projectpulse.models import KnowledgeEntry, KnowledgeOrigin, Record

RUNTIME_KB_RESOURCE = "kb.entries"


@dataclass(frozen=True)
class OverlayIssue:
    entry_id: str
    code: str


def forbidden_content(texts) -> list[str]:
    """Labels of forbidden-content patterns found in ``texts`` (empty when clean)."""
    found = []
    for t in texts:
        for label, pat in FORBIDDEN_PATTERNS:
            if pat.search(t) and label not in found:
                found.append(label)
    return found


class KnowledgeOverlay:
    def __init__(self, base: KnowledgeRepository, store=None):
        self._base = base
        self._store = store                  # JsonRecordStore("knowledge_entries") or None
        self._entries: dict[str, KnowledgeEntry] = {}
        self.issues: tuple[OverlayIssue, ...] = ()
        self.corpus_version = "baseline"
        self.reload()

    # -- delegation ------------------------------------------------------- #

    def __getattr__(self, name):            # roles, employees, personas, permission_matrix, manifest ...
        return getattr(self._base, name)

    @property
    def base(self) -> KnowledgeRepository:
        return self._base

    def collection(self, project_id: str, name: str) -> tuple[Record, ...]:
        records = self._base.collection(project_id, name)
        if name == "kb_entries":
            extra = tuple(e for e in self._entries.values() if e.project_id == project_id)
            return records + tuple(sorted(extra, key=lambda e: e.id))
        return records

    def get(self, record_id: str) -> Record | None:
        return self._base.get(record_id) or self._entries.get(record_id)

    def searchable_records(self, project_id: str) -> Iterator[Record]:
        yield from self._base.searchable_records(project_id)
        yield from (e for e in self._entries.values() if e.project_id == project_id)

    def runtime_entries(self, project_id: str | None = None) -> tuple[KnowledgeEntry, ...]:
        return tuple(e for e in self._entries.values() if project_id is None or e.project_id == project_id)

    # -- loading ---------------------------------------------------------- #

    def reload(self) -> str:
        """Re-read and re-validate approved runtime entries. Returns the new corpus version."""
        entries, issues = {}, []
        rows = self._store.load() if self._store is not None else []
        for row in rows:
            if row.get("status") != "APPROVED":
                continue
            entry_id = str((row.get("entry") or {}).get("id", "?"))
            entry, code = self._validate(row.get("entry"), entries)
            if entry is None:
                issues.append(OverlayIssue(entry_id, code))
                continue
            entries[entry.id] = entry
        self._entries = entries
        self.issues = tuple(issues)
        digest = hashlib.sha256("|".join(f"{e.id}:{e.version}:{e.updated_at}"
                                         for e in sorted(entries.values(), key=lambda e: e.id)).encode()).hexdigest()
        self.corpus_version = "baseline" if not entries else f"runtime-{digest[:12]}"
        return self.corpus_version

    def validate_entry(self, data: dict) -> tuple[KnowledgeEntry | None, str]:
        """The same checks used on load, for the approval workflow (before anything is written)."""
        return self._validate(data, self._entries)

    def _validate(self, data, published: dict) -> tuple[KnowledgeEntry | None, str]:
        if not isinstance(data, dict):
            return None, "SCHEMA"
        try:
            entry = parse(KnowledgeEntry, data)
        except SchemaError:
            return None, "SCHEMA"
        if entry.project_id not in self._base.project_ids():
            return None, "UNKNOWN_PROJECT"
        if self._base.get(entry.id) is not None or entry.id in published:
            return None, "DUPLICATE_ID"
        if entry.access.resource != RUNTIME_KB_RESOURCE or entry.access.summary_id is not None:
            return None, "ACCESS_METADATA"
        if entry.origin is not KnowledgeOrigin.KNOWLEDGE_GAP or not entry.synthetic:
            return None, "PROVENANCE"
        members = {m.employee_id for m in self._base.manifest(entry.project_id).memberships}
        if entry.approved_by_id not in members:
            return None, "APPROVER_NOT_MEMBER"
        for rid in entry.related_ids:
            rec = self._base.get(rid)
            if rec is None or rec.project_id != entry.project_id:
                return None, "RELATED_RECORD"
        if forbidden_content(_content_strings(entry)):
            return None, "FORBIDDEN_CONTENT"
        return entry, "OK"
