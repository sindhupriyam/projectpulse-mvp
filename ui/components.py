"""Capability components rendered inside assistant messages (Phase 7, Stage 6).

Display only: every value comes from the authorised ``PulseResponse`` the
facade returned. Nothing here decides, filters or summarises. Compliance
status, RACI letters, approvers and metrics are shown exactly as the backend
produced them. Record text is rendered as Markdown (never as raw HTML).
"""

from __future__ import annotations

import streamlit as st

MODE_LABEL = {"bm25": "BM25 (lexical)", "semantic": "Semantic (local embeddings)", "hybrid": "Hybrid (BM25 + semantic)",
              "structured_lookup": "Structured lookup (no ranking)"}
MODE_SHORT = {"bm25": "BM25", "semantic": "Semantic", "hybrid": "Hybrid"}
FALLBACK_REASON = {"EMBEDDING_MODEL_UNAVAILABLE": "embedding model unavailable",
                   "MODEL_FILES_MISSING": "embedding model not downloaded",
                   "DEPENDENCIES_MISSING": "optional semantic dependencies not installed",
                   "LOAD_FAILED": "embedding model failed to load",
                   "DISABLED_BY_CONFIGURATION": "semantic retrieval disabled by configuration"}
STATE_ORDER = ("To Do", "In Progress", "Blocked", "Done", "Unknown")


def md_escape(text: str) -> str:
    """Escape Markdown control characters in user-typed text (it is never rendered as HTML)."""
    out = str(text)
    for ch in "\\`*_{}[]()#+!|<>~:$":
        out = out.replace(ch, "\\" + ch)
    return out


def md_safe(text: str) -> str:
    """Backend messages may contain Markdown formatting, but never active links or images (Phase 9).

    Defence in depth for generated or retrieved text: an image would make the browser fetch an external URL,
    and a link could disguise its target. Sources are shown only as re-authorised citations.
    """
    out = str(text)
    for seq, repl in (("![", "!\\["), ("](", "]\\("), ("<http", "\\<http"), ("<ftp", "\\<ftp")):
        out = out.replace(seq, repl)
    return out


# --------------------------------------------------------------------------- #
# Retrieval
# --------------------------------------------------------------------------- #


#: Phase 8: display text for the backend's safe generation reason codes (never provider payloads).
GENERATION_REASON = {
    "MISSING_CREDENTIALS": "provider credentials not configured", "MISSING_MODEL": "model not configured",
    "INVALID_CONFIGURATION": "invalid provider configuration", "DISABLED_BY_CONFIGURATION": "provider disabled",
    "TIMEOUT": "provider timed out", "NETWORK": "network unavailable", "RATE_LIMITED": "provider rate limit",
    "AUTH_FAILED": "provider rejected the credentials", "BAD_REQUEST": "provider rejected the request",
    "PROVIDER_UNAVAILABLE": "provider unavailable", "MALFORMED_RESPONSE": "malformed provider output",
    "BLOCKED_BY_PROVIDER": "provider declined to answer", "TRUNCATED": "provider output truncated",
    "NOT_ELIGIBLE_RELATED_EVIDENCE": "related material only, not sent to a provider",
}


def generation_text(gen: dict | None) -> str | None:
    """One caption saying how the answer's prose was produced. None when nothing was rendered."""
    if not gen:
        return None
    mode = gen.get("mode")
    reason = gen.get("fallback_reason") or ""
    if mode == "LLM_GROUNDED":
        return f"Answer: LLM-assisted (grounded) · {gen.get('provider_label') or gen.get('provider_used')}"
    if mode == "OFFLINE_FALLBACK":
        why = ("generated text failed validation" if reason.startswith("VALIDATION_")
               else GENERATION_REASON.get(reason, "provider unavailable"))
        return f"Answer: offline fallback ({why})"
    if reason in GENERATION_REASON:
        return f"Answer: offline deterministic ({GENERATION_REASON[reason]})"
    return "Answer: offline deterministic"


def render_generation_caption(gen: dict | None) -> None:
    text = generation_text(gen)
    if text:
        st.caption(text)


def render_retrieval_caption(info: dict | None) -> None:
    if not info:
        return
    used = info.get("mode_used")
    text = f"Retrieval: {MODE_LABEL.get(used, used)}"
    if info.get("fallback") and info.get("mode_requested"):
        reason = FALLBACK_REASON.get(info.get("fallback_reason"), "semantic retrieval unavailable")
        text += f" · fell back from {info['mode_requested']} ({reason})"
    st.caption(text)


# --------------------------------------------------------------------------- #
# B. Export Gatekeeper
# --------------------------------------------------------------------------- #


