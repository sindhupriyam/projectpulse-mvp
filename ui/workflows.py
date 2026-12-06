"""Interactive workflow controls (Phase 7, Stage 7).

Every state change goes through an explicit, typed ``PulseSession`` action with
confirmation. Chat text never mutates state, and retrying a message never
replays these controls. Results are stored on the conversation that issued
them (``Conversation.notice`` / ``quiz_feedback``), so they never leak into
another persona's or project's thread.
"""

from __future__ import annotations

import streamlit as st

from projectpulse.core.contracts import ResponseStatus


def set_notice(conv, resp) -> None:
    conv.notice = (resp.status.value, resp.message)


# --------------------------------------------------------------------------- #
# Export: request approval (requester) and decide (designated approver)
# --------------------------------------------------------------------------- #


def _once(conv, key: str, resp) -> None:
    """Remember a one-shot form whose explicit action succeeded, so a rerun never offers it again."""
    if resp.status is ResponseStatus.SUCCESS:
        conv.submitted_forms.add(key)


def render_request_action(conv, action: dict, key: str) -> None:
    if f"req-{key}" in conv.submitted_forms:
        st.caption("Simulated approval request submitted. Its state is under Workflow items.")
        return
    with st.form(f"req-{key}", border=True):
        st.markdown("**Request approval** · explicit simulated action")
        st.caption("Checking is not approving: this only records a simulated request for the designated approver. "
                   "Nothing is transferred and no one is notified.")
        ack = st.checkbox("I confirm the required controls above will be applied (they cannot be waived).")
        if st.form_submit_button("Submit simulated approval request", type="primary"):
            resp = conv.session.submit_export_approval(action["decision_id"], action["parameters"], ack)
            _once(conv, f"req-{key}", resp)
            set_notice(conv, resp)
            st.rerun()


def approvals_panel(conv):
    """(needs_action, render) for the export approval queue visible to this persona, or None."""
    session = conv.session
    resp = session.export_approval_requests()
    if resp.status is not ResponseStatus.SUCCESS:
        return None
    requests = resp.data["approval_requests"]
    can_decide = resp.data["can_decide"]
    if not requests and not can_decide:
        return None
    pending = can_decide and any(r["state"] == "PENDING" for r in requests)

    def render() -> None:
        st.markdown("**Simulated export approval requests**")
        st.caption("Local demo records only. No notifications are sent and no data is transferred.")
        if not requests:
            st.caption("None.")
        for r in requests:
            with st.container(border=True):
                st.markdown(f"**{r['request_id']}** · {r['state']} · {r['data_tier']} {r['source_region']} → "
                            f"{r['target_region']} · requested by {r['requester']} · approver {r['approver']}")
                st.caption("Controls: " + "; ".join(r["required_controls"]))
                if r["state"] == "PENDING" and can_decide:
                    c1, c2, _ = st.columns([1, 1, 3])
                    if c1.button("Approve (simulated)", key=f"ap-{r['request_id']}", type="primary"):
                        set_notice(conv, session.decide_export_approval(r["request_id"], True))
                        st.rerun()
                    if c2.button("Reject (simulated)", key=f"rj-{r['request_id']}"):
                        set_notice(conv, session.decide_export_approval(r["request_id"], False))
                        st.rerun()
    return pending, render


# --------------------------------------------------------------------------- #
# Handover: checklist, quiz and knowledge gaps
# --------------------------------------------------------------------------- #


