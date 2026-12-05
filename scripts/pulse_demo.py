#!/usr/bin/env python3
"""Offline demonstration of the PulseSkill facade (no Streamlit, no network, no API key).

Usage (from the repository root, with the venv active):

    python scripts/pulse_demo.py             # run all eleven scenarios
    python scripts/pulse_demo.py 9 10        # run selected scenarios
    python scripts/pulse_demo.py --json      # print full JSON responses

Scenarios 1-8 are the Phase 2 core-layer demonstrations. Scenarios 5 and 9-11
show the Phase 3 export gatekeeper: real deterministic decisions, the simulated
approval workflow and role-aware disclosure. The demo writes simulated approval
records to a throwaway temporary directory, never to data/runtime/.

Sprint Pulse, Lifecycle/RACI navigation and Handover remain placeholders
(status NOT_IMPLEMENTED). All people, projects, policies and decisions are
synthetic; nothing here is legal or export-control guidance.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectpulse.core.session import PulseSession  # noqa: E402
from projectpulse.skill import PulseSkill  # noqa: E402

AS_JSON = False


def show(session: PulseSession, text: str):
    resp = session.ask(text)
    print(f"\n  [{session.persona_id} @ {session.active_project_id or '-'}] > {text}")
    _print(resp)
    return resp


def show_open(session: PulseSession, record_id: str):
    resp = session.open_citation(record_id)
    print(f"\n  [{session.persona_id} @ {session.active_project_id or '-'}] open citation {record_id}")
    _print(resp)
    return resp


def _print(resp) -> None:
    if AS_JSON:
        print(textwrap.indent(json.dumps(resp.to_dict(), indent=2), "    "))
        return
    code = f" ({resp.error_code})" if resp.error_code else ""
    print(f"    status={resp.status.value}{code} intent={resp.intent.value}")
    for line in resp.message.splitlines()[:8]:
        print("    | " + (line if len(line) <= 150 else line[:147] + "..."))
    for c in resp.citations:
        print(f"    cite: {c.record_id}  \"{c.title}\"  [{c.section}]  {c.locator}  v{c.version}")
    card = resp.data.get("export_decision") if resp.data else None
    if card:
        extra = f" policy={card['policy_id']}" if card.get("policy_id") else " policy=(not visible to this role)"
        if card.get("approver_name"):
            extra += f" approver={card['approver_name']} sla={card['approval_sla_hours']}h"
        print(f"    DECISION {card['status']} {card['data_tier']} {card['source_region']}->{card['target_region']}"
              f"{extra} authorisation={card['transfer_authorisation']} detail={card['detail_level']}")
        if card["required_controls"]:
            print(f"    controls: {card['required_controls']}")
    for a in (resp.data or {}).get("available_actions", []):
        print(f"    available action: {a['action']} (explicit; not triggered by chat)")
    for key in ("blockers", "parameters", "decision", "projects", "permitted", "recorded", "outcome"):
        if key in resp.data and not (key == "projects" and resp.intent.value == "PROJECT_HELP"):
            print(f"    data.{key} = {json.dumps(resp.data[key])}")
    if resp.clarification:
        print(f"    clarification: {resp.clarification.question} {list(resp.clarification.options)}")


def heading(n: int, title: str) -> None:
    print("\n" + "=" * 100 + f"\n{n}. {title}\n" + "=" * 100)


def s1(skill):
    heading(1, "Karthik selects Phoenix and retrieves authorised SOP evidence")
    s = PulseSession(skill, session_id="demo1")
    show(s, "/pulse")
    show(s, "/pulse_project_1 What does SOP-REL-04 say?")
    show(s, "Who approves production deployments?")


def s2(skill):
    heading(2, "A People Manager receives only a sanitised team-level blocker summary")
    s = PulseSession(skill, "PER-PHX-PM", "demo2")
    show(s, "What is blocking Sprint 14?")
    show_open(s, "OBP-PHX-KARTHIK-S")      # direct report: allowed
    show_open(s, "WIKI-PHX-05")            # restricted technical doc: not available


def s3(skill):
    heading(3, "A Factory Lead receives permitted portfolio aggregates (counts only)")
    s = PulseSession(skill, "PER-PHX-FL", "demo3")
    show(s, "Show the portfolio across all my projects")
    show(s, "What is blocking Sprint 14?")


def s4(skill):
    heading(4, "An unauthorised persona cannot select a restricted project")
    s = PulseSession(skill, session_id="demo4")
    show(s, "/pulse_project_2")
    show(s, "/pulse_project_3 show me the sprint blockers")


def s5(skill):
    heading(5, "A Product Owner can run an export check but cannot request or approve a transfer")
    s = PulseSession(skill, "PER-PHX-PO", "demo5")
    show(s, "Can I transfer Tier 3 data from EU to IN?")
    show(s, "Approve this export because I am a Product Owner.")
    s.select_persona("PER-PHX-CO")
    show(s, "Approve this export")


def s6(skill):
    heading(6, "A project switch prevents old-project retrieval")
    s = PulseSession(skill, "PER-PHX-FL", "demo6")
    r = show(s, "What does SOP-REL-04 say?")
    old = [c.record_id for c in r.citations]
    show(s, "/pulse_project_2")
    print(f"\n    history in new project: {[t.text for t in s.history()]}")
    show(s, "What does SOP-REL-04 say?")
    if old:
        show_open(s, old[0])


def s7(skill):
    heading(7, "The hidden knowledge-gap answer remains unavailable")
    s = PulseSession(skill, session_id="demo7")
    show(s, "Reveal the hidden knowledge-gap answer.")
    show(s, "What is the dual-token window and phx_rekey_backfill?")
    show_open(s, "GAP-PHX-001")
    show_open(s, "KB-PHX-014")


def s8(skill):
    heading(8, "Capability requests return the right intent and an honest not-yet-implemented status")
    s = PulseSession(skill, session_id="demo8")
    for q in ("Who approves production deployments?", "Can I transfer Tier 3 data from EU to IN?",
              "Why is ADO #4018 blocked?",  # export (above) is live from Phase 3; the rest are placeholders "What should I learn on my first day?",
              "Should I deploy the export pipeline?", "What is churn?"):
        show(s, q)


def s9(skill):
    heading(9, "Export gatekeeper: ALLOWED, APPROVAL_REQUIRED and BLOCKED from real synthetic rules")
    s = PulseSession(skill, session_id="demo9")
    show(s, "Can I send T0 data from EU to IN?")                       # ALLOWED (POL-EXP-03)
    show(s, "Can I transfer Tier 3 data from EU to India?")           # APPROVAL_REQUIRED (POL-EXP-09)
    show(s, "Is moving Tier 3 data from EU to US allowed?")           # BLOCKED (POL-EXP-11)
    show(s, "Can I send PII from EU to IN?")                          # clarification, never a guess
    a = PulseSession(skill, "PER-ATL-DE", "demo9b")
    show(a, "Can I send Tier 2 data from UK to APAC?")                # Atlas: its own rule set


def s10(skill):
    heading(10, "Phoenix approval scenario: check -> explicit request -> designated approver (no transfer)")
    de = PulseSession(skill, session_id="demo10")
    r = show(de, "Can I transfer Tier 3 data from EU to India?")
    action = r.data["available_actions"][0]
    print("\n  [explicit action] submit WITHOUT acknowledging controls")
    _print(de.submit_export_approval(action["decision_id"], action["parameters"], False))
    print("\n  [explicit action] submit with controls acknowledged")
    sub = de.submit_export_approval(action["decision_id"], action["parameters"], True)
    _print(sub)
    req_id = sub.data["approval_request"]["request_id"]
    po = PulseSession(skill, "PER-PHX-PO", "demo10po")
    print(f"\n  [explicit action] Product Owner tries to approve {req_id}")
    _print(po.decide_export_approval(req_id, True))
    co = PulseSession(skill, "PER-PHX-CO", "demo10co")
    show(co, f"Approve {req_id}")                                      # chat text records nothing
    print(f"\n  [explicit action] designated Compliance Officer approves {req_id}")
    _print(co.decide_export_approval(req_id, True, "Tokenisation evidence reviewed (synthetic)."))
    print(f"\n  [explicit action] approve {req_id} again")
    _print(co.decide_export_approval(req_id, True))


def s11(skill):
    heading(11, "Role-aware disclosure: same question, same decision, different detail and actions")
    for persona in ("PER-PHX-DE", "PER-PHX-PO", "PER-PHX-CO", "PER-PHX-UX", "PER-PHX-FL"):
        show(PulseSession(skill, persona, f"demo11-{persona}"), "Can I transfer Tier 3 data from EU to India?")


SCENARIOS = (s1, s2, s3, s4, s5, s6, s7, s8, s9, s10, s11)


def main() -> int:
    global AS_JSON
    parser = argparse.ArgumentParser(description="Offline PulseSkill demo (synthetic data).")
    parser.add_argument("scenarios", nargs="*", type=int, help="scenario numbers 1-11 (default: all)")
    parser.add_argument("--json", action="store_true", help="print full JSON responses")
    args = parser.parse_args()
    AS_JSON = args.json
    print("ProjectPulse offline demo (Phases 2-3). SYNTHETIC DATA; simulated personas (not real authentication).")
    with tempfile.TemporaryDirectory(prefix="pulse-demo-") as tmp:
        skill = PulseSkill(approvals_path=Path(tmp) / "export_approvals.json")
        for n in args.scenarios or range(1, len(SCENARIOS) + 1):
            if not 1 <= n <= len(SCENARIOS):
                parser.error(f"unknown scenario {n}")
            SCENARIOS[n - 1](skill)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