def render_decision_card(card: dict, key: str) -> None:
    status = card["status"]
    with st.container(key=f"decision_{status}_{key}"):
        st.markdown(f"**{status}** · {card['data_tier']} · {card['source_region']} → {card['target_region']}")
        authorised = "Permitted by rule" if card["transfer_authorisation"] == "PERMITTED_SUBJECT_TO_CONTROLS" else "No"
        facts = [f"Transfer authorised? **{authorised}**",
                 f"Approval required: **{'Yes' if card['approval_required'] else 'No'}**",
                 f"Policy: **{card.get('policy_id') or 'not available to your role'}**"]
        st.markdown(" · ".join(facts))
        if card.get("approver_name"):
            st.markdown(f"Approver: **{card['approver_name']}** · SLA {card['approval_sla_hours']} hours (target)")
        if card["required_controls"]:
            st.markdown("Required controls:  \n" + "  \n".join(f"- {c}" for c in card["required_controls"]))
        req = card.get("approval_request")
        if req:
            st.markdown(f"Simulated approval request **{req['request_id']}**: {req['state']}")
        if card.get("detail_level") == "FULL":
            st.caption(f"Rule {card.get('rule_id')} v{card.get('rule_version')} · ruleset {card.get('ruleset_version')} "
                       f"· decision {card['decision_id']}")
        else:
            st.caption(f"Decision {card['decision_id']}")
        st.caption(card["disclaimer"])


# --------------------------------------------------------------------------- #
# A. Navigator
# --------------------------------------------------------------------------- #

_BASIS = {"STRUCTURED_DATA": "Structured answer from project records",
          "RETRIEVED_EVIDENCE": "Extracted from authorised documents",
          "PRE_SANITISED_SUMMARY": "Pre-sanitised summary (summary access only)",
          "NONE": "Insufficient authorised evidence"}


def render_raci_table(view: dict) -> None:
    st.markdown(f"**{view['activity']}** · phase {view['phase']}" +
                (f" · showing {view['letter_filter']} only" if view.get("letter_filter") else ""))
    st.table([{"RACI": f"{a['letter']} ({a['letter_name']})", "Role": a["role"], "Person": a["person"]}
              for a in view["assignments"]])


def render_navigator(nav: dict, key: str) -> None:
    weak = nav["answer_type"] in ("INSUFFICIENT_EVIDENCE", "CLARIFICATION")
    (st.warning if weak else st.markdown)(f"**{nav['headline']}**")
    st.caption(f"{nav['answer_type'].replace('_', ' ').title()} · {_BASIS[nav['basis']]}")
    proc = nav.get("procedure")
    if proc:
        st.markdown(f"**Procedure: {proc['title']}** (`{proc['record_id']}` v{proc['version']})")
        with st.container(key=f"steps_{key}"):
            for step in proc["steps"]:
                marker = " · *relevant to your question*" if step["relevant"] else ""
                st.markdown(f"**Step {step['n']}**{marker}  \n{step['text']}")
        if proc.get("approval"):
            st.markdown(f"Approval: **{proc['approval']['approver']}**, {proc['approval']['sla_hours']}-hour SLA (target)")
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
        st.markdown("**Requirements**  \n" + "  \n".join(f"- {r}" for r in doc["requirements"]))
    if nav.get("escalation"):
        st.markdown("**Escalation**  \n" + "  \n".join(f"- {e['text']} (`{e['source_id']}`)" for e in nav["escalation"]))
    if nav.get("related"):
        st.caption("Related authorised records: " + ", ".join(f"{r['title']} ({r['record_id']})"
                                                             for r in nav["related"]))
    for note in nav.get("notes", []):
        st.caption(f"ℹ️ {note}")


# --------------------------------------------------------------------------- #
# C. Sprint Pulse
# --------------------------------------------------------------------------- #


def _dot_label(text: str) -> str:
    return str(text).replace("\\", " ").replace('"', "'")[:60]


