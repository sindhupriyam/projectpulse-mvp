"""Phase 6: handover, quiz and knowledge-loop UI in the Streamlit developer preview (headless AppTest)."""

from __future__ import annotations

import pytest

pytest.importorskip("streamlit")

from conftest import GAP_QUESTION  # noqa: E402
from test_streamlit_preview import FORBIDDEN_UI_TEXT, _all_text, _ask, _persona, app  # noqa: E402,F401

FINGERPRINTS = ("dual-token window", "phx_rekey_backfill", "token_version")


def _expander_labels(at) -> list[str]:
    return [str(e.label) for e in at.expander]


def _form_button(at, label):
    return next(b for b in at.button if b.label == label)


def test_onboarding_package_card(app):
    at = _ask(app, "I am new to this project. Where should I start?")
    labels = " ".join(_expander_labels(at))
    for title in ("Objectives", "Architecture walkthrough", "KT sessions", "Day-1 checklist", "Learning sequence",
                  "Experts and escalation"):
        assert title in labels
    text = _all_text(at)
    assert "Onboarding package for Karthik S." in text
    assert not any(f in text for f in FORBIDDEN_UI_TEXT)


def test_kt_and_gotcha_cards(app):
    at = _ask(app, "Prepare me for my first KT session")
    text = _all_text(at)
    assert "synthetic transcript" in text and "Unresolved:" in text and "TR-PHX-KT-03#seq8" in text
    at = _ask(at, "What technical gotchas should I know?")
    assert "Gotcha" in _all_text(at) or "gotcha" in _all_text(at)


def test_quiz_has_no_answers_before_submission_and_feedback_after(app):
    at = _ask(app, "Give me a readiness quiz")
    text = _all_text(at)
    assert "not a performance assessment" in text
    assert len(at.radio) >= 3
    assert "Your answer" not in text and "Sources:" not in text
    for r in at.radio:
        if r.options and r.options[0].startswith("A."):
            r.set_value(r.options[0])
    next(c for c in at.checkbox if "submit these answers" in c.label).check()
    _form_button(at, "Submit answers").click().run()
    assert not at.exception
    text = _all_text(at)
    assert any("Readiness self-check result" in str(h.value) for h in at.subheader)
    assert "Score " in text and "Sources:" in text and "not a performance assessment" in text


def test_checklist_update_is_an_explicit_form(app):
    at = _ask(app, "Show my onboarding progress")
    assert any(b.label == "Update item" for b in at.button)
    text = _all_text(at)
    assert "Karthik S." in text


def test_people_manager_progress_view_has_no_update_form(app):
    _persona(app, "PER-PHX-PM")
    at = _ask(app, "Show my direct reports' onboarding progress")
    assert not any(b.label == "Update item" for b in at.button)
    assert "view only" in _all_text(at)


def test_full_knowledge_loop_in_the_ui(app):
    at = _ask(app, GAP_QUESTION)
    text = _all_text(at)
    assert "No authorised evidence" in text and "routed to Vikram Menon" in text   # Phase 7: readable status badge
    assert not any(f in text for f in FINGERPRINTS)
    next(c for c in at.checkbox if "submit this question" in c.label).check()
    _form_button(at, "Submit knowledge-gap request").click().run()
    text = _all_text(at)
    assert "KGR-PHX-0001" in text and "AWAITING_EXPERT" in text and "No Teams message" in text
    # The designated expert releases the simulated response.
    _persona(at, "PER-PHX-TL")
    next(b for b in at.button if b.label.startswith("Release simulated expert response")).click().run()
    text = _all_text(at)
    assert "PENDING_REVIEW" in text and "Proposed KB-PHX-014" in text and "Simulated MVP exception" in text
    assert "Full Stack Developer" in text                       # listed as excluded
    next(c for c in at.checkbox if "reviewed the proposed content" in c.label).check()
    _form_button(at, "Approve and publish").click().run()
    assert not at.exception
    assert "now published" in _all_text(at)
    # Karthik now gets the answer, citing KB-PHX-014.
    _persona(at, "PER-PHX-DE")
    at = _ask(at, GAP_QUESTION)
    assert "KB-PHX-014" in _all_text(at)
    # Tom (Full Stack Developer) does not.
    _persona(at, "PER-PHX-FSD")
    at = _ask(at, GAP_QUESTION)
    text = _all_text(at)
    assert "KB-PHX-014" not in text and not any(f in text for f in FINGERPRINTS)
