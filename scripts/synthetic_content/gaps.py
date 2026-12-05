"""Knowledge-gap fixtures (SYNTHETIC).

These live in data/fixtures/, OUTSIDE the searchable knowledge base. The
initial KB deliberately cannot answer the question. The Tech Lead's reply is
released into the KB only by the Phase 6 simulated approval workflow, as KB
entry ``proposed_kb_entry_id``.

``answer_fingerprints`` are distinctive phrases from the reply. The validator
fails if any of them already appears in searchable project data.
"""

from __future__ import annotations

from typing import Any


def knowledge_gaps() -> list[dict[str, Any]]:
    return [{
        "id": "GAP-PHX-001",
        "project_id": "PRJ-PHX",
        "synthetic": True,
        "question": (
            "After the quarterly tokenisation salt rotation, how do we keep historical customer "
            "tokens in the IN feature store joinable without re-identifying anyone outside the EU?"
        ),
        "asked_by_id": "EMP-KARTHIK-S",
        "routed_to_id": "EMP-VIKRAM-MENON",
        "expected_initial_result": "NO_KB_MATCH",
        "context_record_ids": ["TR-PHX-KT-03", "ADR-PHX-004", "RSK-PHX-03", "POL-SEC-01", "WIKI-PHX-05"],
        "answer_fingerprints": ["dual-token window", "phx_rekey_backfill", "token_version"],
        "response": {
            "responder_id": "EMP-VIKRAM-MENON",
            "responded_at": "2026-12-04T11:30:00Z",
            "text": (
                "We never re-key in the IN workspace. For 14 days around a rotation we run a dual-token window: "
                "the EU tokenisation job emits both the current-salt and next-salt token for every customer. "
                "The feature store carries a token_version column, and the EU-side phx_rekey_backfill job "
                "publishes an old-to-new token mapping (tokens only, never identifiers) so historical feature "
                "rows can be re-pointed. Feature views then switch to the new token_version in one release. "
                "Never join across token versions. Because the backfill touches production, raise it as a "
                "release under SOP-REL-04 and log the transfer against the existing POL-EXP-09 approval."
            ),
        },
        "proposed_kb_entry_id": "KB-PHX-014",
        "proposed_kb_tags": ["tokenisation", "salt-rotation", "feature-store"],
    }]
