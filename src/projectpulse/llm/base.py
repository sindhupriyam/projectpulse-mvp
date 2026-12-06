"""Provider-neutral text generation interface.

A provider only turns an already-authorised, already-decided payload into
prose. It receives:

* the outcome the backend has ALREADY decided (status, intent, any
  deterministic decision);
* authorised snippets and citations only (never raw restricted records).

It returns text and nothing else. A provider cannot change the status, the
citations, the data payload or any compliance decision: the facade builds
those before calling ``render`` and never reads them back from the provider.

The deterministic ``OfflineTemplateProvider`` is the default. Phase 8 adds an
optional ``GroundedSynthesizer`` (``llm/synthesis.py``) around it, with
Gemini, OpenAI and Azure OpenAI adapters; its output is validated and falls
back to the offline text.
"""

from __future__ import annotations

import contextvars
from contextlib import contextmanager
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
    #: Phase 8: False for material that must never be phrased by a generative provider (for example
    #: evidence accepted only through embedding similarity). The offline text is used for it.
    llm_eligible: bool = True


class TextProvider(Protocol):
    name: str

    def render(self, payload: RenderPayload) -> str: ...


# --------------------------------------------------------------------------- #
# Per-request generation records (Phase 8): how each piece of prose was produced.
# --------------------------------------------------------------------------- #
_RECORDS: contextvars.ContextVar[list | None] = contextvars.ContextVar("pulse_generation", default=None)


@contextmanager
def generation_scope():
    """Collect the generation records of one request (``PulseSkill._with_generation``)."""
    records: list = []
    token = _RECORDS.set(records)
    try:
        yield records
    finally:
        _RECORDS.reset(token)


def record_generation(rec: dict) -> None:
    records = _RECORDS.get()
    if records is not None:
        records.append(rec)
