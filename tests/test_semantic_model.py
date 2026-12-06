"""Integration tests with the REAL local embedding model (all-MiniLM-L6-v2 via ONNX Runtime).

Skipped automatically when the optional dependencies or model files are absent,
so the main suite never depends on a download. Run after:
    pip install -r requirements-semantic.txt && python scripts/download_embedding_model.py
"""

from __future__ import annotations

import socket

import pytest

from projectpulse.core.embeddings import load_encoder, probe_encoder

pytestmark = pytest.mark.skipif(not probe_encoder().available,
                                reason="optional local embedding model not installed")


@pytest.fixture(scope="module")
def encoder():
    enc, status = load_encoder()
    assert enc is not None, status
    return enc


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network access attempted")
    monkeypatch.setattr(socket.socket, "connect", boom)


def test_vectors_are_normalised_384d_and_meaningful(encoder):
    import numpy as np
    v = encoder.encode(["How do I deploy to production?", "Production deployment approval procedure",
                        "Recipe for banana bread"])
    assert all(x.shape == (384,) and abs(float(np.linalg.norm(x)) - 1) < 1e-4 for x in v)
    assert float(v[0] @ v[1]) > float(v[0] @ v[2]) + 0.3


def test_hybrid_search_with_real_model(repo, access, ident, encoder):
    from projectpulse.core.retrieval import RetrievalConfig, RetrievalService
    s = RetrievalService(repo, access, config=RetrievalConfig(mode="hybrid"), encoder=encoder)
    r = s.search(ident("PER-PHX-TL"), "PRJ-PHX", "What does SOP-REL-04 say?")
    assert r.mode_used == "hybrid" and r.hits[0].citation.record_id == "SOP-REL-04"
    p = s.search(ident("PER-PHX-TL"), "PRJ-PHX", "What do I look at first when the model's predictions start drifting?")
    assert {"KB-PHX-009", "SOP-ML-02"} & {h.citation.record_id for h in p.hits}
    assert all(h.semantic_similarity is not None for h in p.hits)


def test_evaluation_with_real_model_has_no_leaks(repo, access, resolver, encoder):
    from evaluate_retrieval import evaluate, load_questions, summarise
    from projectpulse.core.retrieval import RetrievalService
    s = RetrievalService(repo, access, encoder=encoder)
    for mode in ("semantic", "hybrid"):
        out = summarise(evaluate(s, resolver, load_questions(), mode))
        assert out["mode_used"] == [mode] and out["leaks"] == 0
        assert out["hit@5"] >= 0.85


def test_skill_in_hybrid_mode_reports_it(repo, tmp_path, monkeypatch):
    from projectpulse.core.contracts import PulseRequest, RequestContext
    from projectpulse.skill import PulseSkill
    monkeypatch.setenv("PULSE_RETRIEVAL_MODE", "hybrid")
    s = PulseSkill(repo, approvals_path=tmp_path / "a.json")
    assert s.retrieval_status()["semantic_available"] is True
    r = s.handle(PulseRequest("Where does the feature store live?"), RequestContext("s", "r", "PER-PHX-DE", "PRJ-PHX"))
    assert r.data["retrieval"]["mode_used"] == "hybrid" and not r.data["retrieval"]["fallback"]
    # Export decisions are untouched by retrieval mode.
    e = s.handle(PulseRequest("Can I transfer Tier 3 data from EU to India?"),
                 RequestContext("s", "r2", "PER-PHX-DE", "PRJ-PHX"))
    assert e.data["export_decision"]["status"] == "APPROVAL_REQUIRED"


def test_preview_offers_mode_selection_when_model_present(monkeypatch):
    from pathlib import Path

    import streamlit as st
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("PULSE_RETRIEVAL_MODE", "hybrid")
    st.cache_resource.clear()
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=120)
    at.run()
    assert not at.exception and at.radio and at.radio[0].value == "hybrid"
    at.chat_input[0].set_value("Where does the feature store live?").run()
    captions = " ".join(c.value for c in at.caption)
    assert "Retrieval: Hybrid (BM25 + semantic)" in captions
    at.radio[0].set_value("bm25").run()
    at.chat_input[0].set_value("Where does the feature store live?").run()
    assert "Retrieval: BM25 (lexical)" in " ".join(c.value for c in at.caption)
    st.cache_resource.clear()


# --------------------------------------------------------------------------- #
# Phase 6: the flagship knowledge loop with REAL hybrid retrieval
# --------------------------------------------------------------------------- #

def test_phase6_flagship_with_real_hybrid_retrieval(encoder, tmp_path):
    """In hybrid mode the salt-rotation question finds only RELATED material (semantic); gap detection
    classes it POSSIBLE_GAP, the loop runs, and after approval KB-PHX-014 is cited for authorised roles only."""
    from conftest import GAP_QUESTION, approve_gap, ctx, fresh_skill, gap_to_pending
    from projectpulse.core.contracts import PulseRequest, ResponseStatus
    sk = fresh_skill(tmp_path, encoder=encoder)
    before = sk.handle(PulseRequest(GAP_QUESTION, retrieval_mode="hybrid"), ctx())
    assert before.data["retrieval"]["mode_used"] == "hybrid"
    assert before.data["knowledge_gap"]["category"] in ("POSSIBLE_GAP", "KNOWLEDGE_GAP")
    assert not any(c.record_id == "KB-PHX-014" for c in before.citations)
    rid, h, _ = gap_to_pending(sk)
    pending = sk.handle(PulseRequest(GAP_QUESTION, retrieval_mode="hybrid"), ctx())
    assert not any(c.record_id == "KB-PHX-014" for c in pending.citations)
    approve_gap(sk, rid, h)
    for persona in ("PER-PHX-DE", "PER-PHX-PA", "PER-PHX-TL"):
        r = sk.handle(PulseRequest(GAP_QUESTION, retrieval_mode="hybrid"), ctx(persona))
        assert r.status is ResponseStatus.SUCCESS and r.citations[0].record_id == "KB-PHX-014"
    for persona in ("PER-PHX-FSD", "PER-PHX-UX", "PER-PHX-DS", "PER-PHX-PO"):
        for mode in ("hybrid", "semantic"):
            r = sk.handle(PulseRequest(GAP_QUESTION, retrieval_mode=mode), ctx(persona))
            assert not any(c.record_id == "KB-PHX-014" for c in r.citations)
            assert "phx_rekey_backfill" not in r.message


def test_phase9_similarity_led_answer_is_worded_as_related(encoder, tmp_path):
    """Phase 9 wording fix: when only similarity-led bases support the hits, the headline says the material is
    related (it may not answer), consistent with the POSSIBLE_GAP note. Status and gate are unchanged."""
    from conftest import GAP_QUESTION, ctx, fresh_skill
    from projectpulse.core.contracts import PulseRequest
    sk = fresh_skill(tmp_path, encoder=encoder)
    r = sk.handle(PulseRequest(GAP_QUESTION, retrieval_mode="hybrid"), ctx())
    if r.data.get("knowledge_gap", {}).get("category") == "POSSIBLE_GAP" and r.data.get("hits"):
        assert r.message.startswith("Related authorised sources") and "that match your question" not in r.message
