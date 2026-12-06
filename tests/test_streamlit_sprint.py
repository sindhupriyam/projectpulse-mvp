"""Phase 5: Sprint Pulse card in the Streamlit developer preview (headless AppTest)."""

from __future__ import annotations

import pytest

pytest.importorskip("streamlit")

from test_streamlit_preview import FORBIDDEN_UI_TEXT, _all_text, _ask, _open_helper, _persona, app  # noqa: E402,F401

NAMES = ("Priya", "Rahul", "Karthik", "Ananya", "Vikram")


def test_sprint_overview_card(app):
    at = _ask(app, "How is the current sprint progressing?")
    text = _all_text(at)
    assert "Mock Azure DevOps data" in text and "not live" in text
    assert "Sprint 14" in text
    labels = {m.label: m.value for m in at.metric}
    assert labels["Work items"] == "17" and labels["Blocked"] == "2" and labels["Item completion"] == "23.5%"
    assert labels["Points committed"] == "57" and labels["Point completion"] == "10.5%"
    assert len(at.get("vega_lite_chart")) == 1                # state distribution
    assert "rule-based, not predictions" in text
    assert not any(f in text for f in FORBIDDEN_UI_TEXT)


def test_blocker_card_with_dependency_chain(app):
    at = _ask(app, "What is blocking Sprint 14?")
    text = _all_text(at)
    assert "#4015" in text and "#4018" in text and "POL-EXP-09" in text and "Ananya Rao" in text
    charts = at.get("graphviz_chart")
    assert charts
    dot = " ".join(str(c.proto.spec) for c in charts)
    assert '"4015" -> "4018"' in dot and "approval" in dot


def test_people_manager_card_has_no_points_or_reasons(app):
    _persona(app, "PER-PHX-PM")
    at = _ask(app, "How is the current sprint progressing?")
    labels = {m.label for m in at.metric}
    assert "Work items" in labels and "Points committed" not in labels
    at = _ask(at, "What is blocking Sprint 14?")
    text = _all_text(at)
    assert "Documented reason" not in text and not at.get("graphviz_chart")


def test_factory_lead_card_is_aggregate(app):
    _persona(app, "PER-PHX-FL")
    at = _ask(app, "How is the current sprint progressing?")
    text = _all_text(at)
    assert "Aggregate" in text or "aggregate" in text
    assert not any(n in text for n in NAMES) and "#4015" not in text
    assert not at.get("graphviz_chart")


def test_factory_lead_portfolio_table(app):
    _persona(app, "PER-PHX-FL")
    at = _ask(app, "Which projects have blocked work?")
    assert at.dataframe and "Mock Azure DevOps data" in _all_text(at)
    assert not any(n in _all_text(at) for n in NAMES)


def test_read_only_request_in_ui(app):
    at = _ask(app, "Mark #4015 as Done")
    assert "read-only" in _all_text(at)


def test_sprint_examples_listed(app):
    _open_helper(app, command_index=1)                        # Phase 7: examples are in the helper menu
    assert any("Sprint Pulse examples" in str(m.value) for m in app.markdown) or \
        any("Sprint Pulse examples" in str(getattr(e, "label", "")) for e in app.get("expander"))


def test_export_and_navigator_still_render(app):
    at = _ask(app, "Can I transfer Tier 3 data from EU to India?")
    assert "APPROVAL_REQUIRED" in _all_text(at) or "Approval required" in _all_text(at)
    at = _ask(at, "Who is responsible for production deployment?")
    assert "Vikram Menon" in _all_text(at) or "Responsible" in _all_text(at)