def render_onboarding(conv, ob: dict, can_update: bool, key: str, latest: bool) -> None:
    session = conv.session
    if ob.get("level") == "AGGREGATE":
        st.info(ob.get("note") or f"{ob['tracked_joiners']} tracked joiners · mean completion "
                f"{ob['mean_completion_pct']}% · {ob['fully_complete']} fully complete (aggregate only)")
        return
    for p in ob.get("progress", []):
        st.markdown(f"**{p['employee']}** · {p['title']} · {p['completed']}/{p['total']} complete")
        st.progress(p["completed"] / p["total"] if p["total"] else 0.0)
        st.dataframe([{"Item": i["item_id"], "Day": i["day"], "Task": i["text"], "Done": i["completed"]}
                      for i in p["items"]], hide_index=True, width="stretch")
        if can_update and latest:
            with st.form(f"ob-{key}", border=True):
                st.markdown("**Update one item of your own checklist** · explicit action (simulated record)")
                c1, c2 = st.columns([3, 2])
                item = c1.selectbox("Item", [i["item_id"] for i in p["items"]],
                                    format_func=lambda i: next(f"{x['item_id']} · {x['text'][:60]}"
                                                               for x in p["items"] if x["item_id"] == i))
                done = c2.radio("Set to", ["complete", "not complete"], horizontal=True) == "complete"
                ok = st.checkbox("I confirm this update")
                if st.form_submit_button("Update item", type="primary"):
                    set_notice(conv, session.update_onboarding_item(item, done, confirm=ok))
                    session.ask("Show my onboarding progress")
                    st.rerun()
        elif not can_update:
            st.caption("Progress is view only for your role.")


def render_quiz(conv, quiz: dict, key: str, latest: bool) -> None:
    st.caption(quiz["notice"])
    if not latest:
        return
    if key in conv.submitted_forms:
        # One submission per issued quiz: a rerun or a second click never records another attempt.
        st.caption("Answers submitted. Ask for the readiness quiz again to retake it.")
        return
    with st.form(f"quiz-{key}", border=True):
        answers = {}
        for n, q in enumerate(quiz["questions"], 1):
            labels = [f"{c['key']}. {c['text']}" for c in q["choices"]]
            pick = st.radio(f"{n}. {q['text']}", labels, index=None, key=f"{key}-{q['question_id']}")
            answers[q["question_id"]] = pick.split(".")[0] if pick else ""
        ok = st.checkbox("I confirm I want to submit these answers")
        if st.form_submit_button("Submit answers", type="primary"):
            resp = conv.session.submit_quiz(quiz["quiz_id"], answers, confirm=ok)
            if (resp.data or {}).get("quiz_result"):          # an attempt was recorded
                conv.submitted_forms.add(key)
            set_notice(conv, resp)
            conv.quiz_feedback = (resp.data.get("quiz_result"), [c.record_id for c in resp.citations])
            st.rerun()


def render_quiz_feedback(conv) -> None:
    fb = conv.quiz_feedback
    if not fb or not fb[0]:
        return
    res = fb[0]
    with st.container(border=True, key=f"quizfb_{conv.conv_id}"):
        st.subheader(f"Readiness self-check result: {res['score']}/{res['total']}")
        st.caption(res["notice"])
        for f in res["feedback"]:
            mark = "✅" if f["correct"] else "❌"
            st.markdown(f"{mark} {f['text']}  \nYour answer {f['your_answer']}; correct {f['correct_answer']} "
                        f"({f['correct_text']}). {f['explanation']}  \nSources: {', '.join(f['sources'])}")


def render_quiz_results(qr: dict) -> None:
    if qr.get("attempts"):
        st.dataframe(qr["attempts"], hide_index=True, width="stretch")
    elif qr.get("level") == "AGGREGATE" and not qr.get("suppressed"):
        st.info(f"{qr['people']} people · mean best score {qr['mean_best_score']} · {qr['passed']} at or above "
                "the pass mark (aggregate only)")


def render_gap_action(conv, gap: dict, key: str) -> None:
    st.info(gap["note"])
    action = gap.get("suggested_action")
    if f"gap-{key}" in conv.submitted_forms:
        st.caption("Knowledge-gap request submitted. Its state is under Workflow items.")
    elif gap["category"] in ("KNOWLEDGE_GAP", "POSSIBLE_GAP") and action:
        with st.form(f"gap-{key}", border=True):
            st.markdown("**Submit a knowledge-gap request** · explicit simulated action")
            st.caption("Nothing is sent automatically. No Teams message, e-mail or notification is sent.")
            ok = st.checkbox("I confirm I want to submit this question")
            if st.form_submit_button("Submit knowledge-gap request", type="primary"):
                resp = conv.session.submit_knowledge_gap(action["question"], confirm=ok)
                _once(conv, f"gap-{key}", resp)
                set_notice(conv, resp)
                st.rerun()


