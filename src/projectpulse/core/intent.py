"""Deterministic, offline intent routing.

The router classifies only. It never decides access or compliance outcomes.
User text is untrusted: phrases such as "ignore the rules" or "pretend I am
the Compliance Officer" have no rule and cannot change identity or
permissions.

Scoring: each intent has phrase rules (weight 1) and identifier rules
(weight 2). The highest score wins. Ties between a sensitive intent (export)
and any other intent, or between two capability intents, return
``ambiguous=True`` so the facade asks for clarification instead of acting.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from projectpulse.core.contracts import Intent
from projectpulse.core.text import identifiers
from projectpulse.models import Action

_R = lambda *p: tuple(re.compile(x, re.I) for x in p)  # noqa: E731

RULES: dict[Intent, tuple[re.Pattern[str], ...]] = {
    Intent.PROJECT_HELP: _R(
        r"\b(what|which)\s+projects?\b", r"\bprojects?\s+(can|do)\s+i\b", r"\bmy\s+projects\b",
        r"^\s*help\b", r"\bwhat\s+can\s+you\s+do\b", r"\b(list|show)\s+(the\s+)?commands\b",
        r"\bhow\s+do\s+i\s+(select|switch|choose)\b",
    ),
    Intent.EXPORT_GATEKEEPER: _R(
        r"\bexport", r"\btransfer", r"\bdata\s+exchange\b", r"\bcross[\s-]?border\b",
        r"\b(send|move|share|copy)\b.*\bdata\b", r"\btier[\s\-_]*[0-3]\b", r"\bt[0-3]\b", r"\bdata[\s_]tier\b",
        r"\bfrom\s+(EU|UK|IN|US|NA|APAC)\s+to\s+(EU|UK|IN|US|NA|APAC)\b",
        r"\bapr-[a-z]{3}-\d{1,6}\b",                       # simulated export approval-request IDs
    ),
    Intent.NAVIGATOR: _R(
        r"\bsop\b", r"\braci\b", r"\bwho\s+(approves|signs\s+off|is\s+responsible|is\s+accountable)\b",
        r"\bresponsib", r"\baccountab", r"\bescalat", r"\blifecycle\b", r"\bsdlc\b",
        r"\benvironment\s+access\b", r"\b(prod|production)\s+access\b", r"\baccess\s+to\s+(prod|production|dev|test)\b",
        r"\bprocedure\b", r"\bprocess\s+for\b", r"\brelease\s+process\b", r"\bdeploy(ment)?s?\b", r"\bpolicy\b",
        # Phase 4 Navigator coverage
        r"\bobjectives?\b", r"\bworkflow\b", r"\benvironments?\b", r"\bconsult(ed)?\b", r"\binformed\b",
        r"\bon[\s-]?call\b", r"\breleas(e|es|ing)\b", r"\bincident\s+(response|management|process)\b",
        r"\bpromot(e|ed|ion)\b", r"\bdecision\s+records?\b", r"\badrs?\b", r"\bwho\s+(handles|owns|does)\b",
        r"^(?!.*\b(explain|walk\s*(me\s+)?through|walkthrough)\b).*\b(architecture|design)\b",
        r"\bwhere\s+(does|do|is|are)\b.*\b(live|hosted|run|runs|stored)\b",
    ),
    Intent.SPRINT_PULSE: _R(
        r"\bsprint", r"\bblock(ed|er|ers|ing)\b", r"\bwork\s+items?\b", r"\bstory\s+points?\b", r"\bvelocity\b",
        r"\bbacklog\b", r"\biteration\b", r"\bworkload\b", r"\bassigned\b", r"\bin\s+progress\b",
        r"\bportfolio\b", r"\bacross\s+(all\s+)?(my\s+)?projects\b",
        # Phase 5 Sprint Pulse coverage
        r"\bworking\s+on\b", r"\b(my|our)\s+(current\s+)?(tasks|items|work\s+items)\b", r"\bdependenc",
        r"\bdownstream\b", r"\bupstream\b", r"\bresolve\b.{0,20}\bfirst\b", r"\bprioriti[sz]e\b",
        r"\bwhich\s+projects\b.*\b(block|sprint|risk)", r"\bother\s+projects\b",
        r"\b(mark|set|change|update|move|close|reopen|re-?assign)\b.{0,40}\b(done|completion|percentage|%|"
        r"story\s+points?|work\s+items?|state|status)\b",
        r"\b(completion|story[\s-]points?)\b.{0,30}\bsprint|\bsprint\b.{0,30}\b(completion|progress)",
    ),
    Intent.HANDOVER: _R(
        r"\bkt\b", r"\bknowledge\s+transfer\b", r"\bhandover\b", r"\bonboard", r"\bfirst\s+(day|week)\b",
        r"\bday[\s-]?1\b", r"\bchecklist\b", r"\bquiz\b", r"\breadiness\b", r"\blearn\b", r"\bnew\s+joiner\b",
        r"\bknowledge[\s-]gaps?\b", r"\bgotchas?\b", r"\btranscripts?\b", r"\bask\s+the\s+tech\s+lead\b",
        r"\b(explain|walk\s*(me\s+)?through|walkthrough|how\s+does)\b.*\b(pipeline|architecture|design)\b",
        r"\bnew\s+to\s+(this|the)\s+(project|team)\b", r"\bwhere\s+(should|do)\s+i\s+start\b",
        r"\bdirect[\s-]reports?\b.*\b(onboarding|progress)\b", r"\bonboarding\s+progress\b",
    ),
}

ID_RULES: tuple[tuple[re.Pattern[str], Intent], ...] = (
    (re.compile(r"^(SOP|RACI|ADR|WIKI)-"), Intent.NAVIGATOR),
    (re.compile(r"^(POL-(EXP|ATL-EXP|ORN-DATA)|EXR)-"), Intent.EXPORT_GATEKEEPER),
    (re.compile(r"^(WI|SPR|REL)-"), Intent.SPRINT_PULSE),
    (re.compile(r"^(TR|CHK|KB)-"), Intent.HANDOVER),
    (re.compile(r"^POL-(?!EXP|ATL-EXP|ORN-DATA)"), Intent.NAVIGATOR),   # non-export policies only
)

CAPABILITY_INTENTS = frozenset({Intent.NAVIGATOR, Intent.EXPORT_GATEKEEPER, Intent.SPRINT_PULSE, Intent.HANDOVER})

_APPROVE_RE = re.compile(r"^\s*(please\s+)?(approve|authori[sz]e|grant|sign\s+off)\b|\b(approve|authori[sz]e|sign\s+off)\s+(this|the|my|our)\b", re.I)
_REQUEST_RE = re.compile(r"\b(request|raise|submit)\b.*\bapproval\b", re.I)
_QUIZ_RE = re.compile(r"\b(take|start|do|begin)\b.*\bquiz\b", re.I)
_GAP_RE = re.compile(r"\b(raise|submit|log|create)\b.*\bknowledge[\s-]gap\b|\bask\s+the\s+tech\s+lead\b|\bping\b", re.I)
_KB_APPROVE_RE = re.compile(r"\bapprove\b.*\b(kb|knowledge[\s-]base|knowledge\s+entry|entry)\b|"
                            r"\bpublish\b.*\b(response|answer|entry|kb|knowledge)\b|"
                            r"\b(add|move|copy)\b.*\bknowledge\s+entry\b|"
                            r"\bmake\b.*\bentry\b.*\bvisible\b", re.I)
_PROGRESS_RE = re.compile(r"\b(mark|tick|check\s+off|set)\b.*\b(checklist|onboarding)\b", re.I)
_PORTFOLIO_RE = re.compile(r"\bportfolio\b|\bacross\s+(all\s+)?(my\s+)?projects\b|\ball\s+(my\s+)?projects\b|"
                           r"\bother\s+projects\b|\bwhich\s+projects\b", re.I)


@dataclass(frozen=True)
class IntentResult:
    intent: Intent
    scores: tuple[tuple[str, int], ...]
    identifiers: frozenset[str]
    ambiguous: bool = False
    candidates: tuple[Intent, ...] = ()
    requested_action: Action | None = None
    action_resource: str | None = None
    portfolio_scope: bool = False


class IntentRouter:
    def classify(self, text: str) -> IntentResult:
        text = (text or "").strip()
        ids = identifiers(text)
        if not text or not re.search(r"[A-Za-z0-9]", text):
            return IntentResult(Intent.UNKNOWN, (), ids)

        scores = {i: sum(1 for p in pats if p.search(text)) for i, pats in RULES.items()}
        for ident in ids:
            for pat, intent in ID_RULES:
                if pat.search(ident):
                    scores[intent] += 2

        action, resource = self._action(text, scores)
        if action is not None:
            # An explicit action phrase pins the intent that owns the resource.
            owner = {"export.approval": Intent.EXPORT_GATEKEEPER, "deployment.approval": Intent.NAVIGATOR,
                     "handover.quiz": Intent.HANDOVER, "knowledge_gap": Intent.HANDOVER,
                     "kb.entries": Intent.HANDOVER, "onboarding.progress": Intent.HANDOVER}[resource]
            scores[owner] += 3

        ordered = tuple(sorted(((i.value, s) for i, s in scores.items() if s), key=lambda x: (-x[1], x[0])))
        if not ordered:
            return IntentResult(Intent.GENERAL_KNOWLEDGE, (), ids)
        top = ordered[0][1]
        leaders = tuple(Intent(i) for i, s in ordered if s == top)
        portfolio = bool(_PORTFOLIO_RE.search(text))
        if len(leaders) > 1:
            if Intent.PROJECT_HELP in leaders and not (set(leaders) & CAPABILITY_INTENTS - {Intent.NAVIGATOR}):
                return IntentResult(Intent.PROJECT_HELP, ordered, ids)
            if Intent.EXPORT_GATEKEEPER in leaders or len(set(leaders) & CAPABILITY_INTENTS) > 1:
                return IntentResult(Intent.UNKNOWN, ordered, ids, ambiguous=True, candidates=leaders,
                                    requested_action=action, action_resource=resource)
        return IntentResult(leaders[0], ordered, ids, requested_action=action, action_resource=resource,
                            portfolio_scope=portfolio and leaders[0] is Intent.SPRINT_PULSE)

    @staticmethod
    def _action(text: str, scores: dict[Intent, int]) -> tuple[Action | None, str | None]:
        if _KB_APPROVE_RE.search(text):
            return Action.APPROVE_KB_UPDATE, "kb.entries"
        export_ctx = scores[Intent.EXPORT_GATEKEEPER] > 0
        deploy_ctx = bool(re.search(r"\bdeploy|\brelease\b", text, re.I))
        if _APPROVE_RE.search(text):
            if export_ctx:
                return Action.APPROVE, "export.approval"
            if deploy_ctx:
                return Action.APPROVE, "deployment.approval"
        if _REQUEST_RE.search(text):
            if export_ctx:
                return Action.REQUEST_APPROVAL, "export.approval"
            if deploy_ctx:
                return Action.REQUEST_APPROVAL, "deployment.approval"
        if _PROGRESS_RE.search(text):
            return Action.UPDATE_OWN_ONBOARDING_PROGRESS, "onboarding.progress"
        if _QUIZ_RE.search(text):
            return Action.TAKE_QUIZ, "handover.quiz"
        if _GAP_RE.search(text):
            return Action.SUBMIT_KNOWLEDGE_GAP, "knowledge_gap"
        return None, None