def render_dependency_chain(a: dict) -> None:
    """Chain diagram from the AUTHORISED blocker analysis only (hidden items are never drawn)."""
    nodes, edges = {}, []
    item = a["item"]
    chain = [n for n in a.get("upstream_chain", []) if n.get("ado_id")] + [item] + \
        [n for n in a.get("downstream_impacted", []) if n.get("ado_id")]
    for n in chain:
        colour = {"BLOCKED": "#FDECEA", "DONE": "#E8F3EB", "IN_PROGRESS": "#FFF6E0"}.get(n.get("state_category"),
                                                                                        "#F5F6F8")
        nodes[n["ado_id"]] = (f'"{n["ado_id"]}" [label="#{n["ado_id"]}\\n{_dot_label(n.get("title", ""))}\\n'
                              f'{_dot_label(n.get("state", ""))}", style="filled,rounded", fillcolor="{colour}", '
                              f'color="#D5DAE1"]')
    ids = [n["ado_id"] for n in chain]
    edges += [f'"{x}" -> "{y}"' for x, y in zip(ids, ids[1:])]
    ap = a.get("approval_dependency")
    if ap:
        root = (a.get("root_cause") or item)["ado_id"]
        nodes["approval"] = (f'"approval" [label="Approval: {_dot_label(ap["approver_role"])}\\n'
                             f'{_dot_label(ap["approver"])} (SLA {ap["sla_hours"]}h target)", shape=note, color="#9A6700"]')
        edges.append(f'"approval" -> "{root}" [style=dashed]')
    if len(nodes) > 1:
        st.graphviz_chart('digraph { rankdir=LR; bgcolor="transparent"; node [shape=box, fontsize=10, '
                          'fontname="Segoe UI"]; edge [color="#64748B"]; '
                          + "; ".join(list(nodes.values()) + edges) + " }")
    if a.get("hidden_dependencies"):
        st.caption(f"{a['hidden_dependencies']} linked item(s) are not visible to your role and are not shown.")


def source_caption(src: dict | None) -> str:
    """Provenance line for Sprint Pulse: mock (synthetic) or live, plus when the data was read."""
    if not src:
        return ""
    icon = "🧪" if src.get("mode") == "mock" else "🔗"
    when = f" · retrieved {src['retrieved_at']}" if src.get("retrieved_at") else ""
    return f"{icon} {src.get('label', '')}{when}"


