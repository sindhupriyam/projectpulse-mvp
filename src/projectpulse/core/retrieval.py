"""Authorised offline retrieval (BM25 over an authorised-only corpus).

Pipeline (order is a security property; see ``RetrievalService.search``):

    1. validate identity             (caller passes a resolved Identity)
    2. validate project membership   (AccessControlService.membership)
    3. resolve each record's view    (AccessControlService.record_access)
    4. build the authorised corpus   (units only from FULL / SUMMARY / FIELDS views)
    5. apply record-level visibility (already folded into step 3)
    6. rank ONLY authorised units    (BM25Ranker.rank receives nothing else)
    7. return permitted snippets and citations

Retrieval units: architecture-doc sections, transcript segments and whole
records for everything else. A SUMMARY view contributes only the Summary
record's text, cited by the summary's own opaque ID. The parent's ID,
locator and related links are never exposed in the citation; for a RESTRICTED
parent the title is generic and the parent's ID is not even indexed for exact
matching (a non-restricted parent's ID is matchable, so asking for SOP-REL-04
finds its authorised summary). A FIELDS view contributes only allow-listed
fields.

Retrieval modes (Phase 4): ``bm25`` (default, always available), ``semantic``
and ``hybrid`` (BM25 + semantic, Reciprocal Rank Fusion). Semantic modes need
the optional local embedding model; without it the service falls back to BM25
and REPORTS the mode actually used (``RetrievalResult.mode_used``). Every mode
ranks the same authorised units, and the shared boundary below applies to all.

Chunks: architecture-doc sections, transcript segments, SOP overview and
procedure, policy statement and requirements, and whole records elsewhere.
Each ``Unit`` carries its chunk metadata (stable chunk ID, parent record,
project, source system and version, section, classification, access resource
and, for FULL views only, related IDs). A chunk never mixes records.

Ranking: Okapi BM25 (k1=1.5, b=0.75) computed over the authorised corpus only,
so even term statistics never include unauthorised documents. Exact
identifiers in the question (SOP-REL-04, ADO #4015) boost the matching unit
above any keyword score. Ties break on (record ID, unit index) for stable
output. Limitations: no semantic understanding beyond the synonym table; short
units score higher on rare terms; IDF is per project and per persona, so scores
are not comparable across personas.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import Iterable

from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.identity import Identity
from projectpulse.core.text import identifiers, tokens
from projectpulse.data.loader import COLLECTIONS
from projectpulse.data.repository import KnowledgeRepository
from projectpulse.models import (
    SOP,
    ArchitectureDoc,
    Citation,
    Classification,
    DataContract,
    DecisionRecord,
    ExportRule,
    GlossaryTerm,
    Incident,
    KnowledgeEntry,
    OnboardingChecklist,
    OnboardingProgress,
    Policy,
    ProjectManifest,
    RaciActivity,
    Record,
    ReleaseRecord,
    RiskIssue,
    Sprint,
    Summary,
    Transcript,
    WorkItem,
)

MAX_QUERY_CHARS = 1000
MAX_QUERY_TOKENS = 64
MAX_SNIPPET_CHARS = 500
MAX_TOP_K = 20
EXACT_MATCH_BONUS = 1000.0

RETRIEVABLE_COLLECTIONS = ("manifest",) + tuple(c for c in COLLECTIONS if c != "summaries")


class AccessDeniedError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


RETRIEVAL_MODES = ("bm25", "semantic", "hybrid")


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int = 5
    min_score: float = 1.0
    k1: float = 1.5
    b: float = 0.75
    mode: str = "bm25"                     # bm25 | semantic | hybrid
    semantic_min_similarity: float = 0.35  # calibrated with scripts/evaluate_retrieval.py
    rrf_k: int = 60


@dataclass(frozen=True)
class Unit:
    """One rankable chunk of AUTHORISED content, with its chunk metadata.

    ``key`` is the stable chunk ID (``<record>#<n>``). ``parent_id`` is the
    record a user may cite (for a summary view: the Summary's own ID, never a
    restricted parent's). ``related_ids`` is filled for FULL views only.
    """

    key: str
    collection: str
    view: View
    text: str
    citation: Citation
    identifiers: frozenset[str]
    terms: tuple[str, ...] = field(compare=False, default=())
    parent_id: str = ""
    project_id: str = ""
    source_system: str = ""
    source_version: str = ""
    section: str | None = None
    classification: str = ""
    access_resource: str = ""
    related_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Hit:
    citation: Citation
    snippet: str
    score: float
    view: View
    collection: str
    exact_match: bool
    semantic_similarity: float | None = None   # set only when a semantic mode actually ran
    # Share of the question's topic terms that occur anywhere in the caller's AUTHORISED corpus
    # for this search (Phase 6). Set together with ``semantic_similarity``; a number, never content.
    domain_coverage: float | None = None
    # Phase 8 (evidence rule v2): IDF-weighted share of the question's topic terms found in THIS hit's
    # title and text, and in the caller's whole authorised corpus. Weights come from the authorised
    # corpus of this request only. Numbers, never content.
    lexical_support: float | None = None
    domain_relevance: float | None = None


@dataclass(frozen=True)
class RetrievalResult:
    hits: tuple[Hit, ...]
    query_identifiers: frozenset[str]
    authorised_units: int
    mode_requested: str = "bm25"
    mode_used: str = "bm25"
    fallback_reason: str | None = None
    #: Phase 8: IDF-weighted project-domain relevance of the query over the authorised corpus.
    domain_relevance: float | None = None


# --------------------------------------------------------------------------- #
# Ranking
# --------------------------------------------------------------------------- #


class BM25Ranker:
    """Deterministic BM25. Receives only authorised units."""

    name = "bm25"

    def rank(self, units: list[Unit], query: str, config: RetrievalConfig) -> list[tuple[Unit, float, bool]]:
        q_terms = list(dict.fromkeys(tokens(query)))[:MAX_QUERY_TOKENS]
        q_ids = identifiers(query)
        if not units or (not q_terms and not q_ids):
            return []
        n = len(units)
        avgdl = sum(len(u.terms) for u in units) / n or 1.0
        df: Counter[str] = Counter()
        for u in units:
            df.update(set(u.terms))
        scored = []
        for idx, u in enumerate(units):
            tf = Counter(u.terms)
            dl = len(u.terms) or 1
            score = 0.0
            for t in q_terms:
                f = tf.get(t, 0)
                if not f:
                    continue
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * f * (config.k1 + 1) / (f + config.k1 * (1 - config.b + config.b * dl / avgdl))
            exact = bool(q_ids & u.identifiers)
            if exact:
                score += EXACT_MATCH_BONUS
            if exact or score >= config.min_score:
                scored.append((u, score, exact, idx))
        scored.sort(key=lambda x: (-round(x[1], 9), x[0].citation.record_id, x[3]))
        return [(u, s, e) for u, s, e, _ in scored]


# --------------------------------------------------------------------------- #
# Retrieval service
# --------------------------------------------------------------------------- #


class RetrievalService:
    def __init__(self, repo: KnowledgeRepository, access: AccessControlService,
                 ranker=None, config: RetrievalConfig | None = None, encoder=None,
                 encoder_unavailable_reason: str | None = None):
        """``ranker``: a custom strategy (used as-is for every search).
        ``encoder``: an optional local embedding encoder for semantic/hybrid
        modes; ``None`` means those modes fall back to BM25."""
        self._repo = repo
        self._access = access
        self._custom_ranker = ranker
        self._ranker = ranker or BM25Ranker()
        self._config = config or RetrievalConfig()
        self._encoder = encoder
        self._encoder_reason = encoder_unavailable_reason or (None if encoder else "EMBEDDING_MODEL_UNAVAILABLE")
        self._strategies: dict[str, object] = {}
        self._vocab_memo: dict[tuple, frozenset[str]] = {}   # unit text -> tokens (domain coverage only)
        self._stats_memo: dict[tuple, tuple[int, dict[str, int]]] = {}   # authorised corpus -> (N, df)
        self._names = {e.id: e.display_name for e in repo.employees.values()}
        self._roles = {r.id: r.name for r in repo.roles.values()}
        # Reverse links (record -> same-project records that list it in related_ids),
        # used only by authorised traversal; holds IDs, never content.
        self._incoming: dict[str, tuple[str, ...]] = {}
        self.corpus_version = ""
        self.refresh()

    def refresh(self) -> str:
        """Rebuild derived, content-free state after the approved corpus changed (Phase 6 write-back).

        The authorised corpus itself is rebuilt from the repository on every request, so a newly
        approved entry is searchable by BM25 at once. Embedding vectors are keyed by (project,
        model, text): a new entry is embedded only when it enters an authorised corpus, and a
        removed entry's vector can never be ranked because only units of the current authorised
        corpus are scored. Nothing global or unrestricted is rebuilt."""
        incoming: dict[str, list[str]] = {}
        for pid in self._repo.project_ids():
            for cname in RETRIEVABLE_COLLECTIONS:
                if cname == "manifest":
                    continue
                for rec in self._repo.collection(pid, cname):
                    for target in rec.related_ids:
                        incoming.setdefault(target, []).append(rec.id)
        self._incoming = {k: tuple(sorted(set(v))) for k, v in incoming.items()}
        self.corpus_version = getattr(self._repo, "corpus_version", "baseline")
        return self.corpus_version

    # -- modes ------------------------------------------------------------ #

    @property
    def semantic_available(self) -> bool:
        return self._encoder is not None

    @property
    def encoder_unavailable_reason(self) -> str | None:
        return None if self._encoder is not None else self._encoder_reason

    @property
    def default_mode(self) -> str:
        return self._config.mode if self._config.mode in RETRIEVAL_MODES else "bm25"

    def _strategy(self, mode: str | None, project_id: str | None = None) -> tuple[object, str, str, str | None]:
        """-> (strategy, mode_requested, mode_used, fallback_reason). Never raises for a bad mode."""
        if self._custom_ranker is not None:
            name = getattr(self._custom_ranker, "name", "custom")
            return self._custom_ranker, name, name, None
        requested = mode if mode in RETRIEVAL_MODES else self.default_mode
        if requested == "bm25":
            return self._ranker, requested, "bm25", None
        if self._encoder is None:
            return self._ranker, requested, "bm25", self._encoder_reason
        key = (requested, project_id)
        if key not in self._strategies:
            from projectpulse.core.ranking import HybridRetriever, SemanticRetriever   # avoid import cycle
            semantic = SemanticRetriever(self._scoped_encoder(project_id),
                                         min_similarity=self._config.semantic_min_similarity)
            self._strategies[key] = semantic if requested == "semantic" else \
                HybridRetriever([self._ranker, semantic], k=self._config.rrf_k)
        return self._strategies[key], requested, requested, None

    def _scoped_encoder(self, project_id: str | None):
        """Project-namespaced view of the embedding cache (vectors never shared across projects)."""
        scoped = getattr(self._encoder, "scoped", None)
        return scoped(project_id or "") if scoped else self._encoder

    def semantic_ready(self, identity: Identity | None, project_id: str | None) -> bool:
        """True when the caller's AUTHORISED corpus is already embedded (no first-query delay).
        Computes nothing and reveals no content; False without the model or membership."""
        if self._encoder is None or not self._access.membership(identity, project_id).allowed:
            return False
        enc = self._scoped_encoder(project_id)
        cached = getattr(enc, "cached", None)
        if cached is None:
            return True                       # encoder without a cache: nothing to warm
        from projectpulse.core.ranking import unit_text
        return cached([unit_text(u) for u in self.authorised_units(identity, project_id)])

    # Step 3-5: authorised corpus
    def authorised_units(self, identity: Identity, project_id: str,
                         collections: Iterable[str] | None = None) -> list[Unit]:
        wanted = set(collections) if collections else set(RETRIEVABLE_COLLECTIONS)
        units: list[Unit] = []
        for cname in RETRIEVABLE_COLLECTIONS:
            if cname not in wanted:
                continue
            records = (self._repo.manifest(project_id),) if cname == "manifest" else self._repo.collection(project_id, cname)
            for rec in records:
                access = self._access.record_access(identity, project_id, rec)
                if access.view is View.NONE:
                    continue
                units.extend(self._units(cname, rec, access))
        return units

    def search(self, identity: Identity | None, project_id: str | None, query: str, *,
               collections: Iterable[str] | None = None, top_k: int | None = None,
               mode: str | None = None) -> RetrievalResult:
        # Steps 1-2: identity + membership, before touching any content.
        decision = self._access.membership(identity, project_id)
        if identity is None or not decision.allowed:
            raise AccessDeniedError(decision.reason.value)
        query = (query or "")[:MAX_QUERY_CHARS]
        k = max(1, min(top_k or self._config.top_k, MAX_TOP_K))
        units = self.authorised_units(identity, project_id, collections)
        strategy, requested, used, fallback = self._strategy(mode, project_id)
        ranked = strategy.rank(units, query, self._config)
        # Shared security boundary for every ranking strategy: keep only the
        # exact Unit objects that were handed in (no injected or altered units).
        handed_in = {id(u) for u in units}
        ranked = [r for r in ranked if id(r[0]) in handed_in]
        hits: list[Hit] = []
        picked: list[Unit] = []
        seen_records: set[str] = set()
        seen_text: set[str] = set()
        for unit, score, exact in ranked:
            rid = unit.citation.record_id
            norm = " ".join(unit.text.lower().split())
            if rid in seen_records or norm in seen_text:
                continue
            seen_records.add(rid)
            seen_text.add(norm)
            hits.append(Hit(unit.citation, _clip(unit.text), round(score, 4), unit.view, unit.collection, exact))
            picked.append(unit)
            if len(hits) >= k:
                break
        if hits and used in ("semantic", "hybrid") and self._encoder is not None:
            from projectpulse.core.ranking import _similarities, encode_query, unit_text
            enc = self._scoped_encoder(project_id)                # cached vectors; no new content
            sims = _similarities(encode_query(enc, query), enc.encode([unit_text(u) for u in picked]))
            cov = self._domain_coverage(units, query)
            hits = [Hit(h.citation, h.snippet, h.score, h.view, h.collection, h.exact_match, round(sim, 4), cov)
                    for h, sim in zip(hits, sims)]
        # Phase 8: weighted lexical support and domain relevance (authorised corpus statistics only).
        from dataclasses import replace

        from projectpulse.core.evidence import weighted_coverage
        n, df = self._term_stats(units)
        relevance = weighted_coverage(query, self._vocab_of(units), n, df)
        hits = [replace(h, lexical_support=weighted_coverage(query, self._tokens_of(u), n, df,
                                                           in_vocabulary_only=False),
                        domain_relevance=relevance) for h, u in zip(hits, picked)]
        return RetrievalResult(tuple(hits), identifiers(query), len(units), requested, used, fallback, relevance)

    # -- Phase 8: authorised corpus statistics (numbers only, in memory) -------------------- #

    def _tokens_of(self, u: Unit) -> frozenset[str]:
        key = (u.citation.record_id, u.citation.version, u.text)
        memo = self._vocab_memo
        if key not in memo:
            memo[key] = frozenset(tokens(f"{u.citation.title} {u.text}"))
        return memo[key]

    def _vocab_of(self, units: list[Unit]) -> frozenset[str]:
        n, df = self._term_stats(units)
        return frozenset(df)

    def _term_stats(self, units: list[Unit]) -> tuple[int, dict[str, int]]:
        """(N, document frequency per token) over exactly these units: the caller's authorised corpus."""
        key = tuple((u.citation.record_id, u.citation.version, u.citation.section) for u in units)
        cached = self._stats_memo.get(key)
        if cached is None:
            df: Counter = Counter()
            for u in units:
                df.update(self._tokens_of(u))
            cached = (len(units), dict(df))
            if len(self._stats_memo) > 64:            # bounded: one entry per distinct authorised corpus
                self._stats_memo.clear()
            self._stats_memo[key] = cached
        return cached

    def domain_relevance(self, identity: Identity | None, project_id: str | None, query: str) -> float | None:
        """Phase 8: IDF-weighted domain relevance of ``query`` over the caller's authorised corpus
        (None if not a member). A number only; reveals no content."""
        if identity is None or not self._access.membership(identity, project_id).allowed:
            return None
        from projectpulse.core.evidence import weighted_coverage
        units = self.authorised_units(identity, project_id)
        n, df = self._term_stats(units)
        return weighted_coverage(query, frozenset(df), n, df)

    def domain_coverage(self, identity: Identity | None, project_id: str | None, query: str) -> float | None:
        """Project-domain coverage of ``query`` over the caller's authorised corpus (None if not a member).
        Returns a number only; reveals no content."""
        if identity is None or not self._access.membership(identity, project_id).allowed:
            return None
        return self._domain_coverage(self.authorised_units(identity, project_id), query)

    def _domain_coverage(self, units: list[Unit], query: str) -> float:
        """Share of the query's topic terms present in the vocabulary of ``units`` (the caller's
        authorised corpus for this search). Token sets are memoised per unit text, in memory."""
        from projectpulse.core.evidence import topic_terms
        from projectpulse.core.text import tokens
        terms = topic_terms(query)
        if not terms:
            return 1.0
        memo = self._vocab_memo
        vocab: set[str] = set()
        for u in units:
            key = (u.citation.record_id, u.citation.version, u.text)
            if key not in memo:
                memo[key] = frozenset(tokens(f"{u.citation.title} {u.text}"))
            vocab |= memo[key]
        return round(len(terms & vocab) / len(terms), 4)

    def open(self, identity: Identity | None, project_id: str | None, record_id: str) -> Unit | None:
        """Re-authorise and return the content behind a citation, or None.

        FULL/FIELDS records open by their own ID; summaries open by the
        summary's opaque ID and return only the summary text. A record whose
        view is SUMMARY is never opened by its own (parent) ID.
        """
        if not self._access.membership(identity, project_id).allowed:
            return None
        rec = self._repo.get(record_id)
        if rec is None or rec.project_id != project_id:
            return None
        if isinstance(rec, Summary):
            parent = self._repo.get(rec.summarises_id)
            if parent is None or parent.project_id != project_id:
                return None
            access = self._access.record_access(identity, project_id, parent)
            if access.view is View.SUMMARY and access.summary is not None and access.summary.id == rec.id:
                return self._summary_unit(parent, rec)
            return None
        access = self._access.record_access(identity, project_id, rec)
        if access.view not in (View.FULL, View.FIELDS):
            return None
        units = self._units(self._collection_of(rec), rec, access)
        if not units:
            return None
        if len(units) == 1:
            return units[0]
        first = units[0]
        return Unit(first.key, first.collection, first.view, "\n".join(u.text for u in units),
                    _with_section(first.citation, None), first.identifiers, first.terms)

    def related(self, identity: Identity | None, project_id: str | None, record_id: str, *,
                max_hops: int = 1, limit: int = 10, reverse: bool = False,
                collections: Iterable[str] | None = None) -> tuple[Hit, ...]:
        """Authorised relationship traversal over ``related_ids`` (design, Phase 3).

        * Starts only from a record the caller may read in FULL. Links are never
          followed out of a SUMMARY or FIELDS view (those views do not include
          the relationships).
        * Every neighbour is re-authorised with ``record_access`` and must be in
          the same project. Unauthorised neighbours are skipped silently, so
          their existence is not revealed.
        * Neighbours with a SUMMARY view contribute their summary unit only, and
          are not expanded further.
        * ``reverse=True`` also follows incoming links (records in the same
          project that list this one), e.g. SOP -> the RACI activities citing it.
        * Bounded (at most 3 hops, ``limit`` hits) and cycle-safe (every record
          is visited at most once).
        * ``collections`` optionally restricts which neighbour collections are
          returned (traversal still passes only through authorised records).
        """
        wanted = set(collections) if collections else None
        if not self._access.membership(identity, project_id).allowed:
            return ()
        start = self._repo.get(record_id)
        if start is None or start.project_id != project_id or isinstance(start, Summary):
            return ()
        if self._access.record_access(identity, project_id, start).view is not View.FULL:
            return ()
        seen = {start.id}
        frontier = [start]
        hits: list[Hit] = []
        for _hop in range(max(0, min(max_hops, 3))):
            nxt = []
            for rec in frontier:
                links = tuple(rec.related_ids) + (self._incoming.get(rec.id, ()) if reverse else ())
                for rid in links:
                    if rid in seen:
                        continue
                    seen.add(rid)
                    nb = self._repo.get(rid)
                    if nb is None or nb.project_id != project_id or isinstance(nb, Summary):
                        continue
                    access = self._access.record_access(identity, project_id, nb)
                    if access.view is View.NONE:
                        continue
                    if access.view is View.FULL:
                        nxt.append(nb)
                    cname = self._collection_of(nb)
                    if wanted is not None and cname not in wanted:
                        continue
                    units = self._units(cname, nb, access)
                    if not units:
                        continue
                    u = units[0]
                    hits.append(Hit(u.citation, _clip(u.text), 0.0, u.view, u.collection, False))
                    if len(hits) >= limit:
                        return tuple(hits)
            frontier = nxt
        return tuple(hits)

    # -- unit construction ------------------------------------------------ #

    def _collection_of(self, rec: Record) -> str:
        if isinstance(rec, ProjectManifest):
            return "manifest"
        for cname, cls in COLLECTIONS.items():
            if type(rec) is cls:
                return cname
        return "unknown"

    def _citation(self, rec: Record, section: str | None = None) -> Citation:
        return Citation(record_id=rec.id, title=rec.source.title, source_system=rec.source.system,
                        locator=rec.source.locator, project_id=rec.project_id, version=rec.version,
                        section=section)

    def _make(self, cname: str, rec: Record, view: View, text: str, citation: Citation,
              ids: Iterable[str], idx: int = 0) -> Unit:
        terms = tuple(tokens(f"{citation.title}\n{text}"))
        full = view is View.FULL
        return Unit(f"{citation.record_id}#{idx}", cname, view, text, citation, frozenset(ids), terms,
                    parent_id=citation.record_id, project_id=citation.project_id,
                    source_system=citation.source_system.value, source_version=citation.version,
                    section=citation.section,
                    classification=(rec.classification.value if full or view is View.FIELDS else "SUMMARY"),
                    access_resource=rec.access.resource,
                    related_ids=tuple(rec.related_ids) if full else ())

    def _summary_unit(self, parent: Record, summary) -> Unit:
        restricted = parent.classification is Classification.RESTRICTED
        title = "Authorised summary of a restricted document" if restricted else summary.source.title
        slug = summary.source.locator.split("/")[3]
        citation = Citation(record_id=summary.id, title=title, source_system=summary.source.system,
                            locator=f"sim://summary/{slug}/{summary.id}", project_id=summary.project_id,
                            version=summary.version, section="Pre-sanitised summary")
        # A restricted parent's ID is never indexed. A non-restricted parent's ID
        # is matchable, so "What does SOP-REL-04 say?" finds its summary, but the
        # citation still carries only the summary's own ID and locator.
        ids = {summary.id} if restricted else {summary.id, parent.id}
        return self._make(self._collection_of(parent), parent, View.SUMMARY, summary.text, citation, ids)

    def _units(self, cname: str, rec: Record, access) -> list[Unit]:
        if access.view is View.SUMMARY:
            return [self._summary_unit(rec, access.summary)]
        if access.view is View.FIELDS:
            parts = [f"{f}: {_fmt(getattr(rec, f, None))}" for f in access.fields if getattr(rec, f, None) is not None]
            title = getattr(rec, "title", None) if "title" in access.fields else f"{type(rec).__name__} record"
            cit = Citation(record_id=rec.id, title=title, source_system=rec.source.system,
                           locator=rec.source.locator, project_id=rec.project_id, version=rec.version,
                           section="Allow-listed fields")
            return [self._make(cname, rec, View.FIELDS, "; ".join(parts), cit, {rec.id})]
        return self._full_units(cname, rec)

    def _full_units(self, cname: str, rec: Record) -> list[Unit]:
        n, r = self._names, self._roles
        ids = {rec.id}
        mk = lambda text, section=None, idx=0: self._make(cname, rec, View.FULL, text, self._citation(rec, section), ids, idx)  # noqa: E731

        if isinstance(rec, ArchitectureDoc):
            return [mk(f"{s.heading}: {s.body}", s.heading, i) for i, s in enumerate(rec.sections)]
        if isinstance(rec, Transcript):
            return [mk(f"{n.get(s.speaker_id, s.speaker_id)}: {s.text}",
                       f"Segment {s.seq} at {s.timestamp} ({s.kind.value.lower()})", i)
                    for i, s in enumerate(rec.segments)]
        if isinstance(rec, ProjectManifest):
            gov = "; ".join(f"{a.approval_type.replace('_', ' ').lower()}: {n.get(a.approver_id)}, "
                            f"{a.sla_hours}-hour SLA, {a.reference_id}" for a in rec.governance)
            team = "; ".join(f"{n.get(m.employee_id)} ({r.get(m.role_id)})" for m in rec.memberships)
            return [mk(f"{rec.name}. {rec.description} Domain: {rec.business_domain}.", "Overview", 0),
                    mk(f"Approval authorities: {gov}.", "Governance", 1),
                    mk(f"Team: {team}.", "Team", 2)]
        if isinstance(rec, SOP):
            appr = f" Approver: {n.get(rec.approver_id)}, SLA {rec.sla_hours} hours." if rec.approver_id else ""
            return [mk(f"{rec.title}. Purpose: {rec.purpose} Scope: {rec.scope}{appr}", "Purpose and scope", 0),
                    mk(f"{rec.title}. Steps: " + " ".join(f"({i}) {s}" for i, s in enumerate(rec.steps, 1)),
                       "Procedure", 1)]
        if isinstance(rec, Policy):
            appr = f" Approver: {n.get(rec.approver_id)}, SLA {rec.sla_hours} hours." if rec.approver_id else ""
            return [mk(f"{rec.title}. {rec.statement}", "Policy statement", 0),
                    mk(f"{rec.title}. Requirements: " + " ".join(rec.requirements) + appr, "Requirements", 1)]
        if isinstance(rec, ExportRule):
            appr = f" Approver: {n.get(rec.approver_id)}, SLA {rec.sla_hours} hours." if rec.approver_id else ""
            return [mk(f"Rule for tier {rec.data_tier} from {rec.source_region} to {rec.target_region}: "
                       f"{rec.decision.value} under {rec.policy_id}. Controls: "
                       f"{'; '.join(rec.required_controls) or 'none'}.{appr} {rec.rationale}", "Rule")]
        if isinstance(rec, RaciActivity):
            asg = "; ".join(f"{a.letter.value}: {n.get(a.employee_id)} ({r.get(a.role_id)})" for a in rec.assignments)
            return [mk(f"RACI for {rec.activity} ({rec.phase}). {asg}", "RACI")]
        if isinstance(rec, Sprint):
            return [mk(f"{rec.name} ({rec.iteration_path}), {rec.start_date} to {rec.end_date}, "
                       f"{rec.state.value.lower()}. Goal: {rec.goal}", "Sprint")]
        if isinstance(rec, WorkItem):
            extra = ""
            if rec.blocked_by:
                extra += " Blocked by: " + ", ".join(f"#{b.removeprefix('WI-')}" for b in rec.blocked_by) + "."
            if rec.blocked_reason:
                extra += f" Blocker: {rec.blocked_reason}"
            return [mk(f"ADO #{rec.ado_id} {rec.type.value}: {rec.title}. State: {rec.state.value}. "
                       f"Assignee: {n.get(rec.assignee_id)}. Points: {rec.story_points}. {rec.description}{extra}",
                       "Work item")]
        if isinstance(rec, DecisionRecord):
            return [mk(f"{rec.title}. Context: {rec.context} Decision: {rec.decision} Consequences: "
                       + "; ".join(rec.consequences), "Decision")]
        if isinstance(rec, RiskIssue):
            return [mk(f"{rec.kind.value.title()}: {rec.title}. {rec.description} Status: {rec.status}. "
                       f"Impact: {rec.impact.value}. Mitigation: {rec.mitigation}", "Register entry")]
        if isinstance(rec, Incident):
            return [mk(f"{rec.title} ({rec.severity}). {rec.summary} Root cause: {rec.root_cause} "
                       f"Resolution: {rec.resolution} Lessons: " + "; ".join(rec.lessons), "Post-incident review")]
        if isinstance(rec, DataContract):
            flds = "; ".join(f"{f.name} ({'PII, ' if f.pii else ''}{f.handling})" for f in rec.fields)
            return [mk(f"{rec.name}: {rec.dataset}, tier {rec.data_tier}, region {rec.region}, "
                       f"{rec.producer} to {rec.consumer}. Fields: {flds}. Freshness: {rec.freshness_sla}. "
                       f"Checks: " + "; ".join(rec.quality_checks), "Contract")]
        if isinstance(rec, ReleaseRecord):
            return [mk(f"Release {rec.version_label} ({rec.environment}): {rec.status.value}. {rec.change_summary} "
                       f"Approval reference: {rec.approval_reference_id}. Rollback: {rec.rollback_plan}", "Release")]
        if isinstance(rec, OnboardingChecklist):
            return [mk(f"{rec.title}. " + " ".join(f"Day {i.day}: {i.text}" for i in rec.items), "Checklist")]
        if isinstance(rec, OnboardingProgress):
            return [mk(f"Onboarding progress for {n.get(rec.employee_id)} on {rec.checklist_id}: "
                       f"{len(rec.completed_item_ids)} items completed as of {rec.as_of}.", "Progress")]
        if isinstance(rec, GlossaryTerm):
            return [mk(f"{rec.term}: {rec.definition}", "Glossary")]
        if isinstance(rec, KnowledgeEntry):
            return [mk(f"Q: {rec.question} A: {rec.answer}", "Approved KB entry")]
        return []


def _fmt(v) -> str:
    if isinstance(v, tuple):
        return ", ".join(str(getattr(x, "value", x)) for x in v) or "none"
    return str(getattr(v, "value", v))


def _clip(text: str) -> str:
    return text if len(text) <= MAX_SNIPPET_CHARS else text[: MAX_SNIPPET_CHARS - 3] + "..."


def _with_section(c: Citation, section: str | None) -> Citation:
    return Citation(record_id=c.record_id, title=c.title, source_system=c.source_system, locator=c.locator,
                    project_id=c.project_id, version=c.version, section=section)

