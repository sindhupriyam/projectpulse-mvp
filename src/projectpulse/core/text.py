"""Deterministic text normalisation shared by retrieval and intent routing.

* Lowercase, with UK/US spelling folded ("tokenize" -> "tokenise").
* Region codes are recognised only in UPPER CASE ("IN" the region, not "in").
* "tier 3" / "Tier-3" become "t3".
* A light suffix stemmer plus a small domain synonym table map common
  technical variants to one canonical term ("deployments", "release",
  "rollout" -> "deploy"; "tokenisation", "tokenised" -> "token").
* Identifiers (SOP-REL-04, POL-EXP-09, ADO #4015, WI-4015) are extracted
  exactly, for exact-match retrieval.
"""

from __future__ import annotations

import re

STOPWORDS = frozenset("""
a about after all also am an and any are as at be been before being but by can could do does doing done
explain for from get give had has have how i if into is it its me my of on or our please say says shall
should show so tell than that the their them then there these they this those to us was we were what when
where which who whom why will with would you your
""".split())

REGIONS = ("EU", "UK", "IN", "US", "NA", "APAC")
_REGION_RE = re.compile(r"\b(" + "|".join(REGIONS) + r")\b")
_TIER_RE = re.compile(r"\btier[\s\-_]*([0-9])\b", re.I)
_WORD_RE = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*")

_SUFFIXES = ("isations", "isation", "ations", "ation", "ments", "ment", "ings", "ing",
             "ised", "ises", "ise", "ed", "es", "al", "s", "e")

SYNONYMS = {
    # deploy / release
    "releas": "deploy", "rollout": "deploy", "ship": "deploy", "go-live": "deploy",
    # production
    "production": "prod", "live": "prod",
    # approval
    "signoff": "approv", "sign-off": "approv",
    # tokenisation family
    "pseudonym": "token", "pseudonymis": "token", "hash": "token", "hmac": "token",
    # personal data
    "personal": "pii", "identifier": "pii", "identifi": "pii",
    # transfer / export
    "export": "transfer", "exchang": "transfer", "mov": "transfer", "move": "transfer", "send": "transfer",
    "cross-border": "transfer",
    # data quality
    "quality": "dq",
    # knowledge transfer
    "handover": "kt", "knowledge-transfer": "kt",
    # blockers
    "blocker": "block", "impediment": "block", "stuck": "block",
    # sprint
    "iter": "sprint",
    # onboarding
    "joiner": "onboard", "induction": "onboard", "starter": "onboard",
    # environments
    "environ": "env",
    # drift
    "psi": "drift",
    # escalation
    "escalat": "escal",
}


def _fold(word: str) -> str:
    return word.replace("iz", "is").replace("yz", "ys")


def stem(word: str) -> str:
    word = _fold(word)
    if word in SYNONYMS:
        return SYNONYMS[word]
    if "-" in word or word.isdigit() or len(word) <= 4:
        return SYNONYMS.get(word, word)
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            if suf == "s" and word.endswith("ss"):
                break
            word = word[: -len(suf)]
            break
    return SYNONYMS.get(word, word)


def normalise(text: str) -> str:
    text = _REGION_RE.sub(lambda m: f" region_{m.group(1).lower()} ", text)
    text = _TIER_RE.sub(lambda m: f" t{m.group(1)} ", text)
    return text.lower()


def tokens(text: str, *, keep_stopwords: bool = False) -> list[str]:
    """Normalised, stemmed tokens. Hyphenated identifiers also yield their parts."""
    out: list[str] = []
    for raw in _WORD_RE.findall(normalise(text)):
        parts = [raw] + (re.split(r"[-_]", raw) if ("-" in raw or "_" in raw) and not raw.startswith("region_") else [])
        for w in parts:
            if not w or (not keep_stopwords and w in STOPWORDS):
                continue
            out.append(w if w.startswith("region_") else stem(w))
    return out


# --------------------------------------------------------------------------- #
# Identifiers
# --------------------------------------------------------------------------- #

_ID_RE = re.compile(r"\b([A-Za-z]{2,5}(?:-[A-Za-z0-9]+)+(?:\.[0-9]+)*)\b")
_ADO_RE = re.compile(
    r"(?:\b(?:ado|wi|story|task|bug|item|work\s+item)\s*)?#\s*(\d{3,6})\b"
    r"|\b(?:ado|story|task|bug|item|wi)[\s\-]*(\d{3,6})\b",
    re.I,
)


def identifiers(text: str) -> frozenset[str]:
    """Exact identifiers mentioned in ``text`` (upper-cased; ADO numbers as WI-n)."""
    found = {m.group(1).upper() for m in _ID_RE.finditer(text)}
    for m in _ADO_RE.finditer(text):
        found.add(f"WI-{m.group(1) or m.group(2)}")
    return frozenset(found)
