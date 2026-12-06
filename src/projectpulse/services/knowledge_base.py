"""Controlled publication of approved knowledge entries (Phase 6).

The ONLY write path into the searchable knowledge base. Called by the
knowledge-gap workflow after a human reviewer with ``approve_kb_update`` has
approved a proposal. It:

1. re-validates the entry with the overlay's load-time checks (schema, project,
   duplicate ID, access metadata, provenance, approver, references, forbidden content);
2. appends ``{"status": "APPROVED", "entry": ..., provenance...}`` atomically to
   ``data/runtime/knowledge_entries.json`` (git-ignored; ``PULSE_RUNTIME_DIR`` overrides);
3. reloads the overlay (new corpus version) and refreshes retrieval's derived state.

Retrieval rebuilds the caller's authorised corpus on every request, so the
entry is searchable by BM25, semantic and hybrid at once, without a restart and
without any global unrestricted rebuild. Embedding vectors are keyed by project
and content; only units in the current authorised corpus are ever ranked, so a
withdrawn entry cannot surface through a cached vector.

Not production storage: single local process, JSON file, no audit service.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PublishResult:
    ok: bool
    code: str                      # OK | <overlay validation code> | STORE_ERROR
    corpus_version: str = ""


class KnowledgeBaseService:
    def __init__(self, overlay, store, retrieval):
        self._overlay = overlay        # KnowledgeOverlay
        self._store = store            # JsonRecordStore("knowledge_entries")
        self._retrieval = retrieval

    def validate(self, entry: dict) -> str:
        _, code = self._overlay.validate_entry(entry)
        return code

    def publish(self, entry: dict, provenance: dict) -> PublishResult:
        code = self.validate(entry)
        if code != "OK":
            return PublishResult(False, code)

        def fn(rows):
            if any((r.get("entry") or {}).get("id") == entry["id"] for r in rows):
                return None, "DUPLICATE_ID"
            return rows + [{"status": "APPROVED", "entry": entry, **provenance, "synthetic": True}], "OK"

        try:
            code = self._store.transact(fn)
        except Exception:                                   # noqa: BLE001
            return PublishResult(False, "STORE_ERROR")
        if code != "OK":
            return PublishResult(False, code)
        return PublishResult(True, "OK", self.refresh())

    def withdraw(self, entry_id: str) -> PublishResult:
        """Remove a published runtime entry (used to roll back a failed workflow update)."""
        def fn(rows):
            kept = [r for r in rows if (r.get("entry") or {}).get("id") != entry_id]
            return (kept if len(kept) != len(rows) else None), len(rows) - len(kept)

        try:
            self._store.transact(fn)
        except Exception:                                   # noqa: BLE001
            return PublishResult(False, "STORE_ERROR")
        return PublishResult(True, "OK", self.refresh())

    def refresh(self) -> str:
        version = self._overlay.reload()
        self._retrieval.refresh()
        return version
