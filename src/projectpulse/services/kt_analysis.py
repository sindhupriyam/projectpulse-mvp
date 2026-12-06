"""Deterministic analysis of SYNTHETIC KT transcripts (Phase 6). Pure functions, no I/O.

The transcripts are fictional, pre-written records in the synthetic knowledge
base. There is no speech-to-text and no Microsoft Teams integration; nothing
here implies a real meeting was transcribed.

Extraction is rule-based over the structured segment ``kind`` (EXPLANATION,
QUESTION, ANSWER, GOTCHA, ACTION) and explicit record references. A question
whose answer defers ("take that offline", "never done" ...) or that has no
answer is UNRESOLVED; no answer is ever invented for it. Every extracted item
keeps its segment ID ``<transcript>#seq<N>`` for citation.
"""

from __future__ import annotations

import re

from projectpulse.models import SegmentKind, Transcript

#: Phrases that defer or decline an answer (documented rule; not a classifier).
DEFERRAL_RE = re.compile(
    r"\b(take (that|this|it) offline|never done|(don't|do not) know|not sure|get back to you|follow up later|"
    r"no idea|not documented|undocumented|knowledge-gap ping)\b", re.IGNORECASE)
_DECISION_RE = re.compile(r"\b(we decided|decision|we chose|ADR-[A-Z]+-\d+)\b", re.IGNORECASE)
_FAILURE_RE = re.compile(r"\b(near-miss|incident|outage|failed|failure|broke|INC-[A-Z]+-\d+)\b", re.IGNORECASE)
_DOC_PREFIXES = ("SOP-", "ADR-", "WIKI-", "POL-", "KB-", "RB-", "ARCH-", "GLO-", "INC-")


def segment_id(t: Transcript, seq: int) -> str:
    return f"{t.id}#seq{seq}"


def is_deferral(text: str) -> bool:
    return bool(DEFERRAL_RE.search(text))


def qa_pairs(t: Transcript) -> list[dict]:
    """Each QUESTION with the ANSWER segments that follow it (until the next QUESTION)."""
    out, cur = [], None
    for s in t.segments:
        if s.kind is SegmentKind.QUESTION:
            cur = {"question_segment": segment_id(t, s.seq), "seq": s.seq, "speaker_id": s.speaker_id,
                   "question": s.text, "answers": []}
            out.append(cur)
        elif s.kind is SegmentKind.ANSWER and cur is not None:
            cur["answers"].append({"segment": segment_id(t, s.seq), "seq": s.seq, "speaker_id": s.speaker_id,
                                   "text": s.text, "deferred": is_deferral(s.text)})
    for p in out:
        p["resolved"] = bool(p["answers"]) and not all(a["deferred"] for a in p["answers"])
    return out


def unresolved_seqs(t: Transcript) -> set[int]:
    """Sequence numbers that do NOT answer anything: unresolved questions and their deferring answers."""
    seqs = set()
    for p in qa_pairs(t):
        if not p["resolved"]:
            seqs.add(p["seq"])
            seqs.update(a["seq"] for a in p["answers"])
    return seqs


def extract(t: Transcript) -> dict:
    """Structured extraction of one transcript (every item carries its segment ID)."""
    def item(s):
        return {"segment": segment_id(t, s.seq), "speaker_id": s.speaker_id, "text": s.text, "refs": list(s.refs)}

    segs = t.segments
    expl = [s for s in segs if s.kind is SegmentKind.EXPLANATION]
    pairs = qa_pairs(t)
    reading = []
    for s in segs:
        for r in s.refs:
            if r.startswith(_DOC_PREFIXES) and r not in reading:
                reading.append(r)
    return {
        "transcript_id": t.id, "title": t.title, "topic": t.topic, "meeting_date": t.meeting_date,
        "objective": t.topic,
        "walkthrough": [item(s) for s in expl],
        "decisions": [item(s) for s in segs if _DECISION_RE.search(s.text) or any(r.startswith("ADR-") for r in s.refs)],
        "qa": [p for p in pairs if p["resolved"]],
        "gotchas": [item(s) for s in segs if s.kind is SegmentKind.GOTCHA],
        "failure_scenarios": [item(s) for s in segs if _FAILURE_RE.search(s.text)],
        "actions": [item(s) for s in segs if s.kind is SegmentKind.ACTION],
        "unresolved_questions": [{"question_segment": p["question_segment"], "question": p["question"],
                                  "status": "UNRESOLVED", "note": "Deferred in the session; no answer is recorded "
                                  "here and none is inferred."} for p in pairs if not p["resolved"]],
        "recommended_reading": reading,
    }
