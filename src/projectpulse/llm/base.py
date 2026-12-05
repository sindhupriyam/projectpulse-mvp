"""Provider-neutral text generation interface.

A provider only turns an already-authorised, already-decided payload into
prose. It receives:

* the outcome the backend has ALREADY decided (status, intent, any
  deterministic decision);
* authorised snippets and citations only (never raw restricted records).

It returns text and nothing else. A provider cannot change the status, the
citations, the data payload or any compliance decision: the facade builds
those before calling ``render`` and never reads them back from the provider.

Phase 2 ships only the deterministic ``OfflineTemplateProvider``. Live
adapters (Anthropic, OpenAI, Azure OpenAI, Gemini) are deliberately absent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Evidence:
    title: str
    record_id: str
    snippet: str


@dataclass(frozen=True)
class RenderPayload:
    """Everything a provider may see. Built by the facade AFTER authorisation."""

    kind: str                              # e.g. "evidence", "not_implemented", "no_evidence"
    project_name: str | None
    capability: str | None = None
    question: str | None = None
    evidence: tuple[Evidence, ...] = ()
    facts: dict[str, str] = field(default_factory=dict)


class TextProvider(Protocol):
    name: str

    def render(self, payload: RenderPayload) -> str: ...
