"""Application shell (Phase 7, Stages 2–5 and 8): header, profile, sidebar, workspace, helper menu, composer, footer.

Rules (docs/ui_design_spec.md):

* Talks only to ``PulseSkill`` / ``PulseSession`` (via ``ConversationStore``); never imports ``projectpulse.data``.
* Shows only user-facing response fields: never raw response objects, error codes or denial reasons.
* Only static, trusted markup goes through ``st.html``. User text and record content are rendered as
  Markdown (user text escaped), never as HTML.
* Only working controls are shown. Retry re-sends the question text; explicit actions are never replayed.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from projectpulse import __version__
from projectpulse.core.contracts import Intent, ResponseStatus
from ui import commands as cmdmod
from ui.components import (FALLBACK_REASON, GENERATION_REASON, MODE_LABEL, MODE_SHORT, md_escape, md_safe,
                           render_decision_card, render_generation_caption,
                           render_handover, render_navigator, render_portfolio, render_retrieval_caption,
                           render_sprint)
from ui.theme import css, header_html
from ui.workflows import (render_gap_action, render_onboarding, render_quiz, render_quiz_feedback,
                          render_quiz_results, render_request_action, render_workflow_items)

ASSETS = Path(__file__).resolve().parent / "assets"
CAPABILITY_LABEL = {Intent.NAVIGATOR: "Navigator", Intent.EXPORT_GATEKEEPER: "Export Gatekeeper",
                    Intent.SPRINT_PULSE: "Sprint Pulse", Intent.HANDOVER: "Handover",
                    Intent.GENERAL_KNOWLEDGE: "Project knowledge", Intent.PROJECT_HELP: "Projects"}
STATUS_BADGE = {
    ResponseStatus.NO_EVIDENCE: ":gray-badge[No authorised evidence]",
    ResponseStatus.ACCESS_DENIED: ":red-badge[Access denied]",
    ResponseStatus.CLARIFICATION_REQUIRED: ":orange-badge[Clarification needed]",
    ResponseStatus.NOT_IMPLEMENTED: ":gray-badge[Not available yet]",
    ResponseStatus.INVALID_REQUEST: ":orange-badge[Request not possible]",
}
SOURCES_INLINE = 6


def queue(text: str) -> None:
    """Queue a question for the end of this run (suggestions, examples, retry, command activation)."""
    st.session_state.pending_question = text
    st.session_state.helper_open = False


# --------------------------------------------------------------------------- #
# Stage 1–2: styling, header, profile
# --------------------------------------------------------------------------- #


def render_chrome() -> None:
    st.html(css())
    st.html(header_html())
    st.logo(str(ASSETS / "sparkle.svg"), size="small")


def _initials(name: str) -> str:
    parts = [p for p in name.replace(".", " ").split() if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


def _on_persona_change(store) -> None:
    store.select_persona(st.session_state.persona_select)


def _on_project_change(store, key: str) -> None:
    resp = store.select_project(st.session_state[key])
    if resp is not None:
        store.current.notice = (resp.status.value, resp.message)


def render_profile(skill, store, catalogue: dict) -> None:
    persona = catalogue.get("persona") or {"display_name": "Unknown", "role": ""}
    options = skill.persona_options()
    labels = {o.persona_id: o.label for o in options}
    ids = [o.persona_id for o in options]
    with st.container(key="profile"):
        with st.popover(_initials(persona["display_name"]), help=f"{persona['display_name']} · profile and settings"):
            st.markdown(f"**{persona['display_name']}**  \n{persona['role']}")
            st.caption("Simulated demo persona: not real authentication. Identity comes only from the selected "
                       "persona and the synthetic fixtures.")
            st.session_state.persona_select = store.persona_id
            st.selectbox("Demo persona", ids, format_func=lambda pid: labels[pid], key="persona_select",
                         on_change=_on_persona_change, args=(store,))
            projects = skill.authorised_projects(store.persona_id)
            pids = [p["project_id"] for p in projects]
            names = {p["project_id"]: f"{p['name']} ({p['command']})" for p in projects}
            if pids:
                key = f"project_select_{store.persona_id}"
                st.session_state[key] = store.project_id if store.project_id in pids else pids[0]
                st.selectbox("Active project (authorised only)", pids, format_func=lambda pid: names[pid], key=key,
                             on_change=_on_project_change, args=(store, key))
            else:
                st.caption("No projects are available to this persona.")
            st.divider()
            st.markdown("**Settings**")
            render_retrieval_settings(skill, store)
            render_provider_settings(skill)


def provider_summary(status: dict) -> str:
    """Display-safe provider line. Never shows a key or an endpoint (the status never contains them)."""
    if status.get("provider", "offline") == "offline":
        return "Answers: offline deterministic · no LLM configured · no network calls"
    state = ("available" if status.get("available")
             else f"unavailable ({GENERATION_REASON.get(status.get('unavailable_reason'), 'not configured')})")
    creds = "credentials present" if status.get("credentials_present") else "no credentials"
    return (f"Answers: {status.get('label')} (optional, grounded) · {state} · model `{status.get('model') or '-'}` "
            f"· {creds}. Offline answers are used whenever it is unavailable or its output fails validation.")


def render_provider_settings(skill) -> None:
    st.caption(provider_summary(skill.provider_status()))


def render_retrieval_settings(skill, store) -> None:
    status = skill.retrieval_status()
    if status["semantic_available"]:
        modes = status["available_modes"]
        default = st.session_state.get("retrieval_mode") or status["default_mode"]
        choice = st.radio("Retrieval mode", modes, index=modes.index(default), horizontal=True,
                          format_func=lambda m: MODE_SHORT[m], key="retrieval_mode_radio")
        st.session_state.retrieval_mode = choice
        st.caption(f"Local model `{status['model']}` · offline · default {status['default_mode']}")
        session = store.current.session
        session.retrieval_mode = choice
        ready = session.semantic_ready()
        st.caption("Semantic index: ready" if ready else "Semantic index: not prepared yet (the first semantic "
                   "query embeds your authorised documents, a few seconds)")
        auto = st.checkbox("Prepare automatically for this persona and project", key="auto_warm", value=False)
        if choice != "bm25" and not ready and (auto or st.button("Prepare semantic index", key="prep")):
            with st.spinner("Embedding only the documents your persona may read, locally..."):
                session.prepare_retrieval()
    else:
        st.session_state.retrieval_mode = None
        reason = FALLBACK_REASON.get(status["unavailable_reason"], "semantic retrieval unavailable")
        st.caption(f"Retrieval: **BM25** · semantic and hybrid unavailable ({reason}). BM25 is the offline baseline.")


def retrieval_label(skill) -> str:
    status = skill.retrieval_status()
    if not status["semantic_available"]:
        return "BM25"
    return MODE_SHORT.get(st.session_state.get("retrieval_mode") or status["default_mode"], "BM25")


# --------------------------------------------------------------------------- #
# Stage 3: sidebar (search, favourites, chats, new chat)
# --------------------------------------------------------------------------- #


def _conv_row(store, conv, section: str) -> None:
    current = conv is store.current
    with st.container(key=f"convrow_{section}_{conv.conv_id}", horizontal=True, vertical_alignment="center"):
        st.button(md_escape(conv.title), key=f"{'convsel' if current else 'conv'}_{section}_{conv.conv_id}",
                  width="stretch", on_click=store.open, args=(conv.conv_id,), help=None)
        st.button("", icon=":material/star:", key=f"{'staron' if conv.favourite else 'star'}_{section}_{conv.conv_id}",
                  help="Remove from favourites" if conv.favourite else "Add to favourites",
                  on_click=store.toggle_favourite, args=(conv.conv_id,))


def render_sidebar(store) -> None:
    with st.sidebar:
        query = st.text_input("Search chats", key="chat_search", placeholder="Search", icon=":material/search:",
                              label_visibility="collapsed", live=True) or ""
        with st.expander("Favourites", expanded=True):
            favs = store.favourites(query)
            for conv in favs:
                _conv_row(store, conv, "f")
            if not favs:
                st.caption("No matching favourites." if query else "No favourites yet. Use ☆ to pin a chat.")
        with st.expander("Chats", expanded=True):
            with st.container(key="chatlist"):
                chats = store.visible(query)
                for conv in chats:
                    _conv_row(store, conv, "c")
                if not chats:
                    st.caption("No matching chats.")
        with st.container(key="newchat"):
            st.button("New Chat", icon=":material/add:", type="primary", key="new_chat", width="stretch",
                      on_click=store.new_chat)
            st.caption("Chats stay in this browser session only.")


# --------------------------------------------------------------------------- #
# Stage 4: workspace (context strip, welcome, thread)
# --------------------------------------------------------------------------- #


def _project_entry(catalogue: dict, project_id: str | None) -> dict | None:
    return next((e for e in catalogue.get("commands") or [] if e.get("project_id") == project_id), None)


def render_context(skill, store, catalogue: dict) -> None:
    entry = _project_entry(catalogue, store.project_id)
    persona = catalogue.get("persona") or {}
    project = entry["name"] if entry else "No active project"
    # The mode the last answer ACTUALLY used (after any fallback), not only the preference.
    last = next((t.response.data.get("retrieval") for t in reversed(store.current.turns())
                 if isinstance(t.response.data, dict) and t.response.data.get("retrieval")), None)
    used = f" · last answer: {MODE_SHORT.get(last.get('mode_used'), MODE_LABEL.get(last.get('mode_used'), '-'))}" \
        if last and last.get("mode_used") else ""
    with st.container(key="context"):
        st.markdown(f":blue[:material/folder_open:] **{md_escape(project)}** · {persona.get('role', '')} · "
                    f"Retrieval: {retrieval_label(skill)}{used} · :gray-badge[SYNTHETIC DEMO: fictional data]")


def render_welcome(store, catalogue: dict) -> None:
    persona = catalogue.get("persona") or {}
    entry = _project_entry(catalogue, store.project_id)
    first = (persona.get("display_name") or "").split()[0] if persona.get("display_name") else ""
    with st.container(key="welcome"):
        st.markdown(f"### Hello {md_escape(first)}, how can I help today?")
        if entry:
            st.caption(f"ProjectPulse is active for {entry['name']} as {entry['role']}. Answers use only records "
                       "your persona may see, with sources.")
        for i, q in enumerate(cmdmod.suggestions(catalogue, store.project_id)):
            st.button(q, key=f"sug_{i}", on_click=queue, args=(q,))
        st.caption("Press **+** in the message box to browse /pulse commands, or type /pulse.")


def _evidence(conv, record_id: str, citations, key: str) -> None:
    resp = conv.session.open_citation(record_id)          # re-authorised against the CURRENT context
    with st.container(key=f"evidence_{key}"):
        if resp.status is not ResponseStatus.SUCCESS:
            st.caption(md_safe(resp.message))
            return
        c = resp.citations[0] if resp.citations else next((x for x in citations if x.record_id == record_id), None)
        section = f" · {c.section}" if c and c.section else ""
        st.markdown(f"**{c.title if c else record_id}** `{record_id}` v{c.version if c else ''}{section}")
        st.caption(f"{c.locator if c else ''} · view: {str(resp.data.get('view', '')).lower()} · re-authorised for "
                   "your current persona and project")
        text = md_safe(resp.message)
        st.markdown((text[:1500] + " …") if len(text) > 1500 else text)


def render_sources(conv, resp, key: str) -> None:
    ids = list(dict.fromkeys(c.record_id for c in resp.citations))
    if not ids:
        return
    head, rest = ids[:SOURCES_INLINE], ids[SOURCES_INLINE:]
    chosen = None
    with st.container(key=f"srcrow_{key}", horizontal=True, vertical_alignment="center"):
        st.markdown("**Sources:**")
        with st.container(key=f"src_{key}", width="content"):
            chosen = st.pills("Sources", head, key=f"srcp_{key}", label_visibility="collapsed")
        if rest:
            with st.popover(f"+{len(rest)} more", type="tertiary"):
                more = st.pills("More sources", rest, key=f"srcm_{key}", label_visibility="collapsed")
                chosen = chosen or more
    if chosen:
        _evidence(conv, chosen, resp.citations, key)


def render_actions(store, conv, turn, key: str) -> None:
    with st.container(key=f"actions_{key}", horizontal=True, vertical_alignment="center"):
        with st.popover("", icon=":material/content_copy:", help="Copy response"):
            st.caption("Plain-text answer. Use the copy icon in the box to copy it.")
            st.code(turn.response.message, language=None, wrap_lines=True)
        st.button("", icon=":material/star:", key=f"{'favon' if conv.favourite else 'fav'}_{key}",
                  help="Remove chat from favourites" if conv.favourite else "Save chat to favourites",
                  on_click=store.toggle_favourite, args=(conv.conv_id,))
        if not turn.text.lstrip().startswith("/"):
            st.button("", icon=":material/refresh:", key=f"retry_{key}", on_click=queue, args=(turn.text,),
                      help="Retry: ask this question again (read-only; never repeats an action)")


def render_body(conv, resp, key: str, latest: bool) -> None:
    data = resp.data or {}
    card = data.get("export_decision")
    if card:
        render_decision_card(card, key)
    nav, sprint = data.get("navigator"), data.get("sprint_pulse")
    if nav:
        render_navigator(nav, key)
        with st.expander("Text answer"):
            st.markdown(md_safe(resp.message).replace("\n", "  \n"))
    elif sprint and data.get("view") == "PORTFOLIO_AGGREGATE":
        st.markdown(md_safe(resp.message).split("\n\n")[0])
        render_portfolio(data)
    elif sprint and resp.status is ResponseStatus.SUCCESS:
        st.markdown(md_safe(resp.message).split("\n\n")[0])
        render_sprint(sprint)
        with st.expander("Text answer"):
            st.markdown(md_safe(resp.message).replace("\n", "  \n"))
    elif data.get("handover") and resp.status is ResponseStatus.SUCCESS:
        render_handover(data["handover"])
    elif card:
        # The backend's explanation (policy context and disclaimer) stays available, one click away.
        with st.expander("Explanation and policy context"):
            st.markdown(md_safe(resp.message).replace("\n", "  \n"))
    else:
        st.markdown(md_safe(resp.message).replace("\n", "  \n"))
    if data.get("onboarding") and resp.status is ResponseStatus.SUCCESS:
        render_onboarding(conv, data["onboarding"], data.get("can_update_own", False), key, latest)
    if data.get("quiz") and resp.status is ResponseStatus.SUCCESS:
        render_quiz(conv, data["quiz"], key, latest)
    if data.get("quiz_results"):
        render_quiz_results(data["quiz_results"])
    gap = data.get("knowledge_gap")
    if gap and latest and resp.status in (ResponseStatus.NO_EVIDENCE, ResponseStatus.SUCCESS) \
            and gap.get("category") in ("KNOWLEDGE_GAP", "POSSIBLE_GAP", "OFF_TOPIC", "NOT_PERMITTED",
                                        "ALREADY_REQUESTED"):
        render_gap_action(conv, gap, key)
    if resp.clarification and resp.clarification.options:
        st.caption("Options: " + ", ".join(resp.clarification.options))
    if resp.status is ResponseStatus.NOT_IMPLEMENTED:
        st.info("This capability is not implemented yet. The sources are authorised records only; "
                "no analysis or decision was made.")
    if latest:
        for i, action in enumerate(data.get("available_actions", [])):
            if action.get("action") == "request_approval":
                render_request_action(conv, action, f"{key}-{i}")
    render_generation_caption(getattr(resp, "generation", None))
    render_retrieval_caption(data.get("retrieval"))


def render_thread(store, conv) -> None:
    turns = conv.turns()
    for idx, turn in enumerate(turns):
        key = f"{conv.conv_id}_{idx}"
        resp = turn.response
        with st.container(key=f"turnu_{key}"):
            with st.chat_message("user"):
                st.markdown(md_escape(turn.text))
        with st.container(key=f"turna_{key}"):
            with st.chat_message("assistant"):
                label = CAPABILITY_LABEL.get(resp.intent, "")
                st.markdown(":blue[:material/monitor_heart:] **ProjectPulse**"
                            + (f" · {label}" if label else "") + (f" {STATUS_BADGE[resp.status]}"
                                                                  if resp.status in STATUS_BADGE else ""))
                render_body(conv, resp, key, latest=idx == len(turns) - 1)
                render_sources(conv, resp, key)
                render_actions(store, conv, turn, key)


def render_workspace(skill, store, catalogue: dict) -> None:
    conv = store.current
    render_context(skill, store, catalogue)
    if conv.is_empty:
        render_welcome(store, catalogue)
    else:
        render_thread(store, conv)
    if conv.notice:
        with st.container(key="notice"):
            status, message = conv.notice
            (st.success if status == "SUCCESS" else st.error)(md_safe(message))
    if conv.project_id:
        render_quiz_feedback(conv)
        render_workflow_items(conv)


# --------------------------------------------------------------------------- #
# Stage 5: helper command menu, composer, footer
# --------------------------------------------------------------------------- #


def _toggle_helper() -> None:
    st.session_state.helper_open = not st.session_state.get("helper_open", False)


def _select_command(command: str) -> None:
    st.session_state.helper_selected = command


def render_helper(store, catalogue: dict) -> None:
    commands = cmdmod.build_commands(catalogue)
    with st.container(key="helper"):
        left, right = st.columns([2, 3], gap=None)
        with left, st.container(key="helper_left"):
            query = st.text_input("Filter commands", key="helper_filter", placeholder="Type / to filter",
                                  icon=":material/search:", label_visibility="collapsed", live=True) or ""
            st.markdown("**Available Commands**")
            shown = cmdmod.filter_commands(commands, query)
            names = [c.command for c in shown]
            if st.session_state.get("helper_selected") not in names:
                st.session_state.helper_selected = names[0] if names else None
            selected = st.session_state.helper_selected
            with st.container(key="helper_list"):
                for i, c in enumerate(shown):
                    st.button(f"**{c.command}**  \n:gray[{md_escape(c.short)}]",
                              key=f"{'cmdsel' if c.command == selected else 'cmd'}_{i}", icon=c.icon,
                              width="stretch", on_click=_select_command, args=(c.command,))
                if not shown:
                    st.caption("No matching commands. Only /pulse and your authorised project commands exist.")
        with right, st.container(key="helper_right"):
            cmd = next((c for c in shown if c.command == selected), None)
            with st.container(key="helper_title", horizontal=True, vertical_alignment="center"):
                st.markdown(f"#### {cmd.command if cmd else 'Commands'}")
                st.button("", icon=":material/close:", key="helper_close", help="Close the command menu",
                          on_click=_toggle_helper)
            if cmd is None:
                st.caption("Select a command on the left.")
                return
            st.markdown(md_escape(cmd.description))
            st.markdown("**How to use**  \n" + "  \n".join(f"- {md_escape(x)}" for x in cmd.how_to_use))
            st.markdown("**What it does**  \n" + "  \n".join(f"- {md_escape(x)}" for x in cmd.what_it_does))
            groups = cmdmod.examples_for(cmd)
            for n, (title, questions) in enumerate(groups):
                with st.expander(title, expanded=n == 0):
                    for q in questions:
                        st.button(q, key=f"ex-{cmdmod.EXAMPLES.index(q)}", on_click=queue,
                                  args=(cmdmod.question_for(cmd, q, store.project_id),))
            st.button(f"Activate {cmd.command}", type="primary", key="helper_activate", on_click=queue,
                      args=(cmd.command,))


def render_footer(skill) -> None:
    with st.container(key="footer", horizontal=True, vertical_alignment="center"):
        status = skill.provider_status()
        mode = "offline" if status.get("provider") == "offline" else f"optional LLM: {status.get('label')}"
        st.markdown(f"ProjectPulse Assist · prototype v{__version__} · synthetic demo · {mode}")
        with st.popover("About", type="tertiary"):
            st.markdown("**ProjectPulse Assist** is a prototype of a project-aware, role-aware skill designed to "
                        "plug into an existing enterprise AI assistant.")
            st.markdown("It offers four capabilities: the Lifecycle, SOP & RACI Navigator; the Export Control & Data "
                        "Exchange Gatekeeper; Azure DevOps Sprint Pulse (mock data); and the Pre-KT & Handover "
                        "Accelerator.")
            st.caption("Original neutral branding. This prototype is not an official integration with, or product "
                       "of, any enterprise assistant.")
        with st.popover("Data & access", type="tertiary"):
            st.markdown("- **All data is synthetic**: fictional projects, people, policies and transcripts.\n"
                        "- **Personas are simulated**, not real sign-in. Identity comes only from the selected "
                        "persona.\n"
                        "- **Access is enforced in the backend** by the approved permission matrix (v1.1): deny by "
                        "default, project-scoped, least privilege.\n"
                        "- **Sources are re-authorised** every time you open one.\n"
                        "- Explicit simulated actions are stored locally under `data/runtime/`. Chats are kept in "
                        "this browser session's memory only.")
            if status.get("provider") == "offline":
                st.caption(f"Offline provider `{skill.provider_name}`; no network calls; no external embedding "
                           "service.")
            else:
                st.caption(f"Optional {status.get('label')} wording only: it receives authorised evidence and "
                           "backend facts for this answer, never decides, and is validated before use. No external "
                           "embedding service.")
        with st.popover("Demo limitations", type="tertiary"):
            st.markdown("- Sprint data is **mock** Azure DevOps data by default. The optional read-only live "
                        "adapter is labelled as live wherever it is used, and is never mixed with mock data.\n"
                        "- No Teams, SharePoint write-back, e-mail or notifications. An LLM is optional and off by "
                        "default; it only rewords grounded answers.\n"
                        "- Approvals are simulated: nothing is ever transferred, deployed or published "
                        "automatically.\n"
                        "- Knowledge-base review uses a single approver as a documented MVP exception.\n"
                        "- Runtime records are single-process JSON files; chats are lost when the page reloads.\n"
                        "- Nothing here is legal or export-control guidance.")


def render_bottom(store, catalogue: dict, skill):
    """Helper menu (when open), composer and footer, pinned at the bottom. Returns the submitted text."""
    with st.bottom:
        if st.session_state.get("helper_open"):
            render_helper(store, catalogue)
        with st.container(key="composer", horizontal=True, vertical_alignment="center"):
            is_open = st.session_state.get("helper_open", False)
            st.button("", icon=":material/close:" if is_open else ":material/add:", key="plus",
                      help="Close commands" if is_open else "Commands: browse /pulse", on_click=_toggle_helper)
            question = st.chat_input("Ask ProjectPulse a question or type /pulse", key="composer_input")
        render_footer(skill)
    return question
