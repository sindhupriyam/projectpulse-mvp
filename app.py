"""ProjectPulse Assist: Phase 7 enterprise chat interface (Streamlit).

The layout is a familiar corporate-assistant shell: a full-width blue header
with a profile menu; a light-grey sidebar with search, favourites, chats and
New Chat; a white conversation workspace; and a bottom composer with a
two-column /pulse helper command menu and a compact footer. The design is
described in docs/ui_design_spec.md.

Rules it follows:

* It talks only to ``PulseSkill`` through ``PulseSession`` (one per conversation,
  via ``ui.conversations.ConversationStore``). It never imports or reads the data
  layer (enforced by tests/test_architecture_guard.py).
* It shows only user-facing response fields: never raw response objects, debug
  payloads or internal denial reasons.
* Persona and project switches re-authorise everything. Conversations are listed
  and searchable only within the current persona and project.
* Every state change is an explicit, confirmed, typed action. Chat text and
  retry never change state.

Launch (from the repository root):
    python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

from projectpulse.core.session import PulseSession  # noqa: E402
from projectpulse.skill import PulseSkill  # noqa: E402
from ui.commands import EXAMPLES  # noqa: E402,F401  (stable example order, re-exported for tests)
from ui.conversations import ConversationStore  # noqa: E402
from ui.shell import render_bottom, render_chrome, render_profile, render_sidebar, render_workspace  # noqa: E402

# Phase 9: the favicon is a LOCAL file. A ":material/...:" page icon makes Streamlit point the favicon at
# fonts.gstatic.com, i.e. an external request on every page load.
st.set_page_config(page_title="ProjectPulse Assist", page_icon=str(ROOT / "ui" / "assets" / "sparkle.svg"),
                   layout="wide", initial_sidebar_state="expanded")


@st.cache_resource
def get_skill() -> PulseSkill:
    return PulseSkill()


def get_store(skill: PulseSkill) -> ConversationStore:
    if "conversations" not in st.session_state:
        prefix = f"ui-{uuid.uuid4().hex[:10]}"
        st.session_state.conversations = ConversationStore(
            session_factory=lambda persona, sid: PulseSession(skill, persona, session_id=sid),
            persona_id=skill.default_persona_id(), id_prefix=prefix)
    return st.session_state.conversations


skill = get_skill()
store = get_store(skill)
# Widget callbacks (persona, project, chat selection) have already run, so this reflects the current scope.
catalogue = store.current.session.command_catalogue()     # authorised commands and capabilities only

render_chrome()
render_profile(skill, store, catalogue)
render_sidebar(store)
render_workspace(skill, store, catalogue)
question = render_bottom(store, catalogue, skill)

if not question:
    question = st.session_state.pop("pending_question", None)
if question:
    conv = store.current
    conv.notice = None
    mode = st.session_state.get("retrieval_mode")
    first_semantic = mode in ("semantic", "hybrid") and not conv.session.semantic_ready()
    label = ("Preparing the semantic index for your authorised documents (first query only)..."
             if first_semantic else "Thinking (offline)...")
    with st.spinner(label):
        store.ask(question, mode)
    st.rerun()
