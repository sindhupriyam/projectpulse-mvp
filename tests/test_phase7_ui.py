"""Phase 7: the enterprise chat shell (headless AppTest): layout contract, helper menu, history, sources, actions.

Security and isolation are asserted through the UI: only authorised commands and projects, history scoped to the
persona and project, re-authorised sources, controls shown only when they work, retry never repeats an action,
and user text never rendered as HTML.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from conftest import GAP_QUESTION  # noqa: E402
from test_streamlit_preview import (FORBIDDEN_UI_TEXT, _all_text, _ask, _open_helper, _persona, _sources,  # noqa: E402,F401
                                    app)

ROOT = Path(__file__).resolve().parents[1]


def _labels(at) -> list[str]:
    return [str(b.label) for b in at.button]


def _chat_rows(at) -> list[str]:
    return [str(b.label) for b in at.button if re.match(r"^conv(sel)?_c_", b.key or "")]


def _fav_rows(at) -> list[str]:
    return [str(b.label) for b in at.button if re.match(r"^conv(sel)?_f_", b.key or "")]


def _gap_count(at) -> int:
    return len(set(re.findall(r"KGR-PHX-\d{4}", _all_text(at))))


# --------------------------------------------------------------------------- #
# Shell layout contract
# --------------------------------------------------------------------------- #


def test_shell_regions_are_present(app):
    keys = {b.key for b in app.button}
    assert {"plus", "new_chat"} <= keys                                   # composer + and New Chat
    assert app.text_input(key="chat_search").placeholder == "Search"
    assert app.selectbox(key="persona_select").value == "PER-PHX-DE"      # inside the profile popover
    assert app.chat_input[0].placeholder.startswith("Ask ProjectPulse")
    text = _all_text(app)
    assert "Project Phoenix" in text and "Data Engineer" in text and "Retrieval: BM25" in text   # context strip
    assert "SYNTHETIC DEMO" in text
    assert "Hello Karthik" in text                                        # minimal welcome
    labels = [p.proto.popover.label for p in app.get("popover")]
    assert {"KS", "About", "Data & access", "Demo limitations"} <= set(labels)   # avatar + footer panels
    assert "permission matrix (v1.1)" in text and "mock** Azure DevOps" in text


def test_header_markup_is_static_and_original():
    from ui.theme import css, header_html
    h = header_html()
    assert "ProjectPulse Assist" in h and "<script" not in h.lower()
    assert "Karthik" not in h and "Rolls" not in h and "AiRR" not in h  # no persona data, no third-party branding
    assert "#003399" in css() and "#0055B8" in css() and "#F5F6F8" in css() and "#DCE8F5" in css()


def test_no_fake_or_unsafe_controls():
    source = "\n".join(p.read_text(encoding="utf-8") for p in [ROOT / "app.py", *sorted((ROOT / "ui").glob("*.py"))])
    assert "unsafe_allow_html" not in source
    assert "accept_file" not in source and "file_uploader" not in source         # + is not an uploader
    assert "st.feedback" not in source and "download_button" not in source
    # st.html only ever receives the static stylesheet and header.
    assert re.findall(r"st\.html\(([^\n]*)\)\s*$", source, re.M) == ["css()", "header_html()"]


def test_welcome_suggestions_are_role_appropriate(app):
    assert "Can I transfer Tier 3 data from EU to India?" in _labels(app)
    _persona(app, "PER-PHX-FL")
    labels = _labels(app)
    assert "Can I transfer Tier 3 data from EU to India?" not in labels           # FL has no export capability
    assert "How is the current sprint progressing?" in labels


def test_suggestion_sends_the_question_and_closes_the_welcome(app):
    next(b for b in app.button if b.label == "Who approves production deployments?").click().run()
    text = _all_text(app)
    assert "Vikram Menon" in text and "Hello Karthik" not in text


# --------------------------------------------------------------------------- #
# Helper command menu
# --------------------------------------------------------------------------- #


def test_helper_menu_toggles_and_closes(app):
    assert not any((b.key or "").startswith(("cmd_", "cmdsel_")) for b in app.button)     # closed by default
    _open_helper(app)
    assert "Available Commands" in _all_text(app)
    assert app.text_input(key="helper_filter").placeholder == "Type / to filter"
    assert [b.label.split("**")[1] for b in app.button if (b.key or "").startswith(("cmd_", "cmdsel_"))] == \
        ["/pulse", "/pulse_project_1"]
    app.button(key="helper_close").click().run()
    assert "Available Commands" not in _all_text(app)
    _open_helper(app)
    app.button(key="plus").click().run()                                   # + toggles it closed again
    assert "Available Commands" not in _all_text(app)


def test_selecting_a_command_updates_the_detail_panel(app):
    _open_helper(app)
    text = _all_text(app)
    assert "#### /pulse" in text and "Access project-specific knowledge, governance, sprint intelligence" in text
    assert "How to use" in text and "What it does" in text
    app.button(key="cmd_1").click().run()
    text = _all_text(app)
    assert "#### /pulse_project_1" in text and "You work on this project as Data Engineer" in text
    assert app.button(key="cmdsel_1")                                      # highlighted selection
    assert "Activate /pulse_project_1" in _labels(app)


def test_filter_narrows_the_list(app):
    _open_helper(app)
    app.text_input(key="helper_filter").set_value("/pulse_p").run()
    cmds = [b.label for b in app.button if (b.key or "").startswith(("cmd_", "cmdsel_"))]
    assert len(cmds) == 1 and "/pulse_project_1" in cmds[0]
    app.text_input(key="helper_filter").set_value("/research").run()
    assert not any((b.key or "").startswith(("cmd_", "cmdsel_")) for b in app.button)
    assert "No matching commands" in _all_text(app)


def test_factory_lead_helper_shows_only_authorised_projects(app):
    _persona(app, "PER-PHX-FL")
    _open_helper(app)
    labels = " ".join(b.label for b in app.button if (b.key or "").startswith(("cmd_", "cmdsel_")))
    assert "/pulse_project_1" in labels and "/pulse_project_2" in labels and "/pulse_project_3" not in labels
    app.button(key="cmd_1").click().run()
    exp = [str(e.label) for e in app.expander]
    assert "Navigator examples" in exp and "Sprint Pulse examples (mock ADO)" in exp
    assert "Export Gatekeeper examples" not in exp and "Handover & onboarding examples" not in exp


def test_activate_runs_the_command_through_the_backend(app):
    _open_helper(app)
    app.button(key="helper_activate").click().run()                        # /pulse
    text = _all_text(app)
    assert "Projects available to Karthik S." in text and "/pulse_project_1" in text
    assert "Available Commands" not in text                                # menu closes after activation


def test_example_in_another_project_is_prefixed_with_its_command(app):
    _persona(app, "PER-PHX-FL")
    _open_helper(app, command_index=2)                                     # /pulse_project_2 (Atlas)
    from ui.commands import EXAMPLES
    app.button(key=f"ex-{EXAMPLES.index('How is the current sprint progressing?')}").click().run()
    assert "Project Atlas" in _all_text(app)                               # answered in Atlas, which is now active


# --------------------------------------------------------------------------- #
# History, favourites and search
# --------------------------------------------------------------------------- #


def test_new_chat_history_selection_and_favourites(app):
    _ask(app, "Who approves production deployments?")
    app.button(key="new_chat").click().run()
    assert "Hello Karthik" in _all_text(app)                               # fresh chat
    _ask(app, "How is the current sprint progressing?")
    assert _chat_rows(app) == ["How is the current sprint progressing?", "Who approves production deployments?"]
    assert app.button(key="convsel_c_c2")                                  # selected row
    app.button(key="conv_c_c1").click().run()                              # reopen the first chat
    assert "Vikram Menon" in _all_text(app) and len(app.chat_message) == 2
    app.button(key="star_c_c1").click().run()                              # favourite it
    assert _fav_rows(app) == ["Who approves production deployments?"]
    app.text_input(key="chat_search").set_value("sprint").run()
    assert _chat_rows(app) == ["How is the current sprint progressing?"] and _fav_rows(app) == []


def test_history_and_search_never_cross_personas(app):
    _ask(app, "Who approves production deployments?")
    _persona(app, "PER-PHX-PO")
    assert "Who approves production deployments?" not in _chat_rows(app)
    app.text_input(key="chat_search").set_value("approves").run()
    assert _chat_rows(app) == [] and len(app.chat_message) == 0
    app.text_input(key="chat_search").set_value("").run()
    _persona(app, "PER-PHX-DE")
    assert _chat_rows(app) == ["Who approves production deployments?"] and len(app.chat_message) == 2


def test_project_switch_with_history_opens_a_new_chat(app):
    _persona(app, "PER-PHX-FL")
    _ask(app, "How is the current sprint progressing?")
    key = next(sb.key for sb in app.selectbox if sb.key.startswith("project_select_"))
    current = app.selectbox(key=key).value
    other = next(o for o in app.selectbox(key=key).options if o != current)
    app.selectbox(key=key).set_value(other).run()
    assert not app.exception and len(app.chat_message) == 0
    assert _chat_rows(app) == ["New chat"]                                 # the other project's chats only


# --------------------------------------------------------------------------- #
# Messages, sources and response actions
# --------------------------------------------------------------------------- #


def test_messages_have_heading_sources_and_actions(app):
    _ask(app, "Who approves production deployments?")
    text = _all_text(app)
    assert "**ProjectPulse** · Navigator" in text and "**Sources:**" in text
    keys = {b.key for b in app.button}
    assert {"fav_c1_0", "retry_c1_0"} <= keys
    codes = [c.value for c in app.code]
    assert any("Vikram Menon" in c for c in codes)                         # copy popover: plain-text answer


def test_source_opens_reauthorised_evidence(app):
    _ask(app, "What does SOP-REL-04 say?")
    pills = app.get("button_group")[0]
    assert "SOP-REL-04" in pills.options
    pills.set_value("SOP-REL-04").run()
    text = _all_text(app)
    assert "re-authorised for your current persona and project" in text and "Production Deployment Approval" in text


def test_retry_resends_only_the_question_never_an_action(app):
    _ask(app, GAP_QUESTION)
    next(c for c in app.checkbox if "submit this question" in c.label).check()
    next(b for b in app.button if b.label == "Submit knowledge-gap request").click().run()
    assert _gap_count(app) == 1
    app.button(key="retry_c1_0").click().run()                             # retry the original question
    assert not app.exception and len(app.chat_message) == 4
    assert _gap_count(app) == 1                                            # no second request was created
    assert "ALREADY_REQUESTED" in _all_text(app) or "already" in _all_text(app).lower()


def test_retry_is_not_offered_for_commands(app):
    _ask(app, "/pulse")
    keys = {b.key for b in app.button}
    assert "fav_c1_0" in keys and "retry_c1_0" not in keys


def test_user_text_is_never_rendered_as_html(app):
    _ask(app, "<script>alert(1)</script> **bold** :red[x]")
    user = next(m.value for m in app.markdown if "alert" in m.value and "script" in m.value)
    assert "\\<script\\>" in user and "\\*\\*bold\\*\\*" in user and "\\:red\\[x\\]" in user
    assert not any("alert" in str(getattr(h, "proto", "")) for h in app.get("html"))
    assert not any(f in _all_text(app) for f in FORBIDDEN_UI_TEXT)


# --------------------------------------------------------------------------- #
# Workflows: only working controls
# --------------------------------------------------------------------------- #


def test_release_control_is_shown_only_to_the_designated_expert(app):
    _ask(app, GAP_QUESTION)
    next(c for c in app.checkbox if "submit this question" in c.label).check()
    next(b for b in app.button if b.label == "Submit knowledge-gap request").click().run()
    assert "AWAITING_EXPERT" in _all_text(app)
    assert not any(b.label.startswith("Release simulated expert response") for b in app.button)   # requester
    _persona(app, "PER-PHX-PO")
    assert not any(b.label.startswith("Release simulated expert response") for b in app.button)
    _persona(app, "PER-PHX-TL")
    assert any(b.label.startswith("Release simulated expert response") for b in app.button)
    assert any("action needed" in str(e.label) for e in app.expander)


def test_export_request_form_only_for_requesters(app):
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    assert "Submit simulated approval request" in _labels(app)
    assert any("Explanation and policy context" in str(e.label) for e in app.expander)
    _persona(app, "PER-PHX-PO")
    _ask(app, "Can I transfer Tier 3 data from EU to India?")
    assert "**APPROVAL_REQUIRED**" in _all_text(app) and "Submit simulated approval request" not in _labels(app)
