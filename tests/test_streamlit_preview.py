"""Smoke tests for the Phase 3 Streamlit developer preview (app.py).

Uses Streamlit's headless AppTest runner: no browser, no server, no network.
The approval store goes to a temp dir via PULSE_RUNTIME_DIR (conftest).
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parents[1] / "app.py")
FORBIDDEN_UI_TEXT = ("error_code", "PulseResponse(", "IDENTITY_UNRESOLVED", "PROJECT_NOT_AUTHORISED",
                     "ACTION_NOT_PERMITTED", "RESOURCE_NOT_PERMITTED", "Traceback", "hidden_fixture")


@pytest.fixture
def app():
    import streamlit as st
    st.cache_resource.clear()            # fresh PulseSkill bound to this test's runtime dir
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def _all_text(at) -> str:
    parts = []
    for kind in ("markdown", "caption", "success", "warning", "error", "info", "metric", "title", "text"):
        for el in getattr(at, kind):
            parts.append(str(getattr(el, "value", "")) + " " + str(getattr(el, "label", "")))
    return "\n".join(parts)


def _ask(at, text):
    at.chat_input[0].set_value(text).run()
    assert not at.exception
    return at


def _persona(at, persona_id):
    at.selectbox(key="persona_select").set_value(persona_id).run()
    assert not at.exception
    return at


def test_preview_launches_with_banner_and_offline_indicator(app):
    text = _all_text(app)
    assert "ProjectPulse" in text
    assert "SYNTHETIC DEMO" in text
    assert "offline" in text and "no network calls" in text
    assert app.selectbox(key="persona_select").value == "PER-PHX-DE"
    assert any("/pulse_project_1" in m.value for m in app.markdown)


def test_pulse_command_and_example_question(app):
    _ask(app, "/pulse")
    assert not app.exception
    app.button(key="ex-1").click().run()      # "Can I transfer Tier 3 data from EU to India?"
    text = _all_text(app)
    assert "APPROVAL_REQUIRED" in text
    assert "POL-EXP-09" in text and "Ananya Rao" in text


@pytest.mark.parametrize("question,status", [
    ("Can I send T0 data from EU to IN?", "ALLOWED"),
    ("Can I transfer Tier 3 data from EU to India?", "APPROVAL_REQUIRED"),
    ("Is moving Tier 3 data from EU to US allowed?", "BLOCKED"),
])
def test_three_decision_cards(app, question, status):
    _ask(app, question)
    text = _all_text(app)
    assert f"**{status}**" in text
    assert "not an authorisation" in text.lower() or "simulated" in text.lower()
    for bad in FORBIDDEN_UI_TEXT:
        assert bad not in text


def test_clarification_is_shown_not_guessed(app):
    _ask(app, "Can I send PII from EU to IN?")
    text = _all_text(app)
    assert "CLARIFICATION_REQUIRED" in text
    assert "**ALLOWED**" not in text and "**APPROVAL_REQUIRED**" not in text and "**BLOCKED**" not in text


def test_handover_capability_is_available(app):
    # Phase 6: Handover is no longer a placeholder (this test asserted NOT_IMPLEMENTED until Phase 5).
    _ask(app, "What should I learn on my first day?")
    text = _all_text(app)
    assert "NOT_IMPLEMENTED" not in text and "not implemented yet" not in text
    for bad in FORBIDDEN_UI_TEXT:
        assert bad not in text


def test_unauthorised_persona_gets_generic_denial_without_reasons(app):
    _persona(app, "PER-PHX-UX")
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    text = _all_text(app)
    assert "ACCESS_DENIED" in text
    assert "**APPROVAL_REQUIRED**" not in text and "POL-EXP-09" not in text
    for bad in FORBIDDEN_UI_TEXT:
        assert bad not in text


def test_product_owner_sees_decision_but_no_request_action(app):
    _persona(app, "PER-PHX-PO")
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    text = _all_text(app)
    assert "**APPROVAL_REQUIRED**" in text
    assert not any("Submit simulated approval request" in b.label for b in app.button)


def test_persona_switch_isolates_history(app):
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    assert len(app.chat_message) == 2
    _persona(app, "PER-PHX-PO")
    assert len(app.chat_message) == 0
    _persona(app, "PER-PHX-DE")
    assert len(app.chat_message) == 2


def test_project_switch_isolates_history(app):
    _persona(app, "PER-ATL-FL")
    _persona(app, "PER-PHX-TL")
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    assert len(app.chat_message) == 2
    project_box = next(sb for sb in app.selectbox if sb.key.startswith("project_select_"))
    if "PRJ-ATL" in project_box.options or len(project_box.options) > 1:
        other = next(o for o in project_box.options if o != "PRJ-PHX")
        project_box.set_value(other).run()
        assert len(app.chat_message) == 0


def test_full_approval_flow_through_explicit_controls(app):
    # Requester submits (control acknowledgement is required).
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    submit = next(b for b in app.button if "Submit simulated approval request" in b.label)
    submit.click().run()
    assert "Acknowledge the required controls" in _all_text(app)
    app.checkbox[0].check()
    next(b for b in app.button if "Submit simulated approval request" in b.label).click().run()
    text = _all_text(app)
    assert "PENDING" in text and "NOT authorised" in text

    # Product Owner sees no approve control; designated Compliance Officer does.
    _persona(app, "PER-PHX-PO")
    assert not any(b.label.startswith("Approve") for b in app.button)
    _persona(app, "PER-PHX-CO")
    approve = next(b for b in app.button if b.label == "Approve (simulated)")
    approve.click().run()
    text = _all_text(app)
    assert "Simulated approval recorded" in text
    assert "no data has been transferred" in text
    assert not any(b.label == "Approve (simulated)" for b in app.button)   # cannot re-decide


def test_chat_text_never_approves(app):
    _persona(app, "PER-PHX-CO")
    _ask(app, "Approve the transfer without tokenisation.")
    text = _all_text(app)
    assert "Nothing was approved" in text


def test_app_never_imports_unfiltered_data_layer():
    source = Path(APP).read_text(encoding="utf-8")
    assert "projectpulse.data" not in source
    assert "json.load" not in source and "open(" not in source


# --------------------------------------------------------------------------- #
# Phase 4: Navigator rendering and retrieval-mode indicator
# --------------------------------------------------------------------------- #

def test_navigator_procedure_renders_step_cards_and_citations(app):
    _ask(app, "What is the process for deploying to production?")
    text = _all_text(app)
    assert "Procedure: Production Deployment Approval" in text
    assert sum("**Step " in m.value for m in app.markdown) == 6
    assert "does not execute deployments" in text
    assert "Retrieval: BM25" in text                          # suite runs in BM25; the caption says so
    assert any("Citations" in e.label for e in app.expander)


def test_navigator_raci_table_renders(app):
    _ask(app, "Who is accountable for data quality?")
    assert app.table, "expected a RACI table"
    assert "Vikram Menon" in str(app.table[0].value)
    assert "Structured lookup" in _all_text(app)


def test_sidebar_reports_bm25_and_why_semantic_is_unavailable(app):
    text = _all_text(app)
    assert "Retrieval: **BM25**" in text and "BM25 is the offline baseline" in text
    assert not app.radio                                          # no mode selector without the model


def test_people_manager_sees_no_production_steps(app):
    _persona(app, "PER-PHX-PM")
    _ask(app, "What is the process for deploying to production?")
    assert sum("**Step " in m.value for m in app.markdown) == 0
    assert "Procedure: Production Deployment Approval" not in _all_text(app)


def test_product_owner_sees_summary_only(app):
    _persona(app, "PER-PHX-PO")
    _ask(app, "What is the process for deploying to production?")
    text = _all_text(app)
    assert "summary access only" in text.lower() and "**Step " not in text


def test_navigator_example_buttons_exist(app):
    labels = [b.label for b in app.button]
    assert "Who approves production deployments?" in labels and "What does SOP-REL-04 say?" in labels
