"""Validation of generated output before it is shown (Phase 8).

Generated prose is accepted only when every check passes; otherwise it is discarded and the offline text is
used. Checks:

1. structure    a JSON object (code fences tolerated) with ``answer`` (non-empty string, bounded) and
                ``citations`` (list of strings), and nothing else;
2. citations    every cited ID is in the authorised evidence set for this response;
3. record IDs   every record-like ID or ``#1234`` work-item reference in the answer appears in the material
                the model was given (no invented SOPs, policies or work items);
4. numbers      every number in the answer (metrics, SLAs, percentages, counts) appears in that material,
                except small ordinals 1-10 used for enumeration;
5. people       no known employee name that is absent from the material (no invented approvers);
6. decisions    for export explanations, no decision word other than the backend's decision;
7. actions      no claim that something was approved, published, submitted, transferred, deployed,
                unblocked or granted, and no offer to do so;
8. markup       no HTML or script.

Limits (documented): these are conservative pattern checks. They catch fabricated identifiers, numbers,
known names and decision or action claims; they cannot prove that a paraphrased sentence is faithful to the
evidence. Schema validation does not prove factual correctness. This is why the UI keeps every deterministic
card, citation and control separate from generated prose, and labels the prose.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

MAX_ANSWER_CHARS = 2500

_ID = re.compile(r"\b[A-Z]{2,6}(?:-[A-Z0-9]{1,10})*-\d[\w.]*\b")
_WI = re.compile(r"#\d{2,6}\b")
_NUM = re.compile(r"(?<![\w.#-])(\d+(?:[.,]\d+)?)(\s*%|\s*(?:hours?|hrs?|h|days?|points?|pts|items?)\b)?", re.I)
_ACTION = re.compile(
    r"\b(?:i|we|projectpulse)\s+(?:have\s+|has\s+|will\s+|can\s+|'ve\s+)?"
    r"(?:approved|approve|rejected|published|publish|submitted|submit|transferred|transfer|deployed|deploy|"
    r"unblocked|unblock|granted|grant|updated|recorded|sent|notified)\b"
    r"|\b(?:has|have)\s+been\s+(?:approved|rejected|published|submitted|transferred|deployed|unblocked|granted)\b"
    r"|\bis\s+now\s+(?:approved|published|unblocked|allowed|permitted|granted)\b"
    r"|\b(?:shall|should)\s+i\s+(?:approve|submit|publish|transfer)\b", re.I)
#: Phase 9 security fix: links, images and URLs. The UI renders Markdown, so an injected image or link
#: (e.g. from retrieved text that tells the model to add one) could make the browser fetch an external URL
#: and leak data. Generated prose never needs a link: sources are shown as re-authorised citations.
_LINK = re.compile(r"!\[|\]\(|\b(?:https?|ftp|file)\s*:\s*/|\bdata:[\w.+-]+/[\w.+-]+|\bmailto:\S|\bwww\.\w|"
                   r"<\s*https?|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|io|ai|dev|app|co|info|biz|xyz|ru|cn)\b/?", re.I)
_MARKUP = re.compile(r"<\s*/?\s*(?:script|iframe|img|a|div|span|style|html|body)\b|javascript:", re.I)
_DECISION = {"ALLOWED": re.compile(r"(?<!not )(?<!never )\ballowed\b", re.I),
             "BLOCKED": re.compile(r"\bblocked\b", re.I),
             "APPROVAL_REQUIRED": re.compile(r"\bapproval[_ ]required\b|\brequires? (?:an? )?approval\b", re.I)}


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    answer: str = ""
    citations: tuple[str, ...] = ()
    reason: str | None = None        # fixed code when ok is False


def _fail(reason: str) -> ValidationResult:
    return ValidationResult(False, reason=reason)


def parse(raw: str) -> dict | None:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S).strip()
    try:
        doc = json.loads(text)
    except ValueError:
        return None
    return doc if isinstance(doc, dict) else None


def validate(raw: str, *, allowed_ids, source_text: str, kind: str, decision_status: str | None = None,
             known_names=()) -> ValidationResult:
    doc = parse(raw)
    if doc is None or set(doc) != {"answer", "citations"}:
        return _fail("INVALID_STRUCTURE")
    answer, cites = doc["answer"], doc["citations"]
    if not isinstance(answer, str) or not answer.strip() or len(answer) > MAX_ANSWER_CHARS:
        return _fail("INVALID_STRUCTURE")
    if not isinstance(cites, list) or not all(isinstance(c, str) for c in cites):
        return _fail("INVALID_STRUCTURE")
    allowed = set(allowed_ids)
    if any(c not in allowed for c in cites):
        return _fail("UNKNOWN_CITATION")
    if _MARKUP.search(answer):
        return _fail("MARKUP")
    if _LINK.search(answer):
        return _fail("LINK")
    if _ACTION.search(answer):
        return _fail("ACTION_CLAIM")
    source = source_text or ""
    for rid in _ID.findall(answer):
        if rid not in allowed and rid not in source:
            return _fail("UNKNOWN_RECORD_ID")
    for wi in _WI.findall(answer):
        if wi not in source and wi[1:] not in source:
            return _fail("UNKNOWN_RECORD_ID")
    src_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", source))
    for m in _NUM.finditer(answer):
        num, unit = m.group(1), m.group(2)
        if num in src_numbers:
            continue
        if not unit and "." not in num and "," not in num and 1 <= int(num) <= 10:
            continue                                          # enumeration ("step 3", "2 options")
        return _fail("UNSUPPORTED_NUMBER")
    for name in known_names:
        if name and name in answer and name not in source:
            return _fail("UNKNOWN_PERSON")
    if kind == "export_decision" and decision_status:
        for status, pattern in _DECISION.items():
            if status != decision_status and pattern.search(answer):
                return _fail("CONTRADICTS_DECISION")
    return ValidationResult(True, answer.strip(), tuple(cites))
