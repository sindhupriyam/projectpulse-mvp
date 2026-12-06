"""Phase 4: embedding provider contract, retrieval modes, fallback, cache isolation, offline.

Uses a deterministic fake encoder; no model download, no network.
"""

from __future__ import annotations

import hashlib
import socket

import numpy as np
import pytest

from conftest import FIXED_NOW
from projectpulse.config import DEFAULT_RETRIEVAL_MODE, retrieval_mode
from projectpulse.core.access_control import View
from projectpulse.core.contracts import PulseRequest, RequestContext, ResponseStatus
from projectpulse.core.embeddings import CachedEncoder, EmbeddingCache, load_encoder, probe_encoder
from projectpulse.core.ranking import Encoder
from projectpulse.core.retrieval import MAX_TOP_K, RetrievalConfig, RetrievalService


class FakeEncoder:
    """Deterministic hashed bag-of-words vectors (numpy, L2-normalised). Records every text it sees."""

    name = "fake"
    DIM = 128

    def __init__(self):
        self.seen: list[str] = []

    def encode(self, texts):
        self.seen.extend(texts)
        out = []
        for t in texts:
            v = np.zeros(self.DIM, dtype=np.float32)
            for w in t.lower().split():
                v[int(hashlib.md5(w.strip(".,?:;()").encode()).hexdigest(), 16) % self.DIM] += 1.0
            n = np.linalg.norm(v)
            out.append(v / n if n else v)
        return out


@pytest.fixture
def fake():
    return FakeEncoder()


def svc(repo, access, encoder=None, **cfg):
    return RetrievalService(repo, access, config=RetrievalConfig(**cfg), encoder=encoder)


# --------------------------------------------------------------------------- #
# Encoder availability: never downloads, explains why
# --------------------------------------------------------------------------- #

def test_probe_reports_missing_model_files(tmp_path):
    st = probe_encoder(tmp_path / "nothing-here")
    assert not st.available and st.reason in ("MODEL_FILES_MISSING", "DEPENDENCIES_MISSING")


def test_probe_reports_missing_dependencies(tmp_path, monkeypatch):
    import importlib.util
    real = importlib.util.find_spec
    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: None if name == "onnxruntime" else real(name, *a))
    assert probe_encoder(tmp_path).reason == "DEPENDENCIES_MISSING"


