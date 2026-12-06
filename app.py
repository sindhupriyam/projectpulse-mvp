"""ProjectPulse developer preview (Phases 3-4).

A deliberately plain Streamlit harness for testing the backend as capabilities
land. It is NOT the Phase 7 interface. Rules it follows:

* It talks only to ``PulseSkill`` through ``PulseSession``; it never imports or
  reads the data layer (enforced by tests/test_architecture_guard.py).
* It shows only user-facing response fields: message, status, structured
  cards and authorised citations. It never shows raw response objects, debug
  payloads or internal denial reasons.
* Persona and project switches go through the session, which isolates history
  per (persona, project) and re-authorises everything.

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

import streamlit as st  # noqa: E402

from projectpulse.core.contracts import ResponseStatus  # noqa: E402
from projectpulse.core.session import PulseSession  # noqa: E402
from projectpulse.skill import PulseSkill  # noqa: E402

EXPORT_EXAMPLES = (
    "Can I transfer Tier 3 data from EU to India?",
    "Can I send T0 data from EU to IN?",
    "Is moving Tier 3 data from EU to US allowed?",
    "Can I send PII from EU to IN?",
)
NAVIGATOR_EXAMPLES = (
    "What is the process for deploying to production?",
    "Who approves production deployments?",
    "Who is accountable for data quality?",
    "Who should I consult about feature engineering?",
    "What are my responsibilities?",
    "How do I request access to the test environment?",
    "What happens when a deployment fails?",
    "What does SOP-REL-04 say?",
    "What is the escalation process?",
    "Where does the feature store live?",
)
OTHER_EXAMPLES = ("/pulse", "What is blocking Sprint 14?")
EXAMPLES = OTHER_EXAMPLES[:1] + EXPORT_EXAMPLES + NAVIGATOR_EXAMPLES + OTHER_EXAMPLES[1:]
MODE_LABEL = {"bm25": "BM25 (lexical)", "semantic": "Semantic (local embeddings)", "hybrid": "Hybrid (BM25 + semantic)",
              "structured_lookup": "Structured lookup (no ranking)"}
FALLBACK_REASON = {"EMBEDDING_MODEL_UNAVAILABLE": "embedding model unavailable",
                   "MODEL_FILES_MISSING": "embedding model not downloaded",
                   "DEPENDENCIES_MISSING": "optional semantic dependencies not installed",
                   "LOAD_FAILED": "embedding model failed to load",
                   "DISABLED_BY_CONFIGURATION": "semantic retrieval disabled by configuration"}
STATUS_STYLE = {
    "SUCCESS": "🟢", "NO_EVIDENCE": "⚪", "ACCESS_DENIED": "⛔", "CLARIFICATION_REQUIRED": "❓",
    "NOT_IMPLEMENTED": "🚧", "INVALID_REQUEST": "⚠️",
}
DECISION_STYLE = {"ALLOWED": "success", "APPROVAL_REQUIRED": "warning", "BLOCKED": "error"}

st.set_page_config(page_title="ProjectPulse · developer preview", layout="wide")


@st.cache_resource
def get_skill() -> PulseSkill:
    return PulseSkill()


def get_session(skill: PulseSkill) -> PulseSession:
    if "pulse_session" not in st.session_state:
        st.session_state.pulse_session = PulseSession(skill, session_id=f"ui-{uuid.uuid4().hex[:10]}")
        st.session_state.notice = None
    return st.session_state.pulse_session


def scope_key(session: PulseSession) -> str:
    return f"{session.persona_id}:{session.active_project_id}"


def set_notice(session: PulseSession, resp) -> None:
    st.session_state.notice = (scope_key(session), resp.status.value, resp.message)


# --------------------------------------------------------------------------- #
# Rendering (user-facing fields only)
# --------------------------------------------------------------------------- #


def render_decision_card(card: dict) -> None:
    style = DECISION_STYLE.get(card["status"], "info")
    getattr(st, style)(f"**{card['status']}** · {card['data_tier']} · {card['source_region']} → {card['target_region']}")
    c1, c2, c3 = st.columns(3)
    c1.metric("Transfer authorised?", "No" if card["transfer_authorisation"] != "PERMITTED_SUBJECT_TO_CONTROLS"
              else "Permitted by rule")
    c2.metric("Approval required", "Yes" if card["approval_required"] else "No")
    c3.metric("Policy", card.get("policy_id") or "not available to your role")
    if card.get("approver_name"):
        st.write(f"Approver: **{card['approver_name']}** · SLA {card['approval_sla_hours']} hours")
    if card["required_controls"]:
        st.write("Required controls:")
        for c in card["required_controls"]:
            st.write(f"- {c}")
    req = card.get("approval_request")
    if req:
        st.write(f"Simulated approval request **{req['request_id']}**: {req['state']}")
    if card.get("detail_level") == "FULL":
        st.caption(f"Rule {card.get('rule_id')} v{card.get('rule_version')} · ruleset {card.get('ruleset_version')} "
                   f"· decision {card['decision_id']}")
    else:
        st.caption(f"Decision {card['decision_id']}")
    st.caption(card["disclaimer"])


def render_retrieval_caption(info: dict | None) -> None:
    if not info:
        return
    used = info.get("mode_used")
    text = f"Retrieval: {MODE_LABEL.get(used, used)}"
    if info.get("fallback") and info.get("mode_requested"):
        reason = FALLBACK_REASON.get(info.get("fallback_reason"), "semantic retrieval unavailable")
        text += f" · fell back from {info['mode_requested']} ({reason})"
    st.caption(text)


def render_raci_table(view: dict) -> None:
    st.markdown(f"**{view['activity']}** · phase {view['phase']}" +
                (f" · showing {view['letter_filter']} only" if view.get("letter_filter") else ""))
    st.table([{"RACI": f"{a['letter']} ({a['letter_name']})", "Role": a["role"], "Person": a["person"]}
              for a in view["assignments"]])


def render_navigator(nav: dict) -> None:
    basis = {"STRUCTURED_DATA": "Structured answer from project records",
             "RETRIEVED_EVIDENCE": "Extracted from authorised documents",
             "PRE_SANITISED_SUMMARY": "Pre-sanitised summary (summary access only)",
             "NONE": "Insufficient authorised evidence"}[nav["basis"]]
    box = st.warning if nav["answer_type"] in ("INSUFFICIENT_EVIDENCE", "CLARIFICATION") else st.success
    box(f"**{nav['headline']}**")
    st.caption(f"{nav['answer_type'].replace('_', ' ').title()} · {basis}")
    proc = nav.get("procedure")
    if proc:
        st.markdown(f"**Procedure: {proc['title']}** (`{proc['record_id']}` v{proc['version']})")
        for step in proc["steps"]:
            with st.container(border=True):
                marker = " · **relevant to your question**" if step["relevant"] else ""
                st.markdown(f"**Step {step['n']}**{marker}  \n{step['text']}")
        if proc.get("approval"):
            st.write(f"Approval: **{proc['approval']['approver']}**, {proc['approval']['sla_hours']}-hour SLA")
    for a in nav.get("approvals", []):
        st.table([{"Approval": a["approval_type"].replace("_", " ").title(), "Approver": a["approver"],
                   "Role": a["approver_role"], "SLA (hours)": a["sla_hours"], "Reference": a["reference_id"] or "-"}])
    for view in nav.get("raci", []):
        render_raci_table(view)
    resp = nav.get("responsibilities")
    if resp:
        st.markdown(f"**RACI assignments for the {nav['role']} role** (from {nav['role_source']})")
        names = {"R": "Responsible", "A": "Accountable", "C": "Consulted", "I": "Informed"}
        st.table([{"RACI": f"{k} ({names[k]})", "Activity": x["activity"], "Phase": x["phase"]}
                  for k, v in resp.items() for x in v])
    summary = nav.get("summary")
    if summary:
        st.info(summary["text"])
    doc = nav.get("document")
    if doc and doc.get("requirements"):
        st.markdown("**Requirements**")
        for r in doc["requirements"]:
            st.write(f"- {r}")
    if nav.get("escalation"):
        st.markdown("**Escalation**")
        for e in nav["escalation"]:
            st.write(f"- {e['text']} (`{e['source_id']}`)")
    if nav.get("related"):
        st.caption("Related authorised records: " + ", ".join(f"{r['title']} ({r['record_id']})"
                                                             for r in nav["related"]))
    for note in nav.get("notes", []):
        st.info(note)


def render_request_action(session: PulseSession, action: dict, key: str) -> None:
    with st.form(f"req-{key}"):
        st.write("**Explicit simulated action: request approval**")
        ack = st.checkbox("I confirm the required controls above will be applied (they cannot be waived).")
        if st.form_submit_button("Submit simulated approval request"):
            resp = session.submit_export_approval(action["decision_id"], action["parameters"], ack)
            set_notice(session, resp)
            st.rerun()


def render_response(session: PulseSession, resp, key: str, latest: bool) -> None:
    st.markdown(f"{STATUS_STYLE.get(resp.status.value, '')} `{resp.status.value}` · {resp.intent.value}")
    card = resp.data.get("export_decision") if resp.data else None
    if card:
        render_decision_card(card)
    nav = resp.data.get("navigator") if resp.data else None
    if nav:
        render_navigator(nav)
        with st.expander("Text answer"):
            st.markdown(resp.message.replace("\n", "  \n"))
    else:
        st.markdown(resp.message.replace("\n", "  \n"))
    render_retrieval_caption(resp.data.get("retrieval") if resp.data else None)
    if resp.clarification and resp.clarification.options:
        st.caption("Options: " + ", ".join(resp.clarification.options))
    if resp.status is ResponseStatus.NOT_IMPLEMENTED:
        st.info("This capability is not implemented yet. The citations are authorised sources only; "
                "no analysis or decision was made.")
    if resp.citations:
        with st.expander(f"Citations ({len(resp.citations)})"):
            for c in resp.citations:
                section = f" · {c.section}" if c.section else ""
                st.markdown(f"- **{c.title}** `{c.record_id}` v{c.version}{section}  \n  `{c.locator}`")
    if latest:
        for i, action in enumerate(resp.data.get("available_actions", []) if resp.data else []):
            if action.get("action") == "request_approval":
                render_request_action(session, action, f"{key}-{i}")


def render_approvals(session: PulseSession) -> None:
    resp = session.export_approval_requests()
    if resp.status is not ResponseStatus.SUCCESS:
        return
    requests = resp.data["approval_requests"]
    if not requests and not resp.data["can_decide"]:
        return
    st.subheader("Simulated approval requests")
    st.caption("Local demo records only (data/runtime/). No notifications are sent and no data is transferred.")
    if not requests:
        st.write("None.")
    for r in requests:
        with st.container(border=True):
            st.write(f"**{r['request_id']}** · {r['state']} · {r['data_tier']} {r['source_region']} → "
                     f"{r['target_region']} · requested by {r['requester']} · approver {r['approver']}")
            st.caption("Controls: " + "; ".join(r["required_controls"]))
            if r["state"] == "PENDING" and resp.data["can_decide"]:
                c1, c2 = st.columns(2)
                if c1.button("Approve (simulated)", key=f"ap-{r['request_id']}"):
                    set_notice(session, session.decide_export_approval(r["request_id"], True))
                    st.rerun()
                if c2.button("Reject (simulated)", key=f"rj-{r['request_id']}"):
                    set_notice(session, session.decide_export_approval(r["request_id"], False))
                    st.rerun()


# --------------------------------------------------------------------------- #
# Page
# --------------------------------------------------------------------------- #

skill = get_skill()
session = get_session(skill)

st.title("ProjectPulse")
st.caption("Developer preview: project-aware, role-aware assistant. Not the final interface.")
st.warning("SYNTHETIC DEMO: all projects, people, policies and decisions are fictional. Personas are simulated "
           "and are not real authentication. Nothing here is legal or export-control guidance.")

with st.sidebar:
    st.markdown(f"**Mode:** offline · provider `{skill.provider_name}` · no network calls")
    status = skill.retrieval_status()
    if status["semantic_available"]:
        modes = status["available_modes"]
        default = st.session_state.get("retrieval_mode") or status["default_mode"]
        choice = st.radio("Retrieval mode", modes, index=modes.index(default), horizontal=True,
                          format_func=lambda m: {"bm25": "BM25", "semantic": "Semantic", "hybrid": "Hybrid"}[m],
                          key="retrieval_mode_radio")
        st.session_state.retrieval_mode = choice
        session.retrieval_mode = choice
        st.caption(f"Local model `{status['model']}` · offline · default {status['default_mode']}")
        if choice != "bm25" and st.button("Prepare semantic index", key="prep"):
            with st.spinner("Embedding your authorised documents locally..."):
                session.prepare_retrieval()
    else:
        session.retrieval_mode = None
        reason = FALLBACK_REASON.get(status["unavailable_reason"], "semantic retrieval unavailable")
        st.caption(f"Retrieval: **BM25** · semantic and hybrid unavailable ({reason}). "
                   "BM25 is the offline baseline.")
    options = skill.persona_options()
    labels = {o.persona_id: o.label for o in options}
    ids = [o.persona_id for o in options]
    chosen = st.selectbox("Simulated persona", ids, index=ids.index(session.persona_id),
                          format_func=lambda pid: labels[pid], key="persona_select")
    if chosen != session.persona_id:
        session.select_persona(chosen)
        st.session_state.notice = None
        st.rerun()

    projects = skill.authorised_projects(session.persona_id)
    pids = [p["project_id"] for p in projects]
    names = {p["project_id"]: f"{p['name']} ({p['command']})" for p in projects}
    if pids:
        current = session.active_project_id if session.active_project_id in pids else pids[0]
        project = st.selectbox("Authorised project", pids, index=pids.index(current),
                               format_func=lambda pid: names[pid], key=f"project_select_{session.persona_id}")
        if project != session.active_project_id:
            set_notice(session, session.select_project(project))
            st.rerun()
    st.markdown(f"**Active project:** {names.get(session.active_project_id, 'none')}")

    st.divider()
    st.markdown("**Commands:** `/pulse` · `/pulse_project_1` · `/pulse_project_2` · `/pulse_project_3`")
    for title, group in (("Navigator examples", NAVIGATOR_EXAMPLES), ("Export examples", EXPORT_EXAMPLES),
                         ("Other", OTHER_EXAMPLES)):
        st.markdown(f"**{title}**")
        for q in group:
            if st.button(q, key=f"ex-{EXAMPLES.index(q)}", use_container_width=True):
                st.session_state.pending_question = q
                st.rerun()

notice = st.session_state.get("notice")
if notice and notice[0] == scope_key(session):
    (st.success if notice[1] == "SUCCESS" else st.error)(notice[2])

history = session.history()
for idx, turn in enumerate(history):
    with st.chat_message("user"):
        st.write(turn.text)
    with st.chat_message("assistant"):
        render_response(session, turn.response, key=f"{scope_key(session)}-{idx}", latest=idx == len(history) - 1)

if session.active_project_id:
    render_approvals(session)

question = st.chat_input("Ask a question or type /pulse")
if not question:
    question = st.session_state.pop("pending_question", None)
if question:
    before = scope_key(session)
    with st.spinner("Thinking (offline)..."):
        session.ask(question)
    if scope_key(session) != before:
        st.session_state.notice = None
    st.rerun()
