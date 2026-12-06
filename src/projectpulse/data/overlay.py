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
* a record-level ``allowed_role_ids`` list that is non-empty and no wider than the
  visibility DERIVED from the entry's source records and content (``derive_visibility``),
  and a classification no lower than its sources' (restricted publication, Phase 6);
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
import re
from dataclasses import dataclass
from typing import Iterator

from projectpulse.data.repository import KnowledgeRepository
from projectpulse.data.schema import SchemaError, parse
from projectpulse.data.validation import FORBIDDEN_PATTERNS, _content_strings
from projectpulse.models import Action, Classification, KnowledgeEntry, KnowledgeOrigin, Record, RiskIssue

RUNTIME_KB_RESOURCE = "kb.entries"
CLASS_ORDER = (Classification.INTERNAL, Classification.CONFIDENTIAL, Classification.RESTRICTED)
_REF_RE = re.compile(r"\b[A-Z]{2,6}(?:-[A-Z0-9]{1,8}){1,4}\b")


@dataclass(frozen=True)
class Visibility:
    """Conservatively derived visibility of a proposed runtime knowledge entry."""
    allowed_role_ids: tuple[str, ...]
    classification: Classification
    content_sources: tuple[str, ...]      # records whose content the entry may restate: READ_FULL required
    context_only: tuple[str, ...]         # tracker records (risks/issues): any authorised view required
    excluded_role_ids: tuple[str, ...]    # kb.entries readers on this project who are NOT allowed

    def as_dict(self) -> dict:
        return {"allowed_role_ids": list(self.allowed_role_ids), "classification": self.classification.value,
                "content_sources": list(self.content_sources), "context_only": list(self.context_only),
                "excluded_role_ids": list(self.excluded_role_ids)}


def _readers(matrix: dict, rec: Record, *, any_view: bool) -> set[str]:
    """Roles that may see ``rec`` in FULL (or, with ``any_view``, in any authorised form)."""
    res = matrix.get(rec.access.resource)
    if res is None:
        return set()
    out = set()
    for role, acts in res.grants.items():
        if Action.READ_FULL in acts:
            out.add(role)
        elif any_view and Action.READ_SUMMARY in acts and res.summary_strategy.value == "FIELD_ALLOWLIST" \
                and rec.classification is not Classification.RESTRICTED:
            out.add(role)
    if rec.access.allowed_role_ids:
        out &= set(rec.access.allowed_role_ids)
    return out


def derive_visibility(repo, project_id: str, related_ids, texts) -> Visibility:
    """Who may read a knowledge entry built from ``related_ids`` and containing ``texts``.

    Conservative rule (documented in docs/mvp_spec.md §16):

    * start from the roles PROVISIONED on the project that have ``read_full`` on ``kb.entries``;
    * intersect with the ``read_full`` readers of every CONTENT SOURCE: each related record
      and each record ID referenced in the entry's own text (same project only);
    * risk/issue tracker records are CONTEXT ONLY (they record that the gap exists, the
      entry does not restate them): intersect with the roles that may see them in any
      authorised form (full, or allow-listed fields of a non-restricted record);
    * classification = the highest classification among all of them.

    It can only narrow. An unknown or cross-project reference yields no readers at all.
    """
    matrix = {r.id: r for r in repo.permission_matrix.resources}
    manifest = repo.manifest(project_id)
    kb = matrix.get(RUNTIME_KB_RESOURCE)
    allowed = {r for r, acts in (kb.grants.items() if kb else ()) if Action.READ_FULL in acts}
    allowed &= set(manifest.provisioned_role_ids)
    base_readers = set(allowed)
    refs = []
    for t in texts:
        refs.extend(m for m in _REF_RE.findall(t or "") if m not in refs)
    sources, context, cls = [], [], Classification.INTERNAL
    for rid in list(dict.fromkeys(list(related_ids) + refs)):
        rec = repo.get(rid)
        if rec is None or rec.project_id != project_id:
            if rid in related_ids:
                allowed = set()                       # fail closed on a broken reference
            continue                                  # a non-record token in the text is ignored
        if isinstance(rec, RiskIssue):
            context.append(rid)
            allowed &= _readers(matrix, rec, any_view=True)
        else:
            sources.append(rid)
            allowed &= _readers(matrix, rec, any_view=False)
        if CLASS_ORDER.index(rec.classification) > CLASS_ORDER.index(cls):
            cls = rec.classification
    return Visibility(tuple(sorted(allowed)), cls, tuple(sources), tuple(context),
                      tuple(sorted(base_readers - allowed)))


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
        for rid in entry.related_ids:
            rec = self._base.get(rid)
            if rec is None or rec.project_id != entry.project_id:
                return None, "RELATED_RECORD"
        vis = derive_visibility(self._base, entry.project_id, entry.related_ids, [entry.question, entry.answer])
        if not entry.access.allowed_role_ids or not set(entry.access.allowed_role_ids) <= set(vis.allowed_role_ids):
            return None, "VISIBILITY_WIDENED"
        if CLASS_ORDER.index(entry.classification) < CLASS_ORDER.index(vis.classification):
            return None, "CLASSIFICATION_LOWERED"
        if entry.origin is not KnowledgeOrigin.KNOWLEDGE_GAP or not entry.synthetic:
            return None, "PROVENANCE"
        members = {m.employee_id for m in self._base.manifest(entry.project_id).memberships}
        if entry.approved_by_id not in members:
            return None, "APPROVER_NOT_MEMBER"
        if forbidden_content(_content_strings(entry)):
            return None, "FORBIDDEN_CONTENT"
        return entry, "OK"
