"""Deterministic offline provider (the default). No network, no model, no randomness."""

from __future__ import annotations

from projectpulse.llm.base import RenderPayload, record_generation


class OfflineTemplateProvider:
    name = "offline"

    def render(self, payload: RenderPayload) -> str:
        record_generation({"mode": "OFFLINE", "kind": payload.kind, "fallback_reason": None})
        return self._render(payload)

    def _render(self, payload: RenderPayload) -> str:
        proj = payload.project_name or "the selected project"
        if payload.kind == "evidence":
            if payload.facts.get("similarity_led"):
                # Phase 9 wording fix: similarity-led material is related, not a confirmed answer.
                lines = [f"Related authorised sources from {proj}. They were matched mainly by meaning, so check "
                         "whether they answer your question:"]
            else:
                lines = [f"Authorised sources from {proj} that match your question:"]
            lines += [f"- {e.title} [{e.record_id}]: {e.snippet}" for e in payload.evidence]
            return "\n".join(lines)
        if payload.kind == "not_implemented":
            text = (f"The {payload.capability} capability is not implemented yet. "
                    "No analysis has been performed and no decision has been made.")
            if payload.evidence:
                text += (f" These {len(payload.evidence)} authorised source(s) from {proj} look relevant "
                         "and are listed as citations.")
            return text
        if payload.kind == "no_evidence":
            return (f"I could not find authorised content in {proj} that answers this. "
                    "Try rephrasing, or name a document ID such as an SOP or policy reference.")
        if payload.kind == "export_decision":
            # Explains a decision that was ALREADY made; it cannot restate or change it.
            lines = []
            if payload.facts.get("rationale"):
                lines.append(f"Rule rationale: {payload.facts['rationale']}")
            if payload.evidence:
                lines.append("Authorised policy context:")
                lines += [f"- {e.title} [{e.record_id}]: {e.snippet}" for e in payload.evidence]
            else:
                lines.append("Further policy detail cannot be displayed for your role.")
            return "\n".join(lines)
        if payload.kind == "navigator":
            # Arranges backend-built, authorised facts and extracts; adds nothing of its own.
            f = payload.facts
            lines = [f.get("headline", ""), "", f.get("basis_label", "")]
            for key, title in (("steps", "Steps"), ("raci", "RACI"), ("approvals", "Approval authority"),
                               ("responsibilities", "Your RACI assignments"), ("escalation", "Escalation"),
                               ("notes", "Important")):
                if f.get(key):
                    lines += ["", f"{title}:", f[key]]
            if payload.evidence and f.get("answer_type") in ("DOCUMENT", "PROCEDURE", "SUMMARY_ONLY"):
                lines += ["", "Supporting evidence:"]
                lines += [f"- {e.title} [{e.record_id}]: {e.snippet}" for e in payload.evidence[:3]]
            lines += ["", "Assembled by the offline template provider from the records above; no LLM was used."]
            return "\n".join(lines).strip()
        if payload.kind == "sprint":
            # Arranges backend-computed, authorised figures; it never computes or changes a number.
            f = payload.facts
            lines = []
            for key, title in (("metrics", "Metrics"), ("blockers", "Blockers"), ("actions", "Recommended next "
                                                                                             "actions"),
                               ("risks", "Risk indicators (rule-based, not predictions)"), ("notes", "Notes")):
                if f.get(key):
                    lines += [f"{title}:", f[key], ""]
            lines += [f.get("source", ""), "Computed deterministically by ProjectPulse; no LLM was used."]
            return "\n".join(x for x in lines).strip()
        if payload.kind == "handover":
            # Arranges authorised, backend-built sections in order; it adds no facts.
            lines = []
            for title, text in payload.facts.items():
                if text:
                    lines += [f"{title}:", text, ""]
            lines.append("Assembled from authorised synthetic records by the offline template provider; "
                         "no LLM was used.")
            return "\n".join(lines).strip()
        if payload.kind == "facts":
            return "\n".join(f"{k}: {v}" for k, v in payload.facts.items())
        return payload.facts.get("message", "")
