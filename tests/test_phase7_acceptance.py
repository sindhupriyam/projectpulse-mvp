"""Phase 7 acceptance audit: focused regression tests for the gaps the audit found or left untested.

- A project command typed into a used chat never mixes projects in one thread.
- One submission per issued quiz form (rerun-safe); retakes issue a new quiz.
- Stale workflow controls disappear on a persona switch and nothing executes.
- Restricted sprint data never reaches chart specs, tables or any element payload of aggregate personas.
- The flagship knowledge loop: pending content stays restricted, duplicates are refused, the published entry is
  cited for Karthik and cannot be retrieved or opened by the Full Stack persona.
- The context strip shows the retrieval mode the last answer actually used.
"""

from __future__ import annotations

import pytest

pytest.importorskip("streamlit")

from conftest import GAP_QUESTION  # noqa: E402
from projectpulse.core.contracts import ResponseStatus  # noqa: E402
from projectpulse.core.session import PulseSession  # noqa: E402
from test_streamlit_preview import _all_text, _ask, _persona, _sources, app  # noqa: E402,F401
from ui.conversations import ConversationStore  # noqa: E402

FINGERPRINTS = ("dual-token window", "phx_rekey_backfill", "token_version")
RESTRICTED_SPRINT = ("Priya", "Rahul", "Vikram", "Ananya", "4015", "4018", "tokenisation", "sign-off")


def _payload(at) -> str:
    """Every element's serialised protobuf: text, chart specs, dataframes (Arrow bytes), labels, help text.

    The simulated persona switcher is excluded: by design it lists every demo persona's name and role.
    """
    out = []

    def walk(node):
        proto = getattr(node, "proto", None)
        if proto is not None and getattr(node, "key", None) != "persona_select":
            out.append(str(proto))
        for child in (getattr(node, "children", None) or {}).values():
            walk(child)

    walk(at._tree)
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Conversation isolation: project commands typed into a used chat
# --------------------------------------------------------------------------- #


def _store(skill, persona):
    return ConversationStore(lambda p, sid: PulseSession(skill, p, session_id=sid), persona, id_prefix="t")


def test_project_command_in_a_used_chat_opens_a_new_chat(skill):
    store = _store(skill, "PER-PHX-FL")
    store.ask("How is the current sprint progressing?")
    phoenix = store.current
    resp = store.ask("/pulse_project_2 How is the current sprint progressing?")
    assert resp.status is ResponseStatus.SUCCESS
    atlas = store.current
    assert atlas is not phoenix and atlas.project_id == "PRJ-ATL"
    assert phoenix.project_id == "PRJ-PHX" and [t.text for t in phoenix.turns()] == [
        "How is the current sprint progressing?"]                                    # thread untouched
    assert [c.project_id for c in store.visible()] == ["PRJ-ATL"]                    # listing is project-scoped


def test_project_command_in_an_empty_chat_switches_in_place(skill):
    store = _store(skill, "PER-PHX-FL")
    empty = store.current
    store.ask("/pulse_project_2")
    assert store.current is empty and empty.project_id == "PRJ-ATL"


def test_same_project_or_unauthorised_command_stays_in_the_thread(skill):
    store = _store(skill, "PER-PHX-DE")
    store.ask("Who approves production deployments?")
    conv = store.current
    store.ask("/pulse_project_1 Who approves production deployments?")             # same project
    assert store.current is conv and len(conv.turns()) == 2
    resp = store.ask("/pulse_project_3")                                             # not a member: denied
    assert resp.status is ResponseStatus.ACCESS_DENIED
    assert store.current is conv and conv.project_id == "PRJ-PHX" and len(store._conversations) == 1


# --------------------------------------------------------------------------- #
# Quiz: one submission per issued form, retake supported
# --------------------------------------------------------------------------- #


def _answer_and_submit(at):
    for r in at.radio:
        if r.options and r.options[0].startswith("A."):
            r.set_value(r.options[0])
    next(c for c in at.checkbox if "submit these answers" in c.label).check()
    next(b for b in at.button if b.label == "Submit answers").click().run()
    assert not at.exception


def test_quiz_form_submits_once_and_retake_issues_a_new_quiz(app):
    at = _ask(app, "Give me a readiness quiz")
    assert len([r for r in at.radio if r.options and r.options[0].startswith("A.")]) == 3
    _answer_and_submit(at)
    assert "Readiness self-check result" in " ".join(str(h.value) for h in at.subheader)
    assert not any(b.label == "Submit answers" for b in at.button)                  # no second submission
    assert "Ask for the readiness quiz again to retake it" in _all_text(at)
    at = _ask(at, "Give me a readiness quiz")                                         # retake
    assert any(b.label == "Submit answers" for b in at.button)
    _answer_and_submit(at)
    at = _ask(at, "Show my quiz results")
    assert "QA-PHX-0002" in _payload(at) and "QA-PHX-0003" not in _payload(at)      # exactly two attempts


def test_quiz_form_is_not_shown_to_another_persona(app):
    at = _ask(app, "Give me a readiness quiz")
    assert any(b.label == "Submit answers" for b in at.button)
    _persona(at, "PER-PHX-PO")
    assert not any(b.label == "Submit answers" for b in at.button) and not at.radio


# --------------------------------------------------------------------------- #
# Stale workflow controls across a persona switch
# --------------------------------------------------------------------------- #


