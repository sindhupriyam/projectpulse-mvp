"""Shared helpers for authoring the synthetic knowledge base.

The content is hand-written in the per-project modules. This helper only
stamps the repetitive common metadata (source, access, timestamps, synthetic
flag) so every record is consistent and deterministic.
"""

from __future__ import annotations

from typing import Any

NOTICE = (
    "SYNTHETIC DEMO DATA. All people, projects, systems, policies and documents are "
    "fictional and created for the ProjectPulse prototype. This is not real corporate "
    "information, policy or legal guidance."
)
DOC_DISCLAIMER = "Fictional demo document for the ProjectPulse prototype. Not a real corporate procedure or policy."

SHAREPOINT = "SHAREPOINT"
ADO = "AZURE_DEVOPS"
TEAMS = "TEAMS"
MANIFEST = "PROJECT_MANIFEST"
KB = "PROJECT_KB"

_SOURCE_SLUG = {
    SHAREPOINT: "sharepoint",
    ADO: "ado",
    TEAMS: "teams",
    MANIFEST: "manifest",
    KB: "kb",
}

# Collections whose model has its own ``title`` field.
_TITLED = {
    "sops", "policies", "transcripts", "architecture_docs", "decision_records",
    "risks_issues", "incidents", "onboarding_checklists", "work_items",
}

COLLECTION_ORDER = (
    "sops", "policies", "export_rules", "raci", "sprints", "work_items", "transcripts",
    "architecture_docs", "decision_records", "risks_issues", "incidents", "data_contracts",
    "releases", "onboarding_checklists", "onboarding_progress", "glossary", "kb_entries",
    "summaries",
)


def ts(day: str, hm: str = "09:00") -> str:
    """Deterministic UTC timestamp."""
    return f"{day}T{hm}:00Z"


def envelope(collection: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    return {"collection": collection, "synthetic": True, "notice": NOTICE, "records": records}


class ProjectBuilder:
    def __init__(self, project_id: str, slug: str):
        self.project_id = project_id
        self.slug = slug
        self.manifest: dict[str, Any] | None = None
        self.collections: dict[str, list[dict[str, Any]]] = {c: [] for c in COLLECTION_ORDER}

    def _base(
        self, collection: str, rid: str, *, title: str, system: str, resource: str,
        owner_role: str, owner: str | None, classification: str, sensitivity: str,
        version: str, created: str, updated: str | None, related: tuple[str, ...] | list[str],
        restricted: tuple[str, ...] | list[str], summary_id: str | None, anchor: str = "",
        document_id: str | None = None,
    ) -> dict[str, Any]:
        locator = f"sim://{_SOURCE_SLUG[system]}/{self.slug}/{collection.replace('_', '-')}/{document_id or rid}{anchor}"
        return {
            "id": rid,
            "project_id": self.project_id,
            "synthetic": True,
            "source": {
                "system": system,
                "document_id": document_id or rid,
                "title": title,
                "locator": locator,
            },
            "classification": classification,
            "sensitivity": sensitivity,
            "access": {
                "resource": resource,
                "summary_id": summary_id,
                "restricted_terms": list(restricted),
            },
            "owner_role_id": owner_role,
            "owner_id": owner,
            "version": version,
            "created_at": ts(created),
            "updated_at": ts(updated or created),
            "related_ids": list(related),
        }

    def add(
        self, collection: str, rid: str, *, title: str, system: str, resource: str,
        owner_role: str, owner: str | None = None, classification: str = "INTERNAL",
        sensitivity: str = "STANDARD", version: str = "1.0", created: str = "2026-06-01",
        updated: str | None = None, related: tuple[str, ...] | list[str] = (),
        restricted: tuple[str, ...] | list[str] = (), sanitised: str | None = None,
        **content: Any,
    ) -> dict[str, Any]:
        # Opaque, sequential summary IDs: a summary citation must not reveal the
        # identifier of a (possibly restricted) parent record.
        summary_id = (
            f"SUM-{self.project_id.removeprefix('PRJ-')}-{len(self.collections['summaries']) + 1:03d}"
            if sanitised else None
        )
        rec = self._base(
            collection, rid, title=title, system=system, resource=resource,
            owner_role=owner_role, owner=owner, classification=classification,
            sensitivity=sensitivity, version=version, created=created, updated=updated,
            related=related, restricted=restricted, summary_id=summary_id,
        )
        if collection in _TITLED:
            rec["title"] = title
        rec.update(content)
        if collection == "manifest":
            self.manifest = rec
        else:
            self.collections[collection].append(rec)
        if sanitised:
            s = self._base(
                collection, summary_id, title=f"Summary: {title}", system=system,
                resource=resource, owner_role=owner_role, owner=owner,
                classification="INTERNAL", sensitivity="STANDARD", version=version,
                created=created, updated=updated, related=(), restricted=(),
                summary_id=None, anchor="#summary", document_id=rid,
            )
            s["summarises_id"] = rid
            s["text"] = sanitised
            self.collections["summaries"].append(s)
        return rec

    def files(self) -> dict[str, dict[str, Any]]:
        out = {"manifest.json": envelope("manifest", [self.manifest] if self.manifest else [])}
        for c in COLLECTION_ORDER:
            out[f"{c}.json"] = envelope(c, self.collections[c])
        return out
