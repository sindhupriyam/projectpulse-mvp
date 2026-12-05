"""Deterministic extraction of export-check parameters from natural language.

Only EXPLICIT aliases are recognised. Nothing is guessed:

* Tiers: "Tier 3", "tier-3", "T3", "tier three", or the project's own tier
  name ("Restricted-PII" in Phoenix, "Supplier-Commercial" in Atlas). A single-word
  tier name ("internal", "public", "confidential") counts only when it qualifies
  data ("confidential data", "classified as internal"). "PII" on its own does NOT
  imply a tier.
* Regions: EU / European Union / Europe, UK / United Kingdom / Britain,
  IN (upper case only) / India, US (upper case only) / USA / United States,
  NA (upper case only) / North America, APAC / Asia-Pacific. Lower-case "in",
  "us" and "na" are ordinary words and never regions.
* Direction comes from prepositions ("from" / "out of" mark the source; "to" /
  "into" / "towards" / "with" mark the target) or from an "X to Y" arrow
  pattern. "between X and Y" is ambiguous and needs clarification.

Missing, multiple or ambiguous values produce issues and one concise
clarification question. The parser never evaluates anything.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum

from projectpulse.models import ProjectManifest

_I = re.I


class ParseIssue(str, Enum):
    MISSING_TIER = "MISSING_TIER"
    MISSING_SOURCE = "MISSING_SOURCE"
    MISSING_TARGET = "MISSING_TARGET"
    MULTIPLE_TIERS = "MULTIPLE_TIERS"
    MULTIPLE_SOURCES = "MULTIPLE_SOURCES"
    MULTIPLE_TARGETS = "MULTIPLE_TARGETS"
    AMBIGUOUS_DIRECTION = "AMBIGUOUS_DIRECTION"
    UNRECOGNISED_REGION = "UNRECOGNISED_REGION"


# (pattern, region code). Order matters only for overlap resolution (longest wins).
REGION_ALIASES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bEuropean\s+Union\b", _I), "EU"),
    (re.compile(r"\bEurope\b", _I), "EU"),
    (re.compile(r"\bEU\b", _I), "EU"),
    (re.compile(r"\bUnited\s+Kingdom\b", _I), "UK"),
    (re.compile(r"\b(?:Great\s+)?Britain\b", _I), "UK"),
    (re.compile(r"\bUK\b", _I), "UK"),
    (re.compile(r"\bIndia\b", _I), "IN"),
    (re.compile(r"\bIN\b"), "IN"),
    (re.compile(r"\bUnited\s+States(?:\s+of\s+America)?\b", _I), "US"),
    (re.compile(r"\bUSA\b", _I), "US"),
    (re.compile(r"\bUS\b"), "US"),
    (re.compile(r"\bNorth\s+America\b", _I), "NA"),
    (re.compile(r"\bNA\b"), "NA"),
    (re.compile(r"\bAsia[\s\-]?Pacific\b", _I), "APAC"),
    (re.compile(r"\bAPAC\b", _I), "APAC"),
)
KNOWN_REGIONS = ("EU", "UK", "IN", "US", "NA", "APAC")

_SOURCE_PREP = re.compile(r"\b(?:from|out\s+of)\s+(?:the\s+)?$", _I)
_TARGET_PREP = re.compile(r"\b(?:to|into|towards|with)\s+(?:the\s+)?$", _I)
_CONJ = re.compile(r"^\s*(?:,|and|or|&|/|,\s*and)\s*(?:the\s+)?$", _I)
_ARROW = re.compile(r"^\s*(?:->|→|=>|to)\s*(?:the\s+)?$", _I)
_UNRECOGNISED = re.compile(r"\b(?:from|to|into|towards|with|out\s+of)\s+(?:the\s+)?([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+)?)")
_NOT_PLACES = {"Tier", "Project", "Phoenix", "Atlas", "Orion", "Data", "Restricted", "Public", "Internal",
               "Confidential", "Supplier", "Customer", "Compliance", "Officer", "Ananya", "Approval", "Team",
               "Tech", "Lead", "Product", "Owner", "Engineer", "Policy", "Sprint", "Me", "Us", "Them"}

_TIER_NUM = re.compile(r"\btier[\s\-_]*([0-9])\b|\bT([0-9])\b", _I)
_TIER_WORD = re.compile(r"\btier[\s\-_]+(zero|one|two|three|four)\b", _I)
_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4"}
_QUALIFIER = r"(?:data|tier|information|records?|datasets?|extracts?|files?)"


@dataclass(frozen=True)
class ExportParameters:
    data_tier: str | None = None
    source_region: str | None = None
    target_region: str | None = None

    @property
    def complete(self) -> bool:
        return bool(self.data_tier and self.source_region and self.target_region)

    def as_dict(self) -> dict[str, str | None]:
        return {"data_tier": self.data_tier, "source_region": self.source_region, "target_region": self.target_region}


@dataclass(frozen=True)
class ParseResult:
    parameters: ExportParameters
    issues: tuple[ParseIssue, ...] = ()
    question: str | None = None
    options: tuple[str, ...] = ()
    candidates: dict[str, tuple[str, ...]] = field(default_factory=dict)

    @property
    def needs_clarification(self) -> bool:
        return bool(self.issues)


def _tier_name_patterns(manifest: ProjectManifest) -> list[tuple[re.Pattern[str], str]]:
    pats = []
    for t in manifest.data_tiers:
        parts = re.split(r"[\s\-_]+", t.name.strip())
        body = r"[\s\-_]+".join(re.escape(p) for p in parts)
        if len(parts) > 1:
            pats.append((re.compile(rf"\b{body}\b", _I), t.id))
        else:
            pats.append((re.compile(rf"\b{body}\s+{_QUALIFIER}\b|\bclassified\s+as\s+{body}\b", _I), t.id))
    return pats


def _find_tiers(text: str, manifest: ProjectManifest) -> list[str]:
    found: list[str] = []
    for m in _TIER_NUM.finditer(text):
        found.append(f"T{m.group(1) or m.group(2)}")
    for m in _TIER_WORD.finditer(text):
        found.append(f"T{_WORDS[m.group(1).lower()]}")
    for pat, tid in _tier_name_patterns(manifest):
        if pat.search(text):
            found.append(tid)
    return list(dict.fromkeys(found))


def _find_regions(text: str) -> list[tuple[int, int, str]]:
    spans = []
    for pat, code in REGION_ALIASES:
        spans += [(m.start(), m.end(), code) for m in pat.finditer(text)]
    spans.sort(key=lambda s: (s[0], -(s[1] - s[0])))
    out: list[tuple[int, int, str]] = []
    for s in spans:
        if out and s[0] < out[-1][1]:
            continue  # overlapped by a longer/earlier alias
        out.append(s)
    return out


def parse_export_parameters(text: str, manifest: ProjectManifest) -> ParseResult:
    text = (text or "")[:1000]
    tiers = _find_tiers(text, manifest)
    spans = _find_regions(text)

    roles: list[str | None] = []
    for i, (start, _end, _code) in enumerate(spans):
        before = text[max(0, start - 24):start]
        role = "source" if _SOURCE_PREP.search(before) else "target" if _TARGET_PREP.search(before) else None
        if role is None and i > 0:
            between = text[spans[i - 1][1]:start]
            if _CONJ.match(between):
                role = roles[i - 1]                    # "to IN and US": same role as previous
            elif _ARROW.match(between) and roles[i - 1] in (None, "source"):
                role = "target"
                if roles[i - 1] is None:
                    roles[i - 1] = "source"            # "EU to IN" / "EU -> IN"
        roles.append(role)

    sources = list(dict.fromkeys(c for (_, _, c), r in zip(spans, roles) if r == "source"))
    targets = list(dict.fromkeys(c for (_, _, c), r in zip(spans, roles) if r == "target"))
    unlabelled = list(dict.fromkeys(c for (_, _, c), r in zip(spans, roles) if r is None
                                    and c not in sources and c not in targets))
    # A single unlabelled region fills the missing role ONLY in natural word order:
    # before the target ("EU data to IN") -> source; after the source -> target.
    if len(unlabelled) == 1 and len(spans) >= 2:
        pos = {c: [s for s, _, cc in spans if cc == c] for c in {c for _, _, c in spans}}
        u_first = min(pos[unlabelled[0]])
        if targets and not sources and u_first < min(pos[targets[0]]):
            sources, unlabelled = unlabelled, []
        elif sources and not targets and u_first > max(pos[sources[0]]):
            targets, unlabelled = unlabelled, []

    unrecognised = []
    covered = [(s, e) for s, e, _ in spans]
    for m in _UNRECOGNISED.finditer(text):
        word = m.group(1)
        if word.split()[0] in _NOT_PLACES:
            continue
        if any(s <= m.start(1) < e for s, e in covered):
            continue
        unrecognised.append(word)

    issues: list[ParseIssue] = []
    if not tiers:
        issues.append(ParseIssue.MISSING_TIER)
    elif len(tiers) > 1:
        issues.append(ParseIssue.MULTIPLE_TIERS)
    if unlabelled:
        issues.append(ParseIssue.AMBIGUOUS_DIRECTION)
    if len(sources) > 1:
        issues.append(ParseIssue.MULTIPLE_SOURCES)
    if len(targets) > 1:
        issues.append(ParseIssue.MULTIPLE_TARGETS)
    if unrecognised and (not sources or not targets):
        issues.append(ParseIssue.UNRECOGNISED_REGION)
    if not sources and not unlabelled and ParseIssue.UNRECOGNISED_REGION not in issues:
        issues.append(ParseIssue.MISSING_SOURCE)
    if not targets and not unlabelled and ParseIssue.UNRECOGNISED_REGION not in issues:
        issues.append(ParseIssue.MISSING_TARGET)

    params = ExportParameters(
        data_tier=tiers[0] if len(tiers) == 1 else None,
        source_region=sources[0] if len(sources) == 1 and not unlabelled else None,
        target_region=targets[0] if len(targets) == 1 and not unlabelled else None,
    )
    if not issues:
        return ParseResult(params)
    question, options = _clarify(issues, manifest, tiers, sources, targets, unlabelled, unrecognised)
    return ParseResult(params, tuple(issues), question, options,
                       {"tiers": tuple(tiers), "sources": tuple(sources), "targets": tuple(targets),
                        "unlabelled_regions": tuple(unlabelled), "unrecognised": tuple(unrecognised)})


def _clarify(issues, manifest, tiers, sources, targets, unlabelled, unrecognised) -> tuple[str, tuple[str, ...]]:
    tier_opts = tuple(f"{t.id} {t.name}" for t in manifest.data_tiers)
    region_opts = tuple(manifest.regions)
    parts: list[str] = []
    options: tuple[str, ...] = ()
    if ParseIssue.MULTIPLE_TIERS in issues:
        parts.append(f"You mentioned more than one data tier ({', '.join(tiers)}). Which one applies?")
        options = tuple(tiers)
    elif ParseIssue.MISSING_TIER in issues:
        parts.append("Which data tier is the data? (A mention of PII alone does not determine the tier.)")
        options = tier_opts
    if ParseIssue.AMBIGUOUS_DIRECTION in issues:
        parts.append(f"Which region is the data moving from, and which is it moving to ({', '.join(unlabelled)})?")
        options = options or region_opts
    if ParseIssue.MULTIPLE_SOURCES in issues:
        parts.append(f"There is more than one source region ({', '.join(sources)}). Check one route at a time.")
        options = options or tuple(sources)
    if ParseIssue.MULTIPLE_TARGETS in issues:
        parts.append(f"There is more than one destination ({', '.join(targets)}). Check one route at a time.")
        options = options or tuple(targets)
    if ParseIssue.UNRECOGNISED_REGION in issues:
        parts.append(f"I can't map {', '.join(unrecognised)} to a supported region. "
                     f"Supported regions for {manifest.name}: {', '.join(region_opts)}.")
        options = options or region_opts
    missing = [w for w, i in (("source region", ParseIssue.MISSING_SOURCE), ("destination region", ParseIssue.MISSING_TARGET))
               if i in issues]
    if missing:
        parts.append(f"Which {' and '.join(missing)}? Supported: {', '.join(region_opts)}.")
        options = options or region_opts
    return " ".join(parts), options