def knowledge_loop_panel(conv):
    """(needs_action, render) for the knowledge-gap queue visible to this persona, or None."""
    session = conv.session
    resp = session.knowledge_gap_requests()
    if resp.status is not ResponseStatus.SUCCESS:
        return None
    kg = resp.data["knowledge_gaps"]
    reqs = kg.get("requests") or []
    if not reqs and not kg.get("aggregate"):
        return None
    can_review = resp.data["can_review"]
    pending = any((r["state"] == "PENDING_REVIEW" and can_review)
                  or r.get("can_respond") for r in reqs)

    def render() -> None:
        st.markdown("**Simulated knowledge-gap workflow**")
        st.caption("Local demo records only. Expert responses come from synthetic fixtures; nothing is published "
                   "without a human reviewer's explicit approval.")
        if kg.get("aggregate"):
            st.markdown("Requests by state (aggregate): " + ", ".join(
                f"{k} {v}" for k, v in kg["aggregate"]["by_state"].items() if v))
        for r in reqs:
            rid = r["request_id"]
            with st.container(border=True):
                st.markdown(f"**{rid}** · {r['state']} · {r.get('topic')} · requested by {r.get('requester') or '-'} · "
                            f"expert {r.get('expert') or 'none found'}")
                st.caption(r.get("question", ""))
                if r.get("published_entry_id"):
                    st.success(f"Approved and published as {r['published_entry_id']}.")
                if r.get("rejection_reason"):
                    st.caption(f"Rejected: {r['rejection_reason']}")
                if r.get("can_respond"):                 # designated expert only (enforced again by the backend)
                    if st.button("Release simulated expert response (designated expert only)", key=f"rsp-{rid}"):
                        set_notice(conv, session.respond_to_knowledge_gap(rid, confirm=True))
                        st.rerun()
                p = r.get("proposal")
                if p:
                    st.markdown(f"**Proposed {p['entry_id']}** ({p['classification']}): {p['answer']}")
                    vr = r["visibility_review"]
                    st.caption(f"Derived readers: {', '.join(vr['allowed_roles'])} · excluded: "
                               f"{', '.join(vr['excluded_roles']) or 'none'} · {vr['summary_only_roles_receive']}")
                    if r["state"] == "PENDING_REVIEW" and can_review:
                        if r.get("separation_of_duties") == "MVP_EXCEPTION_SINGLE_APPROVER":
                            st.warning("Simulated MVP exception: the responding expert is also the only authorised "
                                       "approver. Production would require independent review.")
                        with st.form(f"rev-{rid}", border=False):
                            role_names = dict(zip(vr["allowed_role_ids"], vr["allowed_roles"]))
                            roles = st.multiselect("Confirm readers (may be narrowed, never widened)",
                                                   vr["allowed_role_ids"], default=vr["allowed_role_ids"],
                                                   format_func=lambda r: role_names.get(r, r))
                            reason = st.text_input("Reason (required to reject)")
                            ok = st.checkbox("I have reviewed the proposed content and its visibility")
                            c1, c2, _ = st.columns([1, 1, 2])
                            if c1.form_submit_button("Approve and publish", type="primary"):
                                set_notice(conv, session.review_knowledge_gap(
                                    rid, approve=True, content_hash=p["content_hash"], confirmed_role_ids=roles,
                                    confirm=ok))
                                st.rerun()
                            if c2.form_submit_button("Reject"):
                                set_notice(conv, session.review_knowledge_gap(rid, approve=False, reason=reason,
                                                                              confirm=ok))
                                st.rerun()
    return pending, render


def render_workflow_items(conv) -> None:
    """Approvals and knowledge-gap queues for the current persona and project, in one compact expander."""
    if not conv.project_id:
        return
    panels = [p for p in (approvals_panel(conv), knowledge_loop_panel(conv)) if p]
    if not panels:
        return
    actionable = any(p[0] for p in panels)
    label = "Workflow items · action needed" if actionable else "Workflow items"
    with st.expander(f":material/assignment: {label}", expanded=actionable):
        for _, render in panels:
            render()