def render_sprint(sp: dict) -> None:
    src = sp.get("data_source") or {}
    if src:
        st.caption(source_caption(src))
    sprint = sp.get("sprint") or {}
    if sprint:
        dates = f" · {sprint['start_date']} → {sprint['end_date']}" if sprint.get("start_date") else ""
        st.markdown(f"**{sp.get('project', '')} · {sprint.get('name')}** ({sprint.get('timeframe')}){dates}")
    m = sp.get("metrics")
    if m:
        s = m["by_state"]
        cols = st.columns(5)
        cols[0].metric("Work items", m["total_items"])
        cols[1].metric("Done", s["DONE"])
        cols[2].metric("In progress", s["IN_PROGRESS"])
        cols[3].metric("Blocked", s["BLOCKED"])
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
                           "double counting.")
            if pts.get("unestimated_units"):
                st.caption(f"Missing estimates: {pts['unestimated_units']} item(s) "
                           + (f"({', '.join('#' + str(i) for i in pts.get('unestimated_ids', []))}) "
                              if pts.get("unestimated_ids") else "")
                           + "are not counted as zero.")
            else:
                st.caption(f"Estimates complete: {pts['estimated_units']} of {pts['estimation_units']} "
                           "estimation units estimated.")
        elif m["level"] == "FIELDS":
            st.caption("Story points are not available to your role.")
        chart = (sp.get("charts") or {}).get("state_distribution")
        if chart:
            import pandas as pd
            order = [k for k in STATE_ORDER if k in chart]
            st.bar_chart(pd.DataFrame({"Items": [chart.get(k, 0) for k in order]}, index=order), height=160,
                         color="#0055B8", horizontal=True, sort=False, x_label="", y_label="Work items")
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
                    st.markdown(f":red-badge[Blocked] **#{it['ado_id']} {it['title']}** · {it['state']} · owner role "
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
        st.markdown("**Recommended next actions**  \n" + "  \n".join(f"- {x}" for x in sp["recommended_actions"]))
    for n in sp.get("notes", []):
        st.caption(n)


def render_portfolio(data: dict) -> None:
    st.caption(source_caption((data.get("sprint_pulse") or {}).get("data_source")))
    st.dataframe([{"Project": p["project_name"], "Sprint": p.get("sprint"),
                   "Blocked work": p.get("has_blocked_work"),
                   "Items": (p.get("metrics") or {}).get("total_items"),
                   "Blocked": (p.get("metrics") or {}).get("blocked_items"),
                   "Item completion %": (p.get("metrics") or {}).get("item_completion_pct")}
                  for p in data.get("projects", [])], hide_index=True, width="stretch")


# --------------------------------------------------------------------------- #
# D. Handover
# --------------------------------------------------------------------------- #


def _kt_card(t: dict) -> None:
    with st.container(border=True):
        if t.get("view") == "SUMMARY":
            st.markdown(f"**{t['title']}** `{t['record_id']}` · pre-sanitised summary")
            st.markdown(t["summary"])
            return
        st.markdown(f"**{t['title']}** `{t['transcript_id']}` · {t['meeting_date']} · synthetic transcript")
        st.caption(f"Objective: {t['objective']}")
        for label, k in (("Walkthrough", "walkthrough"), ("Decisions", "decisions"), ("Gotchas", "gotchas"),
                         ("Failure scenarios", "failure_scenarios"), ("Actions", "actions")):
            if t.get(k):
                st.markdown(f"*{label}*  \n" + "  \n".join(f"- {x['text']} `{x['segment']}`" for x in t[k]))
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
            st.markdown(f"**{g.get('title') or 'KT gotcha'}** `{g['record_id']}`"
                        + (f" `{g['segment']}`" if g.get("segment") else ""))
            st.markdown(g["text"])
            for lesson in g.get("lessons", []):
                st.caption(f"Lesson: {lesson}")


def _learning(steps: list) -> None:
    st.markdown("  \n".join(
        f"{s['order']}. **{s['step']}**: "
        + (", ".join(f"{m['title']} `{m['record_id']}`" for m in s["material"]) or s["note"]) for s in steps))


def _excerpt(text: str, n: int = 320) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _package_section(key: str, c) -> None:
    """Structured rendering of the remaining package sections (exactly the authorised fields returned)."""
    if key == "objectives":
        st.markdown(f"**{c.get('onboarding_objective', '')}**")
        st.markdown(c.get("description", ""))
        if c.get("sprint_goal"):
            st.caption(f"Current sprint goal: {c['sprint_goal']}")
    elif key == "systems":
        st.markdown("  \n".join(f"- **{x['heading']}** ({x['record_id']}): {x['body']}" for x in c))
    elif key == "responsibilities":
        names = {"R": "Responsible", "A": "Accountable", "C": "Consulted", "I": "Informed"}
        st.table([{"RACI": f"{k} ({names.get(k, k)})", "Activity": x["activity"], "Phase": x["phase"],
                   "Accountable": x.get("accountable", "")}
                  for k, v in (c.get("by_letter") or {}).items() for x in v])
    elif key == "workflows":
        for d in c:
            st.markdown(f"**{d['title']}** `{d['record_id']}`  \n{_excerpt(d.get('text', ''))}")
    elif key == "environment":
        for d in c.get("procedures", []):
            st.markdown(f"**{d['title']}** `{d['record_id']}`")
            steps = d.get("steps") or []
            if steps:
                st.markdown("  \n".join(f"{n}. {x}" for n, x in enumerate(steps, 1)))
            else:
                st.markdown(_excerpt(d.get("text", "")))
        if c.get("note"):
            st.caption(c["note"])
    elif key == "sprint":
        st.markdown(f"**{c.get('sprint', '')}** · goal: {c.get('goal', '')}")
        st.markdown(c.get("headline", ""))
        if c.get("data_source"):
            st.caption(f"🧪 {c['data_source']}")
    elif key == "experts":
        if c.get("accountable_for_your_activities"):
            st.markdown("**Accountable for your activities:** " + ", ".join(c["accountable_for_your_activities"]))
        if c.get("approvers"):
            st.table([{"Approval": a["for"].replace("_", " ").title(), "Approver": a["who"],
                       "SLA (h, target)": a["sla_hours"], "Reference": a.get("reference_id") or "-"}
                      for a in c["approvers"]])
        for e in c.get("escalation", []):
            st.markdown(f"**{e['title']}** `{e['record_id']}`  \n" + "  \n".join(f"- {x}" for x in e.get("steps", [])))
    else:
        st.caption("Shown in the full answer.")


def render_handover(h: dict) -> None:
    kind = h["kind"]
    st.markdown(f"**{h['headline']}**")
    if kind == "PACKAGE":
        for sec in h["sections"]:
            icon = "✅" if sec["status"] == "AVAILABLE" else "▫️"
            with st.expander(f"{icon} {sec['title']}", expanded=sec["key"] in ("objectives",)):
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
                    st.markdown("  \n".join(f"- **{d['title']}** `{d['record_id']}` ({d['view'].lower()})" for d in c))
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
                    _package_section(sec["key"], c)
    elif kind == "WALKTHROUGH":
        for d in h["walkthrough"]:
            with st.expander(f"{d['title']} · {d['record_id']}"):
                for sct in d.get("sections", []):
                    st.markdown(f"**{sct['heading']}**: {sct['body']}")
                if not d.get("sections"):
                    st.markdown(d.get("decision") or d["text"])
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