def test_approval_controls_do_not_survive_a_persona_switch(app):
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    app.checkbox[0].check()
    next(b for b in app.button if "Submit simulated approval request" in b.label).click().run()
    _persona(app, "PER-PHX-CO")
    assert any(b.label == "Approve (simulated)" for b in app.button)
    _persona(app, "PER-PHX-DE")                                                       # requester again
    assert not any(b.label.startswith(("Approve", "Reject")) for b in app.button)
    assert "Submit simulated approval request" not in [b.label for b in app.button]  # old thread form not replayed
    _persona(app, "PER-PHX-CO")
    text = _all_text(app)
    assert "PENDING" in text and "Simulated approval recorded" not in text           # switching executed nothing


# --------------------------------------------------------------------------- #
# Sprint: restricted data never reaches chart metadata or element payloads
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("persona", ["PER-PHX-FL", "PER-PHX-PM"])
def test_aggregate_sprint_views_carry_no_restricted_payload(app, persona):
    _persona(app, persona)
    at = _ask(app, "How is the current sprint progressing?")
    at = _ask(at, "What is blocking Sprint 14?")
    payload = _payload(at)
    leaked = [x for x in RESTRICTED_SPRINT if x in payload]
    if persona == "PER-PHX-PM":
        # The People Manager sees team-level blockers (owners are team members), never reasons or points.
        leaked = [x for x in leaked if x in ("tokenisation", "sign-off")]
        assert "Points committed" not in payload and "story_points" not in payload
    assert leaked == [], leaked
    assert not at.get("graphviz_chart")


def test_authorised_dependency_chain_shows_4015_blocking_4018(app):
    at = _ask(app, "What is blocking #4018?")
    charts = at.get("graphviz_chart")
    assert charts
    spec = str(charts[0].proto)
    assert '\\"4015\\" -> \\"4018\\"' in spec or '"4015" -> "4018"' in spec


def test_missing_estimates_are_stated(app):
    at = _ask(app, "How is the current sprint progressing?")
    assert "Estimates complete" in _all_text(at) or "Missing estimates" in _all_text(at)


# --------------------------------------------------------------------------- #
# Flagship knowledge loop: pending restricted, duplicates refused, publication scoped
# --------------------------------------------------------------------------- #


def test_flagship_loop_pending_duplicates_and_full_stack_denial(app):
    at = _ask(app, GAP_QUESTION)
    next(c for c in at.checkbox if "submit this question" in c.label).check()
    next(b for b in at.button if b.label == "Submit knowledge-gap request").click().run()
    _persona(at, "PER-PHX-TL")
    next(b for b in at.button if b.label.startswith("Release simulated expert response")).click().run()
    assert "PENDING_REVIEW" in _all_text(at)
    # Pending: Karthik sees status only, the answer is not retrievable, and a resubmission is refused.
    _persona(at, "PER-PHX-DE")
    text = _all_text(at)
    assert "Proposed KB-PHX-014" not in text and not any(f in text for f in FINGERPRINTS)
    at = _ask(at, GAP_QUESTION)
    assert "KB-PHX-014" not in _sources(at) and not any(f in _all_text(at) for f in FINGERPRINTS)
    assert "ALREADY_REQUESTED" in _all_text(at) or "already" in _all_text(at).lower()
    assert not any(b.label == "Submit knowledge-gap request" for b in at.button)
    # Tech Lead approves; the reviewer sees classification and the derived readers.
    _persona(at, "PER-PHX-TL")
    text = _all_text(at)
    assert "RESTRICTED" in text and "Derived readers: Data Engineer, Project Architect, Tech Lead" in text
    next(c for c in at.checkbox if "reviewed the proposed content" in c.label).check()
    next(b for b in at.button if b.label == "Approve and publish").click().run()
    # Karthik: the answer cites KB-PHX-014 as a source.
    _persona(at, "PER-PHX-DE")
    at = _ask(at, GAP_QUESTION)
    assert "KB-PHX-014" in _sources(at)
    # Full Stack persona: neither retrieval nor a direct request by ID reveals it.
    _persona(at, "PER-PHX-FSD")
    for q in (GAP_QUESTION, "Show me KB-PHX-014"):
        at = _ask(at, q)
        assert "KB-PHX-014" not in _sources(at) and not any(f in _payload(at) for f in FINGERPRINTS)


# --------------------------------------------------------------------------- #
# Retrieval status: the mode actually used
# --------------------------------------------------------------------------- #


def test_context_strip_reports_the_mode_the_last_answer_used(app):
    assert "last answer" not in _all_text(app)
    at = _ask(app, "What is the escalation process for a failed deployment?")
    assert "last answer: BM25" in _all_text(at) or "last answer: Structured lookup" in _all_text(at)


def test_missing_model_shows_a_visible_bm25_fallback(tmp_path, monkeypatch):
    """No model files: the settings say so, and an answer reports the mode actually used and why."""
    import streamlit as st
    from streamlit.testing.v1 import AppTest
    from test_streamlit_preview import APP

    empty = tmp_path / "no-model"
    empty.mkdir()
    monkeypatch.setenv("PULSE_EMBEDDING_MODEL_DIR", str(empty))
    monkeypatch.setenv("PULSE_RETRIEVAL_MODE", "hybrid")                 # the configured preference
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    text = _all_text(at)
    assert "semantic and hybrid unavailable" in text and "Retrieval: BM25" in text
    at = _ask(at, GAP_QUESTION)
    text = _all_text(at)
    assert "last answer: BM25" in text and "fell back from hybrid" in text
    assert "Hybrid (BM25 + semantic)" not in text                          # never claims semantic ran
    st.cache_resource.clear()
