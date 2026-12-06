"""Grounded synthesis (Phase 8): an optional provider may re-phrase an already-decided, authorised payload.

Flow for every ``render(payload)``:

1. the offline template text is ALWAYS computed first (the deterministic baseline and the fallback);
2. if the payload kind is eligible, the payload is LLM-eligible (similarity-led evidence is not) and a cloud
   provider is configured and available, the authorised prompt is assembled (``llm/context.py``);
3. the provider is called with bounded timeout and retries (``llm/providers.py``);
4. the output is validated (``llm/validation.py``); on any failure it is discarded and the offline text is
   used, with the reason recorded.

The synthesiser is a ``TextProvider`` (``render(payload) -> str``), so the facade's deterministic flow is
unchanged: status, data, citations, decisions and workflow actions are built BEFORE ``render`` and are never
read back from it. Each render records a generation outcome in the current request scope
(``generation_scope``), which the facade attaches to the response as ``PulseResponse.generation``:

``mode``  OFFLINE (deterministic templates only) | LLM_GROUNDED (validated generated prose) |
          OFFLINE_FALLBACK (a provider was configured, but its output was not used; ``fallback_reason``).
"""

from __future__ import annotations

from dataclasses import replace

from projectpulse.llm.base import RenderPayload, generation_scope, record_generation
from projectpulse.llm.context import SYNTHESIS_KINDS, assemble
from projectpulse.llm.offline import OfflineTemplateProvider
from projectpulse.llm.providers import ProviderError
from projectpulse.llm.settings import PROVIDER_LABEL, LLMSettings
from projectpulse.llm.transport import redact
from projectpulse.llm.validation import validate

GENERATED_NOTICE = ("LLM-assisted wording (grounded in the authorised sources and backend facts shown; the "
                    "decision, figures, citations and actions come from ProjectPulse, not the model).")
_record = record_generation


def summarise(records: list, provider_status: dict) -> dict:
    """One response-level generation summary from the per-render records of a request."""
    base = {"provider_configured": provider_status.get("provider", "offline"),
            "provider_label": provider_status.get("label")}
    llm = [r for r in records if r["mode"] == "LLM_GROUNDED"]
    fallback = [r for r in records if r["mode"] == "OFFLINE_FALLBACK"]
    if fallback:
        return {**base, "mode": "OFFLINE_FALLBACK", "provider_used": "offline",
                "fallback_reason": fallback[0]["fallback_reason"], "model": None}
    if llm:
        return {**base, "mode": "LLM_GROUNDED", "provider_used": llm[0]["provider"], "model": llm[0]["model"],
                "fallback_reason": None}
    return {**base, "mode": "OFFLINE", "provider_used": "offline", "model": None,
            "fallback_reason": next((r["fallback_reason"] for r in records if r.get("fallback_reason")), None)}


class GroundedSynthesizer:
    """``TextProvider`` that wraps the offline provider and one optional cloud adapter."""

    def __init__(self, settings: LLMSettings, adapter=None, offline: OfflineTemplateProvider | None = None,
                 known_names=()):
        self.settings = settings
        self._adapter = adapter
        self._offline = offline or OfflineTemplateProvider()
        self.known_names = tuple(known_names)
        self.name = settings.provider

    def status(self) -> dict:
        return self.settings.status()

    def render(self, payload: RenderPayload) -> str:
        with generation_scope():                           # the draft's own OFFLINE record is discarded
            offline_text = self._offline.render(payload)
        if payload.kind not in SYNTHESIS_KINDS:
            _record({"mode": "OFFLINE", "kind": payload.kind, "fallback_reason": None})
            return offline_text
        if not payload.llm_eligible:
            _record({"mode": "OFFLINE", "kind": payload.kind, "fallback_reason": "NOT_ELIGIBLE_RELATED_EVIDENCE"})
            return offline_text
        reason = self.settings.unavailable_reason() or (None if self._adapter else "INVALID_CONFIGURATION")
        if reason:
            return self._fallback(payload, offline_text, reason)
        prompt = assemble(payload, offline_text)
        try:
            raw = self._adapter.generate(prompt.system, prompt.user)
        except ProviderError as e:
            return self._fallback(payload, offline_text, e.reason)
        except Exception:                                   # noqa: BLE001 - never surface provider internals
            return self._fallback(payload, offline_text, "PROVIDER_UNAVAILABLE")
        raw = redact(raw, self.settings.secrets)
        result = validate(raw, allowed_ids=prompt.allowed_ids, source_text=prompt.source_text, kind=payload.kind,
                          decision_status=payload.facts.get("decision_status"), known_names=self.known_names)
        if not result.ok:
            return self._fallback(payload, offline_text, f"VALIDATION_{result.reason}")
        _record({"mode": "LLM_GROUNDED", "kind": payload.kind, "provider": self.settings.provider,
                 "model": self.settings.model, "fallback_reason": None, "citations": list(result.citations)})
        return f"{result.answer}\n\n{GENERATED_NOTICE}"

    def _fallback(self, payload: RenderPayload, offline_text: str, reason: str) -> str:
        _record({"mode": "OFFLINE_FALLBACK", "kind": payload.kind, "provider": self.settings.provider,
                 "fallback_reason": reason})
        return offline_text


def offline_status() -> dict:
    return {"provider": "offline", "label": PROVIDER_LABEL["offline"], "enabled": False, "model": None,
            "credentials_present": None, "available": True, "unavailable_reason": None}


__all__ = ["GroundedSynthesizer", "generation_scope", "summarise", "offline_status", "replace"]
