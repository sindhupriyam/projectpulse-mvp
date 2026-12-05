#!/usr/bin/env python3
"""Offline Phase 2 demonstration of the PulseSkill facade (no Streamlit, no network, no API key).

Usage (from the repository root, with the venv active):

    python scripts/pulse_demo.py             # run all eight scenarios
    python scripts/pulse_demo.py 3 5         # run selected scenarios
    python scripts/pulse_demo.py --json      # print full JSON responses

These are CORE-LAYER demonstrations. The four capabilities themselves are
placeholders in Phase 2 and say so (status NOT_IMPLEMENTED). All people,
projects and documents are synthetic.
"""

from __future__ import annotations

import argparse
import json
import sys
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
    for key in ("blockers", "parameters", "decision", "projects", "permitted", "recorded"):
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
    heading(5, "A Product Owner can request an export check but cannot approve a transfer")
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
              "Why is ADO #4018 blocked?", "What should I learn on my first day?",
              "Should I deploy the export pipeline?", "What is churn?"):
        show(s, q)


SCENARIOS = (s1, s2, s3, s4, s5, s6, s7, s8)


def main() -> int:
    global AS_JSON
    parser = argparse.ArgumentParser(description="Offline PulseSkill demo (synthetic data).")
    parser.add_argument("scenarios", nargs="*", type=int, help="scenario numbers 1-8 (default: all)")
    parser.add_argument("--json", action="store_true", help="print full JSON responses")
    args = parser.parse_args()
    AS_JSON = args.json
    skill = PulseSkill()
    print("ProjectPulse Phase 2 core demo. SYNTHETIC DATA; simulated personas (not real authentication).")
    for n in args.scenarios or range(1, 9):
        if not 1 <= n <= 8:
            parser.error(f"unknown scenario {n}")
        SCENARIOS[n - 1](skill)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
