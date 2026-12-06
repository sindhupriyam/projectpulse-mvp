"""ProjectPulse developer preview (Phases 3-6).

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
SPRINT_EXAMPLES = (
    "How is the current sprint progressing?",
    "Why is Rahul's work blocked?",
    "What is blocking ADO #4018?",
    "What is Priya currently working on?",
    "What should the Data Engineering team resolve first?",
    "What are my current tasks?",
    "What dependencies exist between Data Engineering and Data Science?",
    "Compare Sprint 13 and Sprint 14",
    "Which projects have blocked work?",
)
HANDOVER_EXAMPLES = (
    "I am new to this project. Where should I start?",
    "Prepare me for my first KT session",
    "Generate my Day-1 checklist",
    "Explain the data pipeline architecture",
    "What technical gotchas should I know?",
    "Summarise the relevant KT sessions",
    "Give me a readiness quiz",
    "Show my onboarding progress",
    "Show my direct reports' onboarding progress",
    "What knowledge gaps remain unresolved?",
    "After the quarterly tokenisation salt rotation, how do we keep historical customer tokens in the IN feature "
    "store joinable without re-identifying anyone outside the EU?",
)
# Order kept stable for existing widget keys: new groups are appended.
EXAMPLES = (OTHER_EXAMPLES[:1] + EXPORT_EXAMPLES + NAVIGATOR_EXAMPLES + OTHER_EXAMPLES[1:] + SPRINT_EXAMPLES
            + HANDOVER_EXAMPLES)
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


STATE_ORDER = ("To Do", "In Progress", "Blocked", "Done", "Unknown")


def _dot_label(text: str) -> str:
    return str(text).replace("\\", " ").replace('"', "'")[:60]


def render_dependency_chain(a: dict) -> None:
    """Simple chain diagram from the AUTHORISED blocker analysis only (hidden items are never drawn)."""
    nodes, edges = {}, []
    item = a["item"]
    chain = [n for n in a.get("upstream_chain", []) if n.get("ado_id")] + [item] + \
        [n for n in a.get("downstream_impacted", []) if n.get("ado_id")]
    for n in chain:
        colour = {"BLOCKED": "#f8d7da", "DONE": "#d4edda", "IN_PROGRESS": "#fff3cd"}.get(n.get("state_category"),
                                                                                         "#e2e3e5")
        nodes[n["ado_id"]] = (f'"{n["ado_id"]}" [label="#{n["ado_id"]}\\n{_dot_label(n.get("title", ""))}\\n'
                              f'{_dot_label(n.get("state", ""))}", style=filled, fillcolor="{colour}"]')
    ids = [n["ado_id"] for n in chain]
    edges += [f'"{x}" -> "{y}"' for x, y in zip(ids, ids[1:])]
    ap = a.get("approval_dependency")
    if ap:
        root = (a.get("root_cause") or item)["ado_id"]
        nodes["approval"] = (f'"approval" [label="Approval: {_dot_label(ap["approver_role"])}\\n'
                             f'{_dot_label(ap["approver"])} (SLA {ap["sla_hours"]}h target)", shape=note]')
        edges.append(f'"approval" -> "{root}" [style=dashed]')
    if len(nodes) > 1:
        st.graphviz_chart("digraph { rankdir=LR; node [shape=box, fontsize=10]; "
                          + "; ".join(list(nodes.values()) + edges) + " }")
    if a.get("hidden_dependencies"):
        st.caption(f"{a['hidden_dependencies']} linked item(s) are not visible to your role and are not shown.")


def render_sprint(sp: dict) -> None:
    """Sprint Pulse card. Everything shown comes from the authorised facade response."""
    src = sp.get("data_source") or {}
    if src:
        st.caption(f"🧪 {src.get('label', '')}")
    sprint = sp.get("sprint") or {}
    if sprint:
        dates = f" · {sprint['start_date']} → {sprint['end_date']}" if sprint.get("start_date") else ""
        st.markdown(f"**{sp.get('project', '')} · {sprint.get('name')}** ({sprint.get('timeframe')}){dates}")
    m = sp.get("metrics")
    if m:
        st_ = m["by_state"]
        cols = st.columns(5)
        cols[0].metric("Work items", m["total_items"])
        cols[1].metric("Done", st_["DONE"])
        cols[2].metric("In progress", st_["IN_PROGRESS"])
        cols[3].metric("Blocked", st_["BLOCKED"])
        cols[4].metric("Item completion", f"{m['item_completion_pct']}%")
        pts = m.get("points")
        if pts:
            c = st.columns(4)
            c[0].metric("Points committed", pts["committed"])
            c[1].metric("Points completed", pts["completed"])
            c[2].metric("Points remaining", pts["remaining"])
            c[3].metric("Point completion", f"{pts['point_completion_pct']}%")
            if pts["child_estimates_excluded"]["items"]:
                st.caption(f"{pts['child_estimates_excluded']['items']} child task estimate(s) excluded to avoid "
                           f"double counting. Unestimated units: {pts['unestimated_units']}.")
        else:
            st.caption("Story points are not available to your role." if m["level"] == "FIELDS" else "")
        chart = (sp.get("charts") or {}).get("state_distribution")
        if chart:
            import pandas as pd
            st.bar_chart(pd.DataFrame({"Items": [chart.get(k, 0) for k in STATE_ORDER if k in chart]},
                                      index=[k for k in STATE_ORDER if k in chart]))
    wl = sp.get("workload")
    if wl and wl.get("groups"):
        st.markdown(f"**Workload** ({wl['level'].lower().replace('_', ' ')} view, by {wl['group_by']})")
        rows = []
        for g in wl["groups"]:
            row = {"Group": g["label"]}
            if "items" in g and isinstance(g["items"], list):
                row.update(g.get("by_state", {}))
                row["Items"] = ", ".join(f"#{i.get('ado_id')}" for i in g["items"])
                if "points" in g:
                    row["Points"] = g["points"]
            else:
                row.update({"Items": g.get("items"), "Open": g.get("open")})
            rows.append(row)
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(wl.get("note", ""))
    b = sp.get("blockers")
    if isinstance(b, dict):
        if b.get("level") == "FULL":
            for a in b.get("analyses", []):
                it = a["item"]
                with st.container(border=True):
                    st.markdown(f"⛔ **#{it['ado_id']} {it['title']}** · {it['state']} · owner role "
                                f"{it.get('owner_role')}")
                    if a.get("documented_reason"):
                        st.caption(f"Documented reason: {a['documented_reason']}")
                    render_dependency_chain(a)
                    ap = a.get("approval_dependency")
                    if ap:
                        st.markdown(f"Approval dependency: **{ap['approver']}** ({ap['approver_role']}), "
                                    f"documented SLA {ap['sla_hours']}h"
                                    + (f" · {ap['reference_id']}" if ap.get("reference_id") else ""))
                        st.caption(ap["sla_note"])
                    for e in a.get("escalation", [])[:2]:
                        st.caption(f"Escalation ({e['source_id']}): {e['text']}")
        elif b.get("level") == "FIELDS":
            for n in b.get("items", []):
                st.markdown(f"- #{n.get('ado_id')} {n.get('title')} · {n.get('state')}"
                            + (f" · blocked by {', '.join(x for x in n.get('blocked_by', []) if x)}"
                               if any(n.get("blocked_by", [])) else ""))
            st.caption(b.get("note", ""))
        elif b.get("level") == "AGGREGATE":
            st.markdown(f"Blocked items (aggregate): **{b['blocked_count']}**")
    for e in sp.get("items", []) or []:
        if e.get("blocker"):
            render_dependency_chain(e["blocker"])
    if sp.get("resolve_first"):
        st.dataframe([{"Item": f"#{r['item']['ado_id']}", "Title": r["item"]["title"], "Why": r["reason"]}
                      for r in sp["resolve_first"]], hide_index=True, width="stretch")
        st.caption(sp.get("rule", ""))
    if sp.get("comparison"):
        st.dataframe([{"Sprint": c["sprint"]["name"], "Items": c["metrics"]["total_items"],
                       "Done": c["metrics"]["by_state"]["DONE"],
                       "Points completed": (c["metrics"].get("points") or {}).get("completed"),
                       "Points committed": (c["metrics"].get("points") or {}).get("committed")}
                      for c in sp["comparison"]], hide_index=True, width="stretch")
    if sp.get("risks"):
        st.markdown("**Risk indicators** (rule-based, not predictions)")
        st.dataframe([{"Indicator": r["id"], "Kind": r["kind"], "Count": r["count"],
                       "Evidence": ", ".join(r.get("evidence", []))} for r in sp["risks"]],
                     hide_index=True, width="stretch")
    if sp.get("recommended_actions"):
        st.markdown("**Recommended next actions**")
        for x in sp["recommended_actions"]:
            st.markdown(f"- {x}")
    for n in sp.get("notes", []):
        st.caption(n)


def render_portfolio(data: dict) -> None:
    st.caption("🧪 " + ((data.get("sprint_pulse") or {}).get("data_source") or {}).get("label", ""))
    st.dataframe([{"Project": p["project_name"], "Sprint": p.get("sprint"),
                   "Blocked work": p.get("has_blocked_work"),
                   "Items": (p.get("metrics") or {}).get("total_items"),
                   "Blocked": (p.get("metrics") or {}).get("blocked_items"),
                   "Item completion %": (p.get("metrics") or {}).get("item_completion_pct")}
                  for p in data.get("projects", [])], hide_index=True, width="stretch")


def render_request_action(session: PulseSession, action: dict, key: str) -> None:
    with st.form(f"req-{key}"):
        st.write("**Explicit simulated action: request approval**")
        ack = st.checkbox("I confirm the required controls above will be applied (they cannot be waived).")
        if st.form_submit_button("Submit simulated approval request"):
            resp = session.submit_export_approval(action["decision_id"], action["parameters"], ack)
            set_notice(session, resp)
            st.rerun()


# --------------------------------------------------------------------------- #
# Phase 6: handover, onboarding, readiness quiz and the knowledge loop
# --------------------------------------------------------------------------- #


def _kt_card(t: dict) -> None:
    with st.container(border=True):
        if t.get("view") == "SUMMARY":
            st.write(f"**{t['title']}** `{t['record_id']}` · pre-sanitised summary")
            st.write(t["summary"])
            return
        st.write(f"**{t['title']}** `{t['transcript_id']}` · {t['meeting_date']} · synthetic transcript")
        st.caption(f"Objective: {t['objective']}")
        for label, key in (("Walkthrough", "walkthrough"), ("Decisions", "decisions"), ("Gotchas", "gotchas"),
                           ("Failure scenarios", "failure_scenarios"), ("Actions", "actions")):
            if t.get(key):
                st.markdown(f"*{label}*  \n" + "  \n".join(f"- {x['text']} `{x['segment']}`" for x in t[key]))
        if t.get("qa"):
            st.markdown("*Q&A*  \n" + "  \n".join(
                f"- Q: {q['question']} `{q['question_segment']}`  \n  A: "
                + " ".join(a["text"] for a in q["answers"]) for q in t["qa"]))
        for q in t.get("unresolved_questions", []):
            st.warning(f"Unresolved: {q['question']} `{q['question_segment']}`. {q['note']}")
        if t.get("recommended_reading"):
            st.caption("Referenced: " + ", ".join(t["recommended_reading"]))


def _gotcha_cards(items: list) -> None:
    for g in items:
        with st.container(border=True):
            st.write(f"**{g.get('title') or 'KT gotcha'}** `{g['record_id']}`"
                     + (f" `{g['segment']}`" if g.get("segment") else ""))
            st.write(g["text"])
            for lesson in g.get("lessons", []):
                st.caption(f"Lesson: {lesson}")


def _learning(steps: list) -> None:
    for s in steps:
        mat = ", ".join(f"{m['title']} `{m['record_id']}`" for m in s["material"]) or s["note"]
        st.markdown(f"{s['order']}. **{s['step']}**: {mat}")


def render_handover(h: dict) -> None:
    kind = h["kind"]
    st.markdown(f"**{h['headline']}**")
    if kind == "PACKAGE":
        for sec in h["sections"]:
            icon = "✅" if sec["status"] == "AVAILABLE" else "▫️"
            with st.expander(f"{icon} {sec['title']}", expanded=sec["key"] in ("objectives", "checklist")):
                c = sec["content"]
                if sec["status"] != "AVAILABLE":
                    st.caption(sec.get("note") or "Not available.")
                elif sec["key"] == "kt_sessions":
                    for t in c:
                        _kt_card(t)
                elif sec["key"] == "gotchas":
                    _gotcha_cards(c)
                elif sec["key"] == "learning":
                    _learning(c)
                elif sec["key"] == "architecture":
                    for d in c:
                        st.markdown(f"- **{d['title']}** `{d['record_id']}` ({d['view'].lower()})")
                elif sec["key"] == "checklist":
                    st.dataframe([{"Day": i["day"], "Item": i["text"], "Done": i["completed"]}
                                  for i in c["items"]], hide_index=True, width="stretch")
                elif sec["key"] == "governance":
                    st.dataframe([{"Approval": g["approval_type"], "Approver": g["approver"],
                                   "SLA (h, target)": g["sla_hours"], "Reference": g["reference_id"]} for g in c],
                                 hide_index=True, width="stretch")
                elif sec["key"] == "citations":
                    st.caption(", ".join(c))
                else:
                    st.json(c, expanded=False)
    elif kind == "WALKTHROUGH":
        for d in h["walkthrough"]:
            with st.expander(f"{d['title']} `{d['record_id']}`"):
                for sct in d.get("sections", []):
                    st.markdown(f"**{sct['heading']}**: {sct['body']}")
                if not d.get("sections"):
                    st.write(d.get("decision") or d["text"])
    elif kind == "GOTCHAS":
        _gotcha_cards(h["gotchas"])
    elif kind in ("KT_SUMMARY", "KT_PREP"):
        for t in h["kt_sessions"]:
            _kt_card(t)
        if h.get("recommended_reading"):
            st.markdown("**Recommended reading:** " + ", ".join(
                f"{r['title']} `{r['record_id']}`" for r in h["recommended_reading"]))
    elif kind == "LEARNING_PATH":
        _learning(h["learning"])


def render_onboarding(session: PulseSession, ob: dict, can_update: bool, key: str, latest: bool) -> None:
    if ob.get("level") == "AGGREGATE":
        st.info(ob.get("note") or f"{ob['tracked_joiners']} tracked joiners · mean completion "
                f"{ob['mean_completion_pct']}% · {ob['fully_complete']} fully complete (aggregate only)")
        return
    for p in ob.get("progress", []):
        st.markdown(f"**{p['employee']}** · {p['title']} · {p['completed']}/{p['total']} complete")
        st.dataframe([{"Item": i["item_id"], "Day": i["day"], "Task": i["text"], "Done": i["completed"]}
                      for i in p["items"]], hide_index=True, width="stretch")
        if can_update and latest:
            with st.form(f"ob-{key}"):
                st.write("**Explicit action: update ONE item of your own checklist (simulated record)**")
                item = st.selectbox("Item", [i["item_id"] for i in p["items"]])
                done = st.radio("Set to", ["complete", "not complete"], horizontal=True) == "complete"
                ok = st.checkbox("I confirm this update")
                if st.form_submit_button("Update item"):
                    set_notice(session, session.update_onboarding_item(item, done, confirm=ok))
                    session.ask("Show my onboarding progress")
                    st.rerun()


def render_quiz(session: PulseSession, quiz: dict, key: str, latest: bool) -> None:
    st.caption(quiz["notice"])
    if not latest:
        return
    with st.form(f"quiz-{key}"):
        answers = {}
        for q in quiz["questions"]:
            labels = [f"{c['key']}. {c['text']}" for c in q["choices"]]
            pick = st.radio(q["text"], labels, index=None, key=f"{key}-{q['question_id']}")
            answers[q["question_id"]] = pick.split(".")[0] if pick else ""
        ok = st.checkbox("I confirm I want to submit these answers")
        if st.form_submit_button("Submit answers"):
            resp = session.submit_quiz(quiz["quiz_id"], answers, confirm=ok)
            set_notice(session, resp)
            st.session_state.quiz_feedback = (scope_key(session), resp.data.get("quiz_result"),
                                              [c.record_id for c in resp.citations])
            st.rerun()


def render_quiz_feedback(session: PulseSession) -> None:
    fb = st.session_state.get("quiz_feedback")
    if not fb or fb[0] != scope_key(session) or not fb[1]:
        return
    res = fb[1]
    with st.container(border=True):
        st.subheader(f"Readiness self-check result: {res['score']}/{res['total']}")
        st.caption(res["notice"])
        for f in res["feedback"]:
            mark = "✅" if f["correct"] else "❌"
            st.markdown(f"{mark} {f['text']}  \nYour answer {f['your_answer']}; correct {f['correct_answer']} "
                        f"({f['correct_text']}). {f['explanation']}  \nSources: {', '.join(f['sources'])}")


def render_gap_action(session: PulseSession, gap: dict, key: str) -> None:
    st.info(gap["note"])
    action = gap.get("suggested_action")
    if gap["category"] in ("KNOWLEDGE_GAP", "POSSIBLE_GAP") and action:
        with st.form(f"gap-{key}"):
            st.write("**Explicit simulated action: submit a knowledge-gap request**")
            st.caption("Nothing is sent automatically. No Teams message, e-mail or notification is sent.")
            ok = st.checkbox("I confirm I want to submit this question")
            if st.form_submit_button("Submit knowledge-gap request"):
                set_notice(session, session.submit_knowledge_gap(action["question"], confirm=ok))
                st.rerun()


def render_knowledge_loop(session: PulseSession) -> None:
    resp = session.knowledge_gap_requests()
    if resp.status is not ResponseStatus.SUCCESS:
        return
    kg = resp.data["knowledge_gaps"]
    reqs = kg.get("requests") or []
    if not reqs and not kg.get("aggregate"):
        return
    st.subheader("Simulated knowledge-gap workflow")
    st.caption("Local demo records only (data/runtime/). Expert responses come from synthetic fixtures; nothing is "
               "published without a human reviewer's explicit approval.")
    if kg.get("aggregate"):
        st.write("Requests by state (aggregate): " + ", ".join(f"{k} {v}" for k, v in kg["aggregate"]["by_state"].items()
                                                               if v))
    for r in reqs:
        rid = r["request_id"]
        with st.container(border=True):
            st.write(f"**{rid}** · {r['state']} · {r.get('topic')} · requested by {r.get('requester') or '-'} · "
                     f"expert {r.get('expert') or 'none found'}")
            st.caption(r.get("question", ""))
            if r.get("published_entry_id"):
                st.success(f"Approved and published as {r['published_entry_id']}.")
            if r.get("rejection_reason"):
                st.caption(f"Rejected: {r['rejection_reason']}")
            if r["state"] == "AWAITING_EXPERT" and r.get("expert") and "proposal" not in r:
                if st.button("Release simulated expert response (designated expert only)", key=f"rsp-{rid}"):
                    set_notice(session, session.respond_to_knowledge_gap(rid, confirm=True))
                    st.rerun()
            p = r.get("proposal")
            if p:
                st.markdown(f"**Proposed {p['entry_id']}** ({p['classification']}): {p['answer']}")
                vr = r["visibility_review"]
                st.caption(f"Derived readers: {', '.join(vr['allowed_roles'])} · excluded: "
                           f"{', '.join(vr['excluded_roles']) or 'none'} · {vr['summary_only_roles_receive']}")
                if r["state"] == "PENDING_REVIEW" and resp.data["can_review"]:
                    if r.get("separation_of_duties") == "MVP_EXCEPTION_SINGLE_APPROVER":
                        st.warning("Simulated MVP exception: the responding expert is also the only authorised "
                                   "approver. Production would require independent review.")
                    with st.form(f"rev-{rid}"):
                        roles = st.multiselect("Confirm readers (may be narrowed, never widened)",
                                               vr["allowed_role_ids"], default=vr["allowed_role_ids"])
                        reason = st.text_input("Reason (required to reject)")
                        ok = st.checkbox("I have reviewed the proposed content and its visibility")
                        c1, c2 = st.columns(2)
                        if c1.form_submit_button("Approve and publish"):
                            set_notice(session, session.review_knowledge_gap(
                                rid, approve=True, content_hash=p["content_hash"], confirmed_role_ids=roles,
                                confirm=ok))
                            st.rerun()
                        if c2.form_submit_button("Reject"):
                            set_notice(session, session.review_knowledge_gap(rid, approve=False, reason=reason,
                                                                             confirm=ok))
                            st.rerun()


def render_response(session: PulseSession, resp, key: str, latest: bool) -> None:
    st.markdown(f"{STATUS_STYLE.get(resp.status.value, '')} `{resp.status.value}` · {resp.intent.value}")
    card = resp.data.get("export_decision") if resp.data else None
    if card:
        render_decision_card(card)
    nav = resp.data.get("navigator") if resp.data else None
    sprint = resp.data.get("sprint_pulse") if resp.data else None
    if nav:
        render_navigator(nav)
        with st.expander("Text answer"):
            st.markdown(resp.message.replace("\n", "  \n"))
    elif sprint and resp.data.get("view") == "PORTFOLIO_AGGREGATE":
        st.markdown(resp.message.split("\n\n")[0])
        render_portfolio(resp.data)
    elif sprint and resp.status is ResponseStatus.SUCCESS:
        st.markdown(resp.message.split("\n\n")[0])
        render_sprint(sprint)
        with st.expander("Text answer"):
            st.markdown(resp.message.replace("\n", "  \n"))
    elif resp.data and resp.data.get("handover") and resp.status is ResponseStatus.SUCCESS:
        render_handover(resp.data["handover"])
    else:
        st.markdown(resp.message.replace("\n", "  \n"))
    data = resp.data or {}
    if data.get("onboarding") and resp.status is ResponseStatus.SUCCESS:
        render_onboarding(session, data["onboarding"], data.get("can_update_own", False), key, latest)
    if data.get("quiz") and resp.status is ResponseStatus.SUCCESS:
        render_quiz(session, data["quiz"], key, latest)
    if data.get("quiz_results"):
        qr = data["quiz_results"]
        if qr.get("attempts"):
            st.dataframe(qr["attempts"], hide_index=True, width="stretch")
        elif qr.get("level") == "AGGREGATE" and not qr.get("suppressed"):
            st.info(f"{qr['people']} people · mean best score {qr['mean_best_score']} · {qr['passed']} at or above "
                    "the pass mark (aggregate only)")
    if data.get("knowledge_gap") and resp.status in (ResponseStatus.NO_EVIDENCE, ResponseStatus.SUCCESS) \
            and data["knowledge_gap"].get("category") in ("KNOWLEDGE_GAP", "POSSIBLE_GAP", "OFF_TOPIC",
                                                             "NOT_PERMITTED", "ALREADY_REQUESTED") and latest:
        render_gap_action(session, data["knowledge_gap"], key)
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
        ready = session.semantic_ready()
        st.caption("Semantic index: ready" if ready else "Semantic index: not prepared yet (the first semantic "
                   "query embeds your authorised documents, a few seconds)")
        auto = st.checkbox("Prepare automatically for this persona and project", key="auto_warm", value=False)
        if choice != "bm25" and not ready and (auto or st.button("Prepare semantic index", key="prep")):
            with st.spinner("Embedding only the documents your persona may read, locally..."):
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
    for title, group in (("Handover & onboarding examples", HANDOVER_EXAMPLES),
                         ("Sprint Pulse examples (mock ADO)", SPRINT_EXAMPLES),
                         ("Navigator examples", NAVIGATOR_EXAMPLES), ("Export examples", EXPORT_EXAMPLES),
                         ("Other", OTHER_EXAMPLES)):
        st.markdown(f"**{title}**")
        for q in group:
            if st.button(q, key=f"ex-{EXAMPLES.index(q)}", width="stretch"):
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
    render_quiz_feedback(session)
    render_approvals(session)
    render_knowledge_loop(session)

question = st.chat_input("Ask a question or type /pulse")
if not question:
    question = st.session_state.pop("pending_question", None)
if question:
    before = scope_key(session)
    first_semantic = session.retrieval_mode in ("semantic", "hybrid") and not session.semantic_ready()
    label = ("Preparing the semantic index for your authorised documents (first query only)..."
             if first_semantic else "Thinking (offline)...")
    with st.spinner(label):
        session.ask(question)
    if scope_key(session) != before:
        st.session_state.notice = None
    st.rerun()
