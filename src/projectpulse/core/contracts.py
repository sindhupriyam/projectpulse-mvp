"""Typed request/response contracts for the PulseSkill facade.

These are the only types the UI or a host assistant needs. They carry no
access to the data layer.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from projectpulse.models import Citation

MAX_QUERY_CHARS = 1000


class Intent(str, Enum):
    NAVIGATOR = "NAVIGATOR"                  # A. Lifecycle, SOP & RACI Navigator
    EXPORT_GATEKEEPER = "EXPORT_GATEKEEPER"  # B. Export Control & Data Exchange Gatekeeper
    SPRINT_PULSE = "SPRINT_PULSE"            # C. Azure DevOps Sprint Pulse
    HANDOVER = "HANDOVER"                    # D. Pre-KT & Handover Accelerator
    GENERAL_KNOWLEDGE = "GENERAL_KNOWLEDGE"
    PROJECT_HELP = "PROJECT_HELP"            # project selection, /pulse, help
    UNKNOWN = "UNKNOWN"


class ResponseStatus(str, Enum):
    SUCCESS = "SUCCESS"
    NO_EVIDENCE = "NO_EVIDENCE"
    ACCESS_DENIED = "ACCESS_DENIED"
    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    INVALID_REQUEST = "INVALID_REQUEST"


@dataclass(frozen=True)
class PulseRequest:
    """A user turn. ``text`` is UNTRUSTED: it is never interpreted as configuration.

    ``retrieval_mode`` is an optional host-side preference (bm25 | semantic |
    hybrid) set by the UI, never parsed from text. It changes ranking only; it
    grants nothing. Unknown values are ignored (the configured default is used),
    and the response reports the mode actually used.
    """

    text: str
    retrieval_mode: str | None = None


@dataclass(frozen=True)
class RequestContext:
    """Per-request context supplied by the host (UI/session layer).

    Only ``persona_id`` selects identity. Role, employee and memberships are
    always re-derived from trusted synthetic fixtures; nothing here is trusted
    as an authorisation claim. ``active_project_id`` is re-validated on every
    request.
    """

    session_id: str
    request_id: str
    persona_id: str
    active_project_id: str | None = None


@dataclass(frozen=True)
class Clarification:
    question: str
    options: tuple[str, ...] = ()


@dataclass(frozen=True)
class PulseResponse:
    status: ResponseStatus
    intent: Intent
    message: str
    request_id: str
    active_project_id: str | None = None
    data: dict[str, Any] = field(default_factory=dict)
    citations: tuple[Citation, ...] = ()
    follow_ups: tuple[str, ...] = ()
    clarification: Clarification | None = None
    error_code: str | None = None
    #: Phase 8: how the prose in ``message`` was produced (mode OFFLINE | LLM_GROUNDED | OFFLINE_FALLBACK,
    #: provider_used, model, fallback_reason). Kept out of ``data`` on purpose: ``data`` holds the backend's
    #: deterministic facts and never depends on the text provider. None when no prose was rendered.
    generation: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        """JSON-friendly representation (enums as values)."""
        def conv(v: Any) -> Any:
            if isinstance(v, Enum):
                return v.value
            if isinstance(v, dict):
                return {k: conv(x) for k, x in v.items()}
            if isinstance(v, (list, tuple)):
                return [conv(x) for x in v]
            return v
        return conv(asdict(self))
