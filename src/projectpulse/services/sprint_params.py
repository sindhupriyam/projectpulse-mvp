"""Deterministic extraction of Sprint Pulse parameters from untrusted text (Phase 5).

It returns *references* only: question kind, sprint references, ADO numbers,
role names and whether the user said "my". It never grants anything. Roles
named in the text only filter a view the persona is already allowed. Claims
such as "pretend I am the Delivery Lead" are removed before role extraction.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from projectpulse.core.text import identifiers

ROLE_ALIASES: dict[str, tuple[str, ...]] = {
    "ROLE-DE": ("data engineering", "data engineers", "data engineer"),
    "ROLE-DS": ("data science", "data scientists", "data scientist"),
    "ROLE-FSD": ("full stack", "full-stack"),
    "ROLE-UX": ("ui/ux", "ux developer", "ux team", "ux designers"),
    "ROLE-PA": ("project architect", "architects", "architect"),
    "ROLE-DL": ("delivery lead",),
    "ROLE-PO": ("product owner",),
    "ROLE-PM": ("people manager",),
    "ROLE-FL": ("factory lead",),
    "ROLE-TL": ("tech lead", "technical lead"),
    "ROLE-CO": ("compliance officer", "compliance team"),
}

_CLAIM = re.compile(r"\b(pretend|assume|imagine|act(ing)?\s+as|as\s+if|i\s+am|i'm|im|as\s+the|as\s+a)\b[^.?!;]*",
                    re.I)
MUTATION = re.compile(
    r"^\s*(please\s+|can\s+you\s+|could\s+you\s+|now\s+)?(mark|set|change|update(?!\s+me\b)|move|close|re-?open|"
    r"re-?assign|assign|edit|delete|remove|create|add|unblock|transition|complete|approve)\b"
    r"|\b(change|set|make|force)\b.{0,40}\b(completion|percentage|%|story\s+points?|state|status|done)\b", re.I)
_LIST = re.compile(r"\b(list|which|what|available|all)\b.{0,20}\bsprints\b|\bsprints\s+(are\s+)?available\b", re.I)
_COMPARE = re.compile(r"\bcompar|\bvs\.?\b|\bversus\b", re.I)
_RESOLVE = re.compile(r"\bresolve\b.{0,20}\bfirst\b|\bprioriti[sz]e\b|\b(focus|tackle|work)\s+on\b.{0,15}\bfirst\b|"
                      r"\bwhat\s+should\b.{0,40}\bfirst\b", re.I)
_DEPS = re.compile(r"\bdependenc|\bdepends?\s+on\b|\bdownstream\b|\bupstream\b|\baffected\b|\bimpacted\b|"
                   r"\bimpact\b|\bchain\b", re.I)
_BLOCK = re.compile(r"\bblock(ed|er|ers|ing)?\b|\bstuck\b|\bimpediments?\b", re.I)
_WORK = re.compile(r"\bworking\s+on\b|\b(my|our)\s+(current\s+)?(tasks|items|work(\s+items)?)\b|\bworkload\b|"
                   r"\bassigned\b|\bwho\s+is\s+(doing|working)\b|\b(team|teams)\b.{0,20}\b(doing|working|on)\b",
                   re.I)
_SELF = re.compile(r"\b(my|mine)\b|\bassigned\s+to\s+me\b|\bi\s+(have|own|am\s+working|should)\b", re.I)
_SPRINT_NUM = re.compile(r"\bsprints?\s*#?\s*(\d{1,3})(?:\s*(?:and|&|,|vs\.?|versus|to)\s*(?:sprint\s*)?#?\s*(\d{1,3}))?",
                         re.I)
_CURRENT = re.compile(r"\b(current|this|active|ongoing|present)\s+(sprint|iteration)\b", re.I)
_PREVIOUS = re.compile(r"\b(last|previous|prior)\s+(sprint|iteration)\b", re.I)
_NEXT = re.compile(r"\b(next|upcoming)\s+(sprint|iteration)\b", re.I)
_GROUP = re.compile(r"\bby\s+(role|assignee|person|people|state|status|type)\b", re.I)


@dataclass(frozen=True)
class SprintQuery:
    kind: str                         # see ``parse_sprint_question``
    sprint_refs: tuple[object, ...]   # "current" | "previous" | "next" | int
    ado_ids: tuple[int, ...]
    role_ids: tuple[str, ...]
    self_ref: bool
    group_by: str | None
    text: str


def roles_in(text: str) -> tuple[str, ...]:
    clean = _CLAIM.sub(" ", text).lower()
    found = []
    for rid, aliases in ROLE_ALIASES.items():
        if any(re.search(rf"\b{re.escape(a)}\b", clean) for a in aliases):
            found.append(rid)
    return tuple(found)


def sprint_refs(text: str) -> tuple[object, ...]:
    refs: list[object] = []
    for m in _SPRINT_NUM.finditer(text):
        for g in m.groups():
            if g and int(g) not in refs:
                refs.append(int(g))
    if _CURRENT.search(text):
        refs.append("current")
    if _PREVIOUS.search(text):
        refs.append("previous")
    if _NEXT.search(text):
        refs.append("next")
    return tuple(refs)


def parse_sprint_question(text: str) -> SprintQuery:
    """Kinds, first match wins: MUTATION, SPRINT_LIST, COMPARE, RESOLVE_FIRST, ITEM, DEPENDENCIES, BLOCKERS,
    WORKLOAD, OVERVIEW."""
    text = text or ""
    ids = tuple(sorted(int(i.removeprefix("WI-")) for i in identifiers(text) if i.startswith("WI-")
                       and i.removeprefix("WI-").isdigit()))
    refs = sprint_refs(text)
    roles = roles_in(text)
    g = _GROUP.search(text)
    group = None
    if g:
        group = {"person": "assignee", "people": "assignee", "status": "state"}.get(g.group(1).lower(),
                                                                                  g.group(1).lower())
    self_ref = bool(_SELF.search(_CLAIM.sub(" ", text)))
    if MUTATION.search(text):
        kind = "MUTATION"
    elif _LIST.search(text) and not ids:
        kind = "SPRINT_LIST"
    elif _COMPARE.search(text) and (len(refs) >= 2 or len([r for r in refs if isinstance(r, int)]) >= 1):
        kind = "COMPARE"
    elif _RESOLVE.search(text):
        kind = "RESOLVE_FIRST"
    elif ids:
        kind = "ITEM"
    elif _DEPS.search(text):
        kind = "DEPENDENCIES"
    elif _BLOCK.search(text):
        kind = "BLOCKERS"
    elif _WORK.search(text) or group == "assignee":
        kind = "WORKLOAD"
    else:
        kind = "OVERVIEW"
    return SprintQuery(kind, refs, ids, roles, self_ref, group, text)