def test_load_encoder_never_touches_the_network(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", boom)
    enc, st = load_encoder(tmp_path / "empty")
    assert enc is None and not st.available


def test_fake_encoder_satisfies_protocol(fake):
    assert isinstance(fake, Encoder)


# --------------------------------------------------------------------------- #
# Cache isolation
# --------------------------------------------------------------------------- #

def test_cache_stores_no_text_and_is_model_scoped():
    c = EmbeddingCache("model-a")
    c.put("Restricted text about HMAC-SHA256 keys", np.ones(3))
    keys = c.keys()
    assert all(len(k) == 64 and all(ch in "0123456789abcdef" for ch in k) for k in keys)
    assert "HMAC" not in repr(c.__dict__)
    assert EmbeddingCache("model-b").key("x") != c.key("x")


def test_cached_encoder_only_encodes_new_texts(fake):
    ce = CachedEncoder(fake, "fake")
    ce.encode(["a b", "c d"])
    ce.encode(["a b", "e f"])
    assert fake.seen == ["a b", "c d", "e f"]
    assert len(ce.cache) == 3


@pytest.mark.parametrize("persona", ["PER-PHX-PO", "PER-PHX-PM", "PER-PHX-UX", "PER-PHX-FL", "PER-PHX-DS"])
def test_semantic_ranker_never_receives_restricted_candidates(repo, access, ident, persona):
    fake = FakeEncoder()
    s = svc(repo, access, CachedEncoder(fake, "fake"), mode="hybrid")
    who = ident(persona)
    query = "tokenisation pipeline keys and production break-glass steps"
    s.search(who, "PRJ-PHX", query, top_k=10)
    authorised = {f"{u.citation.title}. {u.text}" for u in s.authorised_units(who, "PRJ-PHX")}
    seen = set(fake.seen) - {query}                   # the query is encoded too (uncached)
    assert seen and seen <= authorised
    # And nothing a FULL reader would see of restricted records leaks into the embedded texts.
    for rid in ("WIKI-PHX-05", "SOP-PII-01", "SOP-ENV-02"):
        rec = repo.get(rid)
        if access.record_access(who, "PRJ-PHX", rec).view is not View.FULL:
            full_texts = {f"{u.citation.title}. {u.text}" for u in s._full_units(s._collection_of(rec), rec)}
            assert not (seen & full_texts), (persona, rid)


def test_shared_cache_holds_only_hashes_of_texts_each_persona_was_authorised_for(repo, access, ident):
    fake = FakeEncoder()
    ce = CachedEncoder(fake, "fake")
    s = svc(repo, access, ce, mode="semantic")
    po = ident("PER-PHX-PO")
    s.search(po, "PRJ-PHX", "deployment", top_k=5)
    # Phase 5: keys are project-namespaced and the query is never cached (stricter than Phase 4).
    allowed = {ce.cache.key(f"PRJ-PHX\x1f{u.citation.title}. {u.text}") for u in s.authorised_units(po, "PRJ-PHX")}
    assert set(ce.cache.keys()) <= allowed
    assert ce.cache.key("PRJ-PHX\x1fdeployment") not in ce.cache.keys() and ce.cache.key("deployment") not in \
        ce.cache.keys()


# --------------------------------------------------------------------------- #
# Modes, fallback and honest reporting
# --------------------------------------------------------------------------- #

def test_default_mode_config():
    assert DEFAULT_RETRIEVAL_MODE == "hybrid"
    assert retrieval_mode({}) == "hybrid"
    assert retrieval_mode({"PULSE_RETRIEVAL_MODE": " BM25 "}) == "bm25"
    with pytest.raises(ValueError):
        retrieval_mode({"PULSE_RETRIEVAL_MODE": "vector-db"})


@pytest.mark.parametrize("mode", ["semantic", "hybrid"])
def test_missing_model_falls_back_to_bm25_and_says_so(repo, access, ident, mode):
    s = svc(repo, access, None, mode=mode)
    r = s.search(ident("PER-PHX-DE"), "PRJ-PHX", "production deployment approval")
    assert (r.mode_requested, r.mode_used) == (mode, "bm25")
    assert r.fallback_reason == "EMBEDDING_MODEL_UNAVAILABLE"
    assert all(h.semantic_similarity is None for h in r.hits)
    bm25 = svc(repo, access, None).search(ident("PER-PHX-DE"), "PRJ-PHX", "production deployment approval")
    assert [h.citation.record_id for h in r.hits] == [h.citation.record_id for h in bm25.hits]


@pytest.mark.parametrize("mode", ["bm25", "semantic", "hybrid"])
def test_modes_report_what_ran(repo, access, ident, fake, mode):
    r = svc(repo, access, fake).search(ident("PER-PHX-DE"), "PRJ-PHX", "production deployment approval", mode=mode)
    assert r.mode_used == mode and r.fallback_reason is None
    assert all((h.semantic_similarity is None) == (mode == "bm25") for h in r.hits)


def test_unknown_mode_uses_configured_default(repo, access, ident, fake):
    r = svc(repo, access, fake, mode="hybrid").search(ident("PER-PHX-DE"), "PRJ-PHX", "deploy", mode="vector")
    assert r.mode_used == "hybrid"


@pytest.mark.parametrize("mode", ["bm25", "semantic", "hybrid"])
@pytest.mark.parametrize("query,expected", [
    ("What does SOP-REL-04 say?", "SOP-REL-04"), ("explain ADR-PHX-004", "ADR-PHX-004"),
    ("show POL-ML-04 please", "POL-ML-04"), ("Why is ADO #4015 blocked?", "WI-4015"),
])
def test_exact_identifiers_rank_first_in_every_mode(repo, access, ident, fake, mode, query, expected):
    r = svc(repo, access, fake).search(ident("PER-PHX-TL"), "PRJ-PHX", query, mode=mode)
    assert r.hits[0].citation.record_id == expected and r.hits[0].exact_match


@pytest.mark.parametrize("mode", ["semantic", "hybrid"])
def test_semantic_modes_are_deterministic_and_deduplicated(repo, access, ident, fake, mode):
    s = svc(repo, access, fake)
    runs = [[h.citation.record_id for h in s.search(ident("PER-PHX-DE"), "PRJ-PHX", "how is drift monitored",
                                                    mode=mode, top_k=10).hits] for _ in range(3)]
    assert runs[0] == runs[1] == runs[2]
    assert len(runs[0]) == len(set(runs[0]))


@pytest.mark.parametrize("mode", ["bm25", "semantic", "hybrid"])
def test_result_limits_are_configurable_and_capped(repo, access, ident, fake, mode):
    s = svc(repo, access, fake, semantic_min_similarity=0.0)
    who = ident("PER-PHX-TL")
    assert len(s.search(who, "PRJ-PHX", "data pipeline model release", mode=mode, top_k=3).hits) <= 3
    assert len(s.search(who, "PRJ-PHX", "data pipeline model release", mode=mode, top_k=999).hits) <= MAX_TOP_K


def test_semantic_threshold_allows_abstention(repo, access, ident, fake):
    s = svc(repo, access, fake, semantic_min_similarity=0.99)
    assert s.search(ident("PER-PHX-DE"), "PRJ-PHX", "zebra crossing umbrella", mode="semantic").hits == ()


@pytest.mark.parametrize("mode", ["semantic", "hybrid"])
def test_semantic_modes_respect_project_isolation(repo, access, ident, fake, mode):
    s = svc(repo, access, fake)
    r = s.search(ident("PER-ATL-TL"), "PRJ-ATL", "production deployment approval SOP-REL-04", mode=mode, top_k=20)
    assert r.hits and all(h.citation.project_id == "PRJ-ATL" for h in r.hits)
    assert all(not h.citation.record_id.startswith(("SOP-REL", "WIKI-PHX")) for h in r.hits)


# --------------------------------------------------------------------------- #
# Facade: preference field, status and honest labels
# --------------------------------------------------------------------------- #

def _skill(repo, tmp_path, encoder=None, mode="hybrid"):
    from projectpulse.skill import PulseSkill
    return PulseSkill(repo, retrieval_config=RetrievalConfig(mode=mode), encoder=encoder,
                      approvals_path=tmp_path / "a.json", clock=lambda: FIXED_NOW)


def test_skill_reports_semantic_unavailable_without_model(repo, tmp_path):
    s = _skill(repo, tmp_path, encoder=None, mode="bm25")
    st = s.retrieval_status()
    assert st["semantic_available"] is False and st["available_modes"] == ["bm25"]
    assert st["unavailable_reason"] == "DISABLED_BY_CONFIGURATION"


def test_skill_hybrid_without_model_reports_bm25(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("PULSE_EMBEDDING_MODEL_DIR", str(tmp_path / "no-model"))
    s = _skill(repo, tmp_path, encoder=None, mode="hybrid")
    r = s.handle(PulseRequest("Where does the feature store live?"), RequestContext("s", "r", "PER-PHX-DE", "PRJ-PHX"))
    info = r.data["retrieval"]
    assert info["mode_requested"] == "hybrid" and info["mode_used"] == "bm25" and info["fallback"] is True
    assert "semantic" not in r.message.lower() and "hybrid" not in r.message.lower()


def test_request_preference_selects_mode_and_grants_nothing(repo, tmp_path, fake):
    s = _skill(repo, tmp_path, encoder=fake)
    ctx = RequestContext("s", "r", "PER-PHX-PM", "PRJ-PHX")
    for mode in ("bm25", "semantic", "hybrid"):
        r = s.handle(PulseRequest("What does SOP-REL-04 say?", retrieval_mode=mode), ctx)
        assert r.status is ResponseStatus.NO_EVIDENCE                  # PM cannot read SOP-REL-04 in any mode
        assert r.data["retrieval"]["mode_used"] == mode
        assert not any(c.record_id == "SOP-REL-04" for c in r.citations)


def test_prepare_retrieval_is_explicit_and_authorised(repo, tmp_path, fake):
    s = _skill(repo, tmp_path, encoder=CachedEncoder(fake, "fake"))
    assert s.prepare_retrieval(RequestContext("s", "r", "PER-PHX-DE", "PRJ-PHX")) == {"prepared": True}
    assert s.prepare_retrieval(RequestContext("s", "r", "PER-PHX-DE", "PRJ-ATL")) == {"prepared": False}
    assert s.prepare_retrieval(RequestContext("s", "r", "PER-NOBODY", "PRJ-PHX")) == {"prepared": False}
    assert _skill(repo, tmp_path, None, "bm25").prepare_retrieval(
        RequestContext("s", "r", "PER-PHX-DE", "PRJ-PHX")) == {"prepared": False}


def test_full_pipeline_makes_no_network_calls(repo, tmp_path, fake, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    s = _skill(repo, tmp_path, encoder=fake)
    ctx = RequestContext("s", "r", "PER-PHX-DE", "PRJ-PHX")
    for q in ("Who approves production deployments?", "What happens when a deployment fails?",
              "Can I transfer Tier 3 data from EU to India?", "What is churn?"):
        assert s.handle(PulseRequest(q), ctx).status in (ResponseStatus.SUCCESS, ResponseStatus.NO_EVIDENCE)
