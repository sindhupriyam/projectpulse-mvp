"""Evidence sufficiency: one abstention rule for every retrieval-backed answer.

Retrieval ranks; it does not decide whether anything answers the question.
BM25 keeps any unit whose score is at least ``min_score``, and Reciprocal Rank
Fusion (hybrid) keeps everything any strategy returned. RRF scores are a
function of *rank position only* (``1 / (k + rank)``): they are not calibrated
confidence and must never be thresholded as if they were. This is why, before
this gate, hybrid answered two of the five unanswerable benchmark questions
(it inherited BM25's weak lexical matches) while semantic-only abstained on all
five (its cosine threshold filtered them).

A hit is SUFFICIENT evidence when at least one of these holds, checked in order:

1. ``exact_id``       the question names this record's identifier exactly;
2. ``term_coverage``  the hit's title + snippet contain at least
                      ``MIN_TERM_COVERAGE`` (50%) of the question's topic terms
                      (stemmed tokens minus question words such as "who",
                      "process", "show");
3. ``semantic``       a semantic mode actually ran, the hit's cosine
                      similarity to the question is at least
                      ``MIN_SEMANTIC_SUPPORT`` (0.45), AND the question is
                      about this project's domain: at least
                      ``MIN_DOMAIN_COVERAGE`` (50%) of its topic terms occur
                      somewhere in the caller's authorised corpus
                      (``Hit.domain_coverage``). The cosine value is measured
                      on the cached embeddings, independent of the fused rank.

The domain condition (Phase 6) is a general project-relevance check: a question
whose topic is mostly foreign to the project ("What is the weather forecast
for tomorrow?" asked in a forecasting project) can still sit close to a
document in embedding space because of one shared word. It uses no word lists
and no per-question rules; the 50% threshold is the existing term-coverage
constant. When coverage was not measured (``None``), the condition is skipped.

The rule is the same for the general-knowledge path, the Navigator and the
placeholder capabilities. It is deterministic, never consults an LLM and never
adds evidence: it only removes hits that do not answer the question.

Rule v2 (Phase 8, default; ``PULSE_EVIDENCE_RULE=v1`` restores the rule above)
-----------------------------------------------------------------------------
v1 counts every topic term equally, so frequent project words ("customer",
"data", "pipeline") can carry an off-domain question past both coverage checks,
and a weak lexical overlap can be accepted as an answer. v2 keeps the same
thresholds and weighs each topic term by its inverse document frequency over
the caller's AUTHORISED corpus for the request (smoothed IDF; a term absent
from the corpus gets the largest weight):

* ``lexical_support`` (per hit): weighted share of the topic terms in the hit;
* ``domain_relevance`` (per query): weighted share present anywhere in the corpus.

A hit ANSWERS by exact ID; by weighted lexical support >= 50% (over the topic
terms the authorised corpus contains) with in-domain relevance; or by cosine
>= 0.45 corroborated by weighted lexical support >= 25% (half the lexical
threshold), in-domain. Semantic similarity is NEVER sufficient on its own: a
hit with cosine >= 0.45 and in-domain relevance but less corroboration is
RELATED (shown as related material, never as an answer, and a possible gap).
Weights use the standard smoothed IDF ``ln((1+N)/(1+df)) + 1``.
Verdicts: ANSWERS, RELATED_INSUFFICIENT, NO_EVIDENCE, AMBIGUOUS (fewer than two
topic terms and nothing answers), OUT_OF_DOMAIN (weighted relevance < 50%).
The statistics are numbers computed from units the caller may already read;
v2 can only remove or downgrade evidence, never add any.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass

from projectpulse.core.text import tokens

MIN_TERM_COVERAGE = 0.5
MIN_SEMANTIC_SUPPORT = 0.45
MIN_DOMAIN_COVERAGE = MIN_TERM_COVERAGE

#: Words that describe the question rather than its topic (ignored for coverage).
QUESTION_WORDS = frozenset(tokens(
    "responsible accountable consult consulted inform informed need needs approve approves approval sign off "
    "signs who which role person people team raci process procedure procedures step steps happen happens "
    "required require requirement request what how tell show explain say document doc work works "
    "my our role responsibilities duty duties do does own owns handle handles"))

#: How each strategy's ``Hit.score`` should be read. Only BM25 and cosine are
#: scores of the query against the text; RRF is a rank-position fusion value.
SCORE_KIND = {"bm25": "bm25_score", "semantic": "cosine_similarity",
              "hybrid": "rrf_rank_fusion_not_a_confidence"}


EVIDENCE_RULES = ("v1", "v2")
#: Bases led by embedding similarity. They may be shown, but never count as a lexical answer for gap
#: detection and are never handed to a generative provider (Phase 8).
SEMANTIC_BASES = frozenset({"semantic", "semantic_corroborated"})
DEFAULT_EVIDENCE_RULE = "v2"


class Verdict:
    ANSWERS = "ANSWERS"
    RELATED_INSUFFICIENT = "RELATED_INSUFFICIENT"
    NO_EVIDENCE = "NO_EVIDENCE"
    AMBIGUOUS = "AMBIGUOUS"
    OUT_OF_DOMAIN = "OUT_OF_DOMAIN"


def evidence_rule(env=None) -> str:
    """``PULSE_EVIDENCE_RULE``: v2 (default) or v1 (the approved Phase 4-6 rule, for comparison/rollback).
    An unknown value fails closed to the stricter v2."""
    env = os.environ if env is None else env
    rule = (env.get("PULSE_EVIDENCE_RULE") or DEFAULT_EVIDENCE_RULE).strip().lower()
    return rule if rule in EVIDENCE_RULES else DEFAULT_EVIDENCE_RULE


def topic_terms(question: str) -> set[str]:
    return set(tokens(question)) - QUESTION_WORDS


#: v2 lexical corroboration needed alongside semantic similarity: half the lexical threshold (fixed a
#: priori, not swept). Similarity alone never answers.
MIN_CORROBORATION = MIN_TERM_COVERAGE / 2


def term_weight(term: str, n: int, df: dict) -> float:
    """Smoothed inverse document frequency (the standard ``ln((1+N)/(1+df)) + 1`` form): every term has a
    positive weight, rare terms weigh more, and a term absent from the corpus weighs like a term seen once
    would after add-one smoothing."""
    return math.log((n + 1) / (df.get(term, 0) + 1)) + 1


def weighted_coverage(question: str, present, n: int, df: dict, *, in_vocabulary_only: bool = False) -> float:
    """IDF-weighted share of the question's topic terms that occur in ``present`` (a token set).

    Weights come from the caller's authorised corpus (``n`` units, document frequencies ``df``). With
    ``in_vocabulary_only`` the share is taken over the terms the corpus contains: a term no authorised unit
    contains cannot occur in any hit, so it does not discriminate between hits (domain relevance accounts
    for it instead)."""
    terms = topic_terms(question)
    if in_vocabulary_only:
        terms = {t for t in terms if df.get(t)}
        if not terms:
            return 0.0
    if not terms:
        return 1.0
    total = sum(term_weight(t, n, df) for t in terms)
    if total <= 0:
        return 1.0
    return round(sum(term_weight(t, n, df) for t in terms if t in present) / total, 4)


def _v1_coverage(hit, question: str) -> float | None:
    q = topic_terms(question)
    if not q:
        return None
    return len(q & set(tokens(f"{hit.citation.title} {hit.snippet}"))) / len(q)


def support_basis(hit, question: str, rule: str | None = None) -> str | None:
    """Why ``hit`` is sufficient evidence for ``question`` (None if it is not)."""
    if (rule or evidence_rule()) == "v2":
        return _support_v2(hit, question)
    return _support_v1(hit, question)


def related_basis(hit, question: str, rule: str | None = None) -> str | None:
    """v2 only: ``"semantic_related"`` when the hit is semantically close and in-domain but does not answer."""
    if (rule or evidence_rule()) != "v2" or _support_v2(hit, question) is not None:
        return None
    sim = getattr(hit, "semantic_similarity", None)
    if sim is None or sim < MIN_SEMANTIC_SUPPORT:
        return None
    rel = _relevance(hit)
    return "semantic_related" if rel is None or rel >= MIN_DOMAIN_COVERAGE else None


def _relevance(hit) -> float | None:
    rel = getattr(hit, "domain_relevance", None)
    return rel if rel is not None else getattr(hit, "domain_coverage", None)


def _support_v2(hit, question: str) -> str | None:
    if hit.exact_match:
        return "exact_id"
    lex = getattr(hit, "lexical_support", None)
    if lex is None:                          # hit built outside search(): unweighted coverage, conservatively
        lex = _v1_coverage(hit, question)
    rel = _relevance(hit)
    in_domain = rel is None or rel >= MIN_DOMAIN_COVERAGE
    if lex is not None and lex >= MIN_TERM_COVERAGE and in_domain:
        return "term_coverage"
    sim = getattr(hit, "semantic_similarity", None)
    if sim is not None and sim >= MIN_SEMANTIC_SUPPORT and in_domain and lex is not None \
            and lex >= MIN_CORROBORATION:
        return "semantic_corroborated"          # similarity AND partial distinctive-term overlap
    return None


def _support_v1(hit, question: str) -> str | None:
    if hit.exact_match:
        return "exact_id"
    q = topic_terms(question)
    if q:
        coverage = len(q & set(tokens(f"{hit.citation.title} {hit.snippet}"))) / len(q)
        if coverage >= MIN_TERM_COVERAGE:
            return "term_coverage"
    sim = getattr(hit, "semantic_similarity", None)
    if sim is not None and sim >= MIN_SEMANTIC_SUPPORT:
        cov = getattr(hit, "domain_coverage", None)
        if cov is None or cov >= MIN_DOMAIN_COVERAGE:
            return "semantic"
    return None


@dataclass(frozen=True)
class EvidenceAssessment:
    supported: tuple            # hits that pass the gate, in retrieval order
    bases: tuple[str, ...]      # one basis per supported hit
    candidates: int             # hits retrieval returned before the gate
    related: tuple = ()         # v2: semantically related, in-domain hits that do NOT answer
    verdict: str = ""           # v2 verdict (see ``Verdict``); v1 reports ANSWERS / NO_EVIDENCE
    rule_version: str = "v2"
    domain_relevance: float | None = None

    @property
    def abstain(self) -> bool:
        return not self.supported

    def as_dict(self) -> dict:
        if self.rule_version == "v1":
            rule = (f"v1: exact ID, or topic-term coverage >= {MIN_TERM_COVERAGE:.0%}, or cosine >= "
                    f"{MIN_SEMANTIC_SUPPORT} with project-domain coverage >= {MIN_DOMAIN_COVERAGE:.0%} "
                    "(semantic modes only)")
        else:
            rule = (f"v2: exact ID, or IDF-weighted topic-term support >= {MIN_TERM_COVERAGE:.0%} with weighted "
                    f"domain relevance >= {MIN_DOMAIN_COVERAGE:.0%}; semantic similarity alone (cosine >= "
                    f"{MIN_SEMANTIC_SUPPORT}) marks material as related, never as an answer")
        return {"candidates": self.candidates, "supported": len(self.supported), "abstained": self.abstain,
                "bases": list(self.bases), "verdict": self.verdict,
                "related": [h.citation.record_id for h in self.related],
                "domain_relevance": self.domain_relevance, "rule_version": self.rule_version, "rule": rule}


def assess(hits, question: str, *, domain_relevance: float | None = None,
           rule: str | None = None) -> EvidenceAssessment:
    rule = rule or evidence_rule()
    kept, bases, related = [], [], []
    for h in hits:
        b = support_basis(h, question, rule)
        if b is not None:
            kept.append(h)
            bases.append(b)
        elif related_basis(h, question, rule):
            related.append(h)
    if domain_relevance is None:
        domain_relevance = next((r for r in (_relevance(h) for h in hits) if r is not None), None)
    if kept:
        verdict = Verdict.ANSWERS
    elif rule == "v1":
        verdict = Verdict.NO_EVIDENCE
    elif len(topic_terms(question)) < 2:
        verdict = Verdict.AMBIGUOUS
    elif domain_relevance is not None and domain_relevance < MIN_DOMAIN_COVERAGE:
        verdict, related = Verdict.OUT_OF_DOMAIN, []
    elif related:
        verdict = Verdict.RELATED_INSUFFICIENT
    else:
        verdict = Verdict.NO_EVIDENCE
    return EvidenceAssessment(tuple(kept), tuple(bases), len(hits), tuple(related), verdict, rule,
                              domain_relevance)


def assess_result(result, question: str, rule: str | None = None) -> EvidenceAssessment:
    """``assess`` for a ``RetrievalResult``: uses its query-level domain relevance even when no hit came back."""
    return assess(result.hits, question, domain_relevance=getattr(result, "domain_relevance", None), rule=rule)
