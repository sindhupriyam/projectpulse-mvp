"""ProjectPulse developer preview (Phase 3).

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

EXAMPLES = (
    "/pulse",
    "Can I transfer Tier 3 data from EU to India?",
    "Can I send T0 data from EU to IN?",
    "Is moving Tier 3 data from EU to US allowed?",
    "Can I send PII from EU to IN?",
    "Who approves production deployments?",
    "What is blocking Sprint 14?",
)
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
    st.markdown(resp.message.replace("\n", "  \n"))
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
    st.markdown("**Example questions**")
    for i, q in enumerate(EXAMPLES):
        if st.button(q, key=f"ex-{i}", use_container_width=True):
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
    session.ask(question)
    if scope_key(session) != before:
        st.session_state.notice = None
    st.rerun()
