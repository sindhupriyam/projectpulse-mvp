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
"""

from __future__ import annotations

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


def topic_terms(question: str) -> set[str]:
    return set(tokens(question)) - QUESTION_WORDS


def support_basis(hit, question: str) -> str | None:
    """Why ``hit`` is sufficient evidence for ``question`` (None if it is not)."""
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

    @property
    def abstain(self) -> bool:
        return not self.supported

    def as_dict(self) -> dict:
        return {"candidates": self.candidates, "supported": len(self.supported), "abstained": self.abstain,
                "bases": list(self.bases),
                "rule": f"exact ID, or topic-term coverage >= {MIN_TERM_COVERAGE:.0%}, or cosine >= "
                        f"{MIN_SEMANTIC_SUPPORT} with project-domain coverage >= {MIN_DOMAIN_COVERAGE:.0%} "
                        "(semantic modes only)"}


def assess(hits, question: str) -> EvidenceAssessment:
    kept, bases = [], []
    for h in hits:
        b = support_basis(h, question)
        if b is not None:
            kept.append(h)
            bases.append(b)
    return EvidenceAssessment(tuple(kept), tuple(bases), len(hits))
