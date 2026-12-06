"""Phase 7: framework-independent UI models (conversations, helper commands) and the read-only command catalogue."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from conftest import ctx, fresh_skill  # noqa: E402
from projectpulse.core.contracts import ResponseStatus  # noqa: E402
from projectpulse.core.session import PulseSession  # noqa: E402
from ui import commands as cm  # noqa: E402
from ui.conversations import NEW_CHAT_TITLE, ConversationStore  # noqa: E402


@pytest.fixture
def store(skill):
    return ConversationStore(lambda persona, sid: PulseSession(skill, persona, session_id=sid), "PER-PHX-DE",
                             id_prefix="t")


# --------------------------------------------------------------------------- #
# Conversations: history, titles, search, favourites
# --------------------------------------------------------------------------- #


def test_new_chat_is_reused_while_empty(store):
    first = store.current
    assert first.title == NEW_CHAT_TITLE and store.new_chat() is first
    store.ask("Who approves production deployments?")
    second = store.new_chat()
    assert second is not first and second.is_empty and store.current is second


def test_each_conversation_has_its_own_session_and_history(store):
    store.ask("Who approves production deployments?")
    a = store.current
    b = store.new_chat()
    store.ask("How is the current sprint progressing?")
    assert a.session.session_id != b.session.session_id
    assert [t.text for t in a.turns()] == ["Who approves production deployments?"]
    assert [t.text for t in b.turns()] == ["How is the current sprint progressing?"]


def test_listing_is_most_recent_first_and_hides_other_empty_chats(store):
    store.ask("Who approves production deployments?")
    store.new_chat()
    store.ask("How is the current sprint progressing?")
    store.new_chat()                                              # empty, but current: listed
    titles = [c.title for c in store.visible()]
    assert titles == [NEW_CHAT_TITLE, "How is the current sprint progressing?", "Who approves production deployments?"]
    store.open(store.visible()[-1].conv_id)                      # leave the empty chat: it disappears
    assert NEW_CHAT_TITLE not in [c.title for c in store.visible()]


def test_title_skips_commands_and_truncates(store):
    store.ask("/pulse_project_1")
    store.ask("What is the process for deploying to production when the release train is late and the change "
              "touches the feature store?")
    title = store.current.title
    assert title.startswith("What is the process") and title.endswith("…") and len(title) <= 60


def test_search_matches_titles_and_questions_case_insensitively(store):
    store.ask("Who approves production deployments?")
    store.ask("What is the escalation process?")
    store.new_chat()
    store.ask("How is the current sprint progressing?")
    assert len(store.visible("ESCALATION")) == 1                 # second question, not the title
    assert [c.title for c in store.visible("sprint")] == ["How is the current sprint progressing?"]
    assert store.visible("no such words") == []


def test_favourites(store):
    store.ask("Who approves production deployments?")
    conv = store.current
    assert store.favourites() == []
    assert store.toggle_favourite(conv.conv_id) is True
    assert store.favourites() == [conv] and store.favourites("approves") == [conv]
    assert store.favourites("sprint") == []
    assert store.toggle_favourite(conv.conv_id) is False and store.favourites() == []


# --------------------------------------------------------------------------- #
# Isolation: persona and project scope
# --------------------------------------------------------------------------- #


def test_other_personas_conversations_are_never_listed_searched_or_opened(store):
    store.ask("Who approves production deployments?")
    karthik = store.current
    store.toggle_favourite(karthik.conv_id)
    store.select_persona("PER-PHX-PO")
    assert store.current is not karthik and store.current.persona_id == "PER-PHX-PO"
    assert store.visible() == [store.current] and store.favourites() == []
    assert store.visible("approves") == []                       # search never reaches another persona
    assert store.open(karthik.conv_id) is False                  # refused
    assert store.toggle_favourite(karthik.conv_id) is False and karthik.favourite
    assert store.get(karthik.conv_id) is None
    store.select_persona("PER-PHX-DE")                           # switching back reopens Karthik's chat
    assert store.current is karthik and store.visible("approves") == [karthik]


def test_project_switch_never_mixes_projects_in_one_thread(skill):
    store = ConversationStore(lambda p, sid: PulseSession(skill, p, session_id=sid), "PER-PHX-FL", id_prefix="t")
    home = store.project_id
    other = next(p["project_id"] for p in skill.authorised_projects("PER-PHX-FL") if p["project_id"] != home)
    empty = store.current
    store.select_project(other)                                  # empty chat switches in place
    assert store.current is empty and store.project_id == other
    store.ask("How is the current sprint progressing?")
    used = store.current
    store.select_project(home)                                   # non-empty: a new chat in the other project
    assert store.current is not used and store.project_id == home and store.current.is_empty
    assert used.project_id == other and len(used.turns()) == 1
    assert used not in store.visible() and store.visible() == [store.current]   # listing is project-scoped


def test_unauthorised_project_switch_changes_nothing(store):
    store.ask("Who approves production deployments?")
    before = store.current
    count = len(store._conversations)
    resp = store.select_project("PRJ-ORN")                       # Karthik is not an Orion member
    assert resp.status is ResponseStatus.ACCESS_DENIED
    assert store.current is before and store.project_id == "PRJ-PHX" and len(store._conversations) == count


# --------------------------------------------------------------------------- #
# Command catalogue (backend, read-only) and the helper menu model
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize("persona,expected", [
    ("PER-PHX-DE", ["/pulse", "/pulse_project_1"]),
    ("PER-PHX-FL", ["/pulse", "/pulse_project_1", "/pulse_project_2"]),
    ("PER-ORN-UX", ["/pulse", "/pulse_project_3"]),
    ("PER-ATL-DE", ["/pulse", "/pulse_project_2"]),
])
def test_helper_lists_only_authorised_commands(skill, persona, expected):
    cat = skill.command_catalogue(ctx(persona, None))
    commands = cm.build_commands(cat)
    assert [c.command for c in commands] == expected
    authorised = {p["command"] for p in skill.authorised_projects(persona)}
    assert {c.command for c in commands if c.kind == "PROJECT"} == authorised


def test_catalogue_is_read_only_and_matches_discovery(skill):
    session = PulseSession(skill, "PER-PHX-FL")
    cat = session.command_catalogue()
    assert session.history() == ()                               # no turn recorded
    disc = session.ask("/pulse")
    by_cmd = {p["command"]: p for p in disc.data["projects"]}
    for e in cat["commands"]:
        if e["kind"] == "PROJECT":
            assert e["capabilities"] == by_cmd[e["command"]]["capabilities"]
    assert cat["persona"] == {"display_name": "Helen Brooks", "role": "Factory Lead"}


def test_unknown_persona_gets_an_empty_catalogue(skill):
    assert skill.command_catalogue(ctx("PER-NOPE", None)) == {"persona": None, "commands": []}


def test_every_helper_command_is_handled_by_the_backend(skill):
    for persona in ("PER-PHX-DE", "PER-PHX-FL", "PER-ORN-UX"):
        session = PulseSession(skill, persona)
        for c in cm.build_commands(session.command_catalogue()):
            assert session.ask(c.command).status is ResponseStatus.SUCCESS, (persona, c.command)


def test_filter_type_slash_to_filter(skill):
    commands = cm.build_commands(skill.command_catalogue(ctx("PER-PHX-FL", None)))
    assert cm.filter_commands(commands, "") == commands and cm.filter_commands(commands, "/") == commands
    assert [c.command for c in cm.filter_commands(commands, "/pulse_p")] == ["/pulse_project_1", "/pulse_project_2"]
    assert [c.command for c in cm.filter_commands(commands, "atlas")] == ["/pulse_project_2"]
    assert [c.command for c in cm.filter_commands(commands, "PROJECT_2")] == ["/pulse_project_2"]
    assert cm.filter_commands(commands, "/research") == []


def test_examples_follow_the_roles_capabilities(skill):
    de = cm.build_commands(skill.command_catalogue(ctx("PER-PHX-DE", None)))[1]
    fl = cm.build_commands(skill.command_catalogue(ctx("PER-PHX-FL", None)))[1]
    assert [g for g, _ in cm.examples_for(de)] == ["Navigator examples", "Export Gatekeeper examples",
                                                    "Sprint Pulse examples (mock ADO)",
                                                    "Handover & onboarding examples"]
    assert [g for g, _ in cm.examples_for(fl)] == ["Navigator examples", "Sprint Pulse examples (mock ADO)"]
    assert cm.examples_for(cm.build_commands(skill.command_catalogue(ctx("PER-PHX-DE", None)))[0]) == []


def test_suggestions_are_role_appropriate(skill):
    de = cm.suggestions(skill.command_catalogue(ctx("PER-PHX-DE", None)), "PRJ-PHX")
    fl = cm.suggestions(skill.command_catalogue(ctx("PER-PHX-FL", None)), "PRJ-PHX")
    assert len(de) == 4 and cm.SUGGESTIONS["export"] in de
    assert cm.SUGGESTIONS["export"] not in fl and cm.SUGGESTIONS["handover"] not in fl
    assert cm.suggestions(skill.command_catalogue(ctx("PER-PHX-DE", None)), "PRJ-ORN") == []


def test_example_questions_are_sent_in_the_commands_project():
    cmd = cm.HelperCommand("/pulse_project_2", "PROJECT", "Project Atlas", "", "", "", (), (), (), "PRJ-ATL")
    assert cm.question_for(cmd, "Who approves?", "PRJ-PHX") == "/pulse_project_2 Who approves?"
    assert cm.question_for(cmd, "Who approves?", "PRJ-ATL") == "Who approves?"


def test_example_order_is_stable_for_widget_keys():
    assert cm.EXAMPLES[0] == "/pulse" and cm.EXAMPLES[1] == "Can I transfer Tier 3 data from EU to India?"
    assert len(cm.EXAMPLES) == len(set(cm.EXAMPLES))
    for _, questions in cm.CAPABILITY_EXAMPLES.values():
        assert all(q in cm.EXAMPLES for q in questions)


# --------------------------------------------------------------------------- #
# Knowledge-gap view: the release control is shown to the designated expert only
# --------------------------------------------------------------------------- #


def test_can_respond_hint_only_for_the_designated_expert(tmp_path):
    from conftest import GAP_QUESTION
    s = fresh_skill(tmp_path)
    sub = s.submit_knowledge_gap(ctx("PER-PHX-DE"), GAP_QUESTION, confirm=True)
    rid = sub.data["knowledge_gap_request"]["request_id"]

    def view(persona):
        reqs = s.knowledge_gap_requests(ctx(persona)).data["knowledge_gaps"]["requests"]
        return next(r for r in reqs if r["request_id"] == rid)

    assert view("PER-PHX-DE")["can_respond"] is False           # requester
    assert view("PER-PHX-TL")["can_respond"] is True            # designated expert, AWAITING_EXPERT
    # The hint grants nothing: the backend still refuses the requester.
    assert s.respond_to_knowledge_gap(ctx("PER-PHX-DE"), rid, confirm=True).data["outcome"] != "RESPONSE_RECORDED"
    s.respond_to_knowledge_gap(ctx("PER-PHX-TL"), rid, confirm=True)
    assert view("PER-PHX-TL")["can_respond"] is False           # already responded
