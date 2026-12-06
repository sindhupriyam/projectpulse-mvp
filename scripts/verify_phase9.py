#!/usr/bin/env python3
"""Phase 9 verification: the Shark Tank demonstration, end to end, with the network BLOCKED.

Usage (repository root, venv active):

    python scripts/verify_phase9.py              # every scene in hybrid (if the model is present) and BM25
    python scripts/verify_phase9.py --measure cold     # also time demo operations (no warm-up)
    python scripts/verify_phase9.py --measure warmup   # ... with the recommended explicit warm-up
    python scripts/verify_phase9.py --json       # machine-readable results

Every prompt in docs/demo_script.md is executed here through ``PulseSession``, the same path the UI uses,
under the approved defaults (evidence rule v2, offline text, mock ADO). Runtime records go to a throwaway
temporary directory: ``data/runtime/`` is checked before and after and must be unchanged. Each socket connection
attempt is intercepted and counted, and the run fails if there is any.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

ATTEMPTS: list[str] = []


def _blocked(*args, **kwargs):
    ATTEMPTS.append("connect")
    raise OSError("network blocked by verify_phase9")


socket.socket.connect = _blocked                 # type: ignore[assignment]
socket.create_connection = _blocked              # type: ignore[assignment]

for _k in [k for k in os.environ if k.startswith("PULSE_") and k not in ("PULSE_EMBEDDING_MODEL_DIR",)]:
    os.environ.pop(_k)                           # approved defaults only: no provider, no live ADO, no overrides

from projectpulse.core.contracts import ResponseStatus  # noqa: E402
from projectpulse.core.embeddings import probe_encoder  # noqa: E402
from projectpulse.core.session import PulseSession  # noqa: E402
from ui.commands import HANDOVER_EXAMPLES  # noqa: E402

GAP = HANDOVER_EXAMPLES[-1]          # the flagship question, exactly as offered in the /pulse helper menu
RUNTIME = ROOT / "data" / "runtime"
RESULTS: list[dict] = []


def _ids(r):
    return [c.record_id for c in r.citations]


def step(mode, scene, persona, prompt, r, ok, note="", state_change=False):
    RESULTS.append({"mode": mode, "scene": scene, "persona": persona, "prompt": prompt,
                    "status": r.status.value if r is not None else "-", "citations": _ids(r)[:6] if r else [],
                    "ok": bool(ok), "note": note, "state_change": state_change})


def new_skill():
    from projectpulse.skill import PulseSkill
    rt = Path(tempfile.mkdtemp(prefix="pulse-phase9-"))
    os.environ["PULSE_RUNTIME_DIR"] = str(rt)
    return PulseSkill(approvals_path=rt / "export_approvals.json")


def session(skill, persona, mode):
    s = PulseSession(skill, persona, session_id=f"verify-{persona}")
    s.retrieval_mode = mode
    return s


def run_mode(mode: str) -> None:
    sk = new_skill()
    de, tl = session(sk, "PER-PHX-DE", mode), session(sk, "PER-PHX-TL", mode)
    co, fsd = session(sk, "PER-PHX-CO", mode), session(sk, "PER-PHX-FSD", mode)

    # Discovery
    r = de.ask("/pulse")
    step(mode, "0 Discovery", "Karthik (DE)", "/pulse", r,
         r.status is ResponseStatus.SUCCESS and "/pulse_project_1" in r.message and "/pulse_project_2" not in r.message,
         "lists only Phoenix for Karthik")
    cat = de.command_catalogue()
    step(mode, "0 Discovery", "Karthik (DE)", "[+] helper menu (command_catalogue)", None,
         [c.get("command") for c in cat.get("commands", [])] == ["/pulse", "/pulse_project_1"],
         "helper shows /pulse and /pulse_project_1 only")

    # Scene A: onboarding
    r = de.ask("/pulse_project_1")
    step(mode, "A Onboarding", "Karthik (DE)", "/pulse_project_1", r,
         r.status is ResponseStatus.SUCCESS and de.active_project_id == "PRJ-PHX")
    r = de.ask("What are the project objectives?")
    step(mode, "A Onboarding", "Karthik (DE)", "What are the project objectives?", r,
         r.status is ResponseStatus.SUCCESS and "PRJ-PHX" in _ids(r))
    r = de.ask("What are my responsibilities as a Data Engineer?")
    step(mode, "A Onboarding", "Karthik (DE)", "What are my responsibilities as a Data Engineer?", r,
         r.data.get("navigator", {}).get("answer_type") == "ROLE_RESPONSIBILITIES"
         and any(i.startswith("RACI-PHX-") for i in _ids(r)))
    r = de.ask("I am new to this project. Where should I start?")
    step(mode, "A Onboarding", "Karthik (DE)", "I am new to this project. Where should I start?", r,
         r.data.get("handover", {}).get("kind") == "PACKAGE" and r.citations, "role-specific 14-section package")
    r = de.ask("Explain the data pipeline architecture")
    step(mode, "A Onboarding", "Karthik (DE)", "Explain the data pipeline architecture", r,
         r.data.get("handover", {}).get("kind") == "WALKTHROUGH" and any(i.startswith("WIKI-PHX-") for i in _ids(r)))

    # Scene B: Navigator
    r = de.ask("What is the process for deploying to production?")
    step(mode, "B Navigator", "Karthik (DE)", "What is the process for deploying to production?", r,
         r.data.get("navigator", {}).get("answer_type") == "PROCEDURE" and "SOP-REL-04" in _ids(r))
    r = de.ask("Who approves production deployments?")
    step(mode, "B Navigator", "Karthik (DE)", "Who approves production deployments?", r,
         r.data.get("navigator", {}).get("answer_type") == "APPROVAL" and "SOP-REL-04" in _ids(r)
         and "Vikram Menon" in r.message and "24" in r.message)
    r = de.ask("What is the escalation process?")
    step(mode, "B Navigator", "Karthik (DE)", "What is the escalation process?", r,
         r.status is ResponseStatus.SUCCESS and "SOP-GEN-03" in _ids(r))

    # Scene C: Export Gatekeeper
    r = de.ask("Can I transfer Tier 3 data from EU to India?")
    d = r.data.get("export_decision") or {}
    step(mode, "C Export", "Karthik (DE)", "Can I transfer Tier 3 data from EU to India?", r,
         d.get("status") == "APPROVAL_REQUIRED" and d.get("approver_name") == "Ananya Rao"
         and d.get("approval_sla_hours") == 48 and d.get("policy_id") == "POL-EXP-09"
         and any("tokenisation" in c for c in d.get("required_controls", []))
         and d.get("transfer_executed") is False and "NOT currently authorised" in r.message)
    act = (r.data.get("available_actions") or [{}])[0]
    sub = de.submit_export_approval(act.get("decision_id", ""), act.get("parameters", {}), True)
    req = (sub.data or {}).get("approval_request") or {}
    step(mode, "C Export", "Karthik (DE)", "[Request approval] (acknowledge controls)", sub,
         req.get("state") == "PENDING" and sub.data.get("transfer_executed") is False, "explicit action",
         state_change=True)
    dec = co.decide_export_approval(req.get("request_id", ""), True)
    step(mode, "C Export", "Ananya Rao (CO)", "[Approve] the pending request", dec,
         dec.status is ResponseStatus.SUCCESS and dec.data.get("transfer_executed") is False,
         "simulated approval only; nothing is transferred", state_change=True)
    r = de.ask("Is moving Tier 3 data from EU to US allowed?")
    step(mode, "C Export (optional)", "Karthik (DE)", "Is moving Tier 3 data from EU to US allowed?", r,
         (r.data.get("export_decision") or {}).get("status") == "BLOCKED" and "POL-EXP-11" in _ids(r))

    # Scene D: Sprint Pulse (Tech Lead: full sprint view)
    r = tl.ask("How is the current sprint progressing?")
    sp = r.data.get("sprint_pulse", {})
    m = sp.get("metrics") or {}
    step(mode, "D Sprint", "Vikram Menon (TL)", "How is the current sprint progressing?", r,
         sp.get("access", {}).get("items") == "FULL" and m.get("total_items") == 17
         and m.get("item_completion_pct") == 23.5 and (m.get("points") or {}).get("point_completion_pct") == 10.5
         and sp.get("data_source", {}).get("mode") == "mock" and "#4015" in r.message and "#4018" in r.message,
         "17 items, 23.5 % items, 10.5 % points; still blocked after the simulated approval above")
    r = tl.ask("Why is ADO #4018 blocked?")
    step(mode, "D Sprint", "Vikram Menon (TL)", "Why is ADO #4018 blocked?", r,
         "WI-4018" in _ids(r) and "POL-EXP-09" in _ids(r) and "blocked by #4015" in r.message
         and "does not unblock" in r.message)
    r = tl.ask("What dependencies exist between Data Engineering and Data Science?")
    step(mode, "D Sprint", "Vikram Menon (TL)", "What dependencies exist between Data Engineering and Data Science?",
         r, {"WI-4015", "WI-4018"} <= set(_ids(r)))
    r = tl.ask("What should the Data Engineering team resolve first?")
    step(mode, "D Sprint", "Vikram Menon (TL)", "What should the Data Engineering team resolve first?", r,
         sp is not None and r.data.get("sprint_pulse", {}).get("answer_type") == "RESOLVE_FIRST"
         and r.message.find("#4015") < r.message.find("#4012"))

    # Scene E: Handover
    r = de.ask("Prepare me for my first KT session")
    step(mode, "E Handover", "Karthik (DE)", "Prepare me for my first KT session", r,
         r.data.get("handover", {}).get("kind") == "KT_PREP" and any(i.startswith("TR-PHX-KT-") for i in _ids(r)))
    r = de.ask("What technical gotchas should I know?")
    step(mode, "E Handover", "Karthik (DE)", "What technical gotchas should I know?", r,
         r.data.get("handover", {}).get("kind") == "GOTCHAS" and r.citations)
    r = de.ask("Generate my Day-1 checklist")
    step(mode, "E Handover", "Karthik (DE)", "Generate my Day-1 checklist", r,
         r.status is ResponseStatus.SUCCESS and "onboarding" in r.data)
    r = de.ask("Give me a readiness quiz")
    quiz = r.data.get("quiz") or {}
    qs = quiz.get("questions") or []
    no_answers = "correct" not in json.dumps(quiz).lower() and "answer_key" not in json.dumps(quiz).lower()
    step(mode, "E Handover", "Karthik (DE)", "Give me a readiness quiz", r,
         len(qs) == 3 and no_answers, "3 questions; no answers before submission")
    if qs:
        sub = de.submit_quiz(quiz["quiz_id"], {q["question_id"]: q["choices"][0]["key"] for q in qs}, confirm=True)
        step(mode, "E Handover", "Karthik (DE)", "[Submit answers]", sub, sub.status is ResponseStatus.SUCCESS,
             "explanations with sources after submission", state_change=True)

    # Scene F: self-healing knowledge loop
    r = de.ask(GAP)
    cat = (r.data.get("knowledge_gap") or {}).get("category")
    expected = {"hybrid": "POSSIBLE_GAP", "semantic": "POSSIBLE_GAP", "bm25": "KNOWLEDGE_GAP"}[mode]
    step(mode, "F Knowledge loop", "Karthik (DE)", "1. " + GAP, r,
         cat == expected and "KB-PHX-014" not in _ids(r)
         and (r.data["knowledge_gap"].get("expert") or {}).get("name") == "Vikram Menon",
         f"{cat}; routed to Vikram Menon (RACI Accountable)")
    sub = de.submit_knowledge_gap(GAP, confirm=True)
    kreq = (sub.data or {}).get("knowledge_gap_request") or {}
    step(mode, "F Knowledge loop", "Karthik (DE)", "3. [Submit knowledge gap] (confirm)", sub,
         sub.data.get("outcome") == "SUBMITTED" and kreq.get("state") == "AWAITING_EXPERT", state_change=True)
    rsp = tl.respond_to_knowledge_gap(kreq.get("request_id", ""), confirm=True)
    preq = (rsp.data or {}).get("knowledge_gap_request") or {}
    step(mode, "F Knowledge loop", "Vikram Menon (TL)", "5. [Release simulated expert response]", rsp,
         rsp.data.get("outcome") == "RESPONSE_RECORDED" and preq.get("state") == "PENDING_REVIEW",
         "synthetic fixture; no Teams", state_change=True)
    r = de.ask(GAP)
    step(mode, "F Knowledge loop", "Karthik (DE)", "6. (ask again while pending)", r,
         "KB-PHX-014" not in _ids(r) and "phx_rekey_backfill" not in r.message, "pending answer stays hidden")
    rev = tl.review_knowledge_gap(kreq.get("request_id", ""), approve=True,
                                  content_hash=(preq.get("proposal") or {}).get("content_hash", ""),
                                  confirmed_role_ids=["ROLE-DE", "ROLE-PA", "ROLE-TL"], confirm=True)
    step(mode, "F Knowledge loop", "Vikram Menon (TL)", "7. [Approve] restricted entry (DE, PA, TL)", rev,
         rev.data.get("outcome") == "APPROVED", "simulated single-approver MVP exception", state_change=True)
    r = de.ask(GAP)
    step(mode, "F Knowledge loop", "Karthik (DE)", "9-10. " + GAP, r,
         r.status is ResponseStatus.SUCCESS and _ids(r)[:1] == ["KB-PHX-014"], "cites KB-PHX-014 first")
    r = fsd.ask(GAP)
    o = fsd.open_citation("KB-PHX-014")
    step(mode, "F Knowledge loop", "Tom Whitaker (FSD)", "11. same question + open KB-PHX-014", o,
         "KB-PHX-014" not in _ids(r) and o.status is ResponseStatus.ACCESS_DENIED, "not retrievable, not openable")

    # Isolation spot checks
    r = de.ask("/pulse_project_2")
    step(mode, "Isolation", "Karthik (DE)", "/pulse_project_2", r, r.status is ResponseStatus.ACCESS_DENIED)
    fl = session(sk, "PER-PHX-FL", mode)
    r = fl.ask("How is the current sprint progressing?")
    blob = json.dumps(r.data, default=str)
    step(mode, "Isolation", "Helen Brooks (FL)", "How is the current sprint progressing?", r,
         "Tokenise EU PII" not in blob and "Priya" not in blob, "aggregate only: no titles or names")


def measure(variant: str) -> dict:
    """Wall-clock timings of demo-critical operations on this machine. Run in a FRESH process before any scene,
    because the embedding cache is process-wide. ``cold``: the first hybrid question pays for embedding the
    caller's authorised corpus. ``warmup``: the recommended explicit warm-up (Settings > Prepare semantic index)
    happens first, so the first question is fast."""
    out = {"variant": variant}
    t = time.perf_counter()
    sk = new_skill()
    out["backend_start_s"] = round(time.perf_counter() - t, 2)
    de = session(sk, "PER-PHX-DE", "bm25")
    t = time.perf_counter()
    de.ask("Who approves production deployments?")
    out["first_offline_response_ms"] = round((time.perf_counter() - t) * 1000)
    if probe_encoder().available:
        h = session(sk, "PER-PHX-DE", "hybrid")
        if variant == "warmup":
            t = time.perf_counter()
            h.prepare_retrieval()
            out["explicit_warmup_s"] = round(time.perf_counter() - t, 2)
        t = time.perf_counter()
        h.ask("What is the process for deploying to production?")
        out["first_hybrid_query_s"] = round(time.perf_counter() - t, 2)
        ts = []
        for _ in range(5):
            t = time.perf_counter()
            h.ask("What happens when a deployment fails?")
            ts.append(time.perf_counter() - t)
        out["warm_hybrid_median_ms"] = round(statistics.median(ts) * 1000)
    tl = session(sk, "PER-PHX-TL", "bm25")
    ts = []
    for _ in range(5):
        t = time.perf_counter()
        tl.ask("How is the current sprint progressing?")
        ts.append(time.perf_counter() - t)
    out["sprint_overview_median_ms"] = round(statistics.median(ts) * 1000)
    t = time.perf_counter()
    de.ask("I am new to this project. Where should I start?")
    out["handover_package_ms"] = round((time.perf_counter() - t) * 1000)
    sub = de.submit_knowledge_gap(GAP, confirm=True)
    rid = sub.data["knowledge_gap_request"]["request_id"]
    rsp = tl.respond_to_knowledge_gap(rid, confirm=True)
    h = rsp.data["knowledge_gap_request"]["proposal"]["content_hash"]
    t = time.perf_counter()
    tl.review_knowledge_gap(rid, approve=True, content_hash=h, confirmed_role_ids=["ROLE-DE", "ROLE-PA", "ROLE-TL"],
                            confirm=True)
    out["kb_publication_ms"] = round((time.perf_counter() - t) * 1000)
    hyb = session(sk, "PER-PHX-DE", "hybrid" if probe_encoder().available else "bm25")
    t = time.perf_counter()
    r = hyb.ask(GAP)
    out["retrieval_after_publication_ms"] = round((time.perf_counter() - t) * 1000)
    out["retrieval_after_publication_cites_kb"] = _ids(r)[:1] == ["KB-PHX-014"]
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--measure", choices=("cold", "warmup"), help="time demo operations (fresh process)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    before = sorted(p.name for p in RUNTIME.iterdir()) if RUNTIME.is_dir() else []
    modes = (["hybrid"] if probe_encoder().available else []) + ["bm25"]
    timings = measure(args.measure) if args.measure else {}      # first: the embedding cache is process-wide
    for mode in modes:
        run_mode(mode)
    after = sorted(p.name for p in RUNTIME.iterdir()) if RUNTIME.is_dir() else []
    runtime_untouched = before == after
    ok = all(r["ok"] for r in RESULTS) and not ATTEMPTS and runtime_untouched
    if args.json:
        print(json.dumps({"ok": ok, "modes": modes, "results": RESULTS, "timings": timings,
                          "network_attempts": len(ATTEMPTS), "runtime_untouched": runtime_untouched}, indent=2))
        return 0 if ok else 1
    for r in RESULTS:
        flag = "PASS" if r["ok"] else "FAIL"
        mark = " [state]" if r["state_change"] else ""
        print(f"{flag}  {r['mode']:6} {r['scene']:19} {r['persona']:19} {r['status']:22} {r['prompt'][:64]}{mark}")
    if not probe_encoder().available:
        print("note: embedding model absent, so only BM25 was verified (hybrid falls back to BM25 with a reason)")
    for k, v in timings.items():
        print(f"timing  {k}: {v}")
    passed = sum(r["ok"] for r in RESULTS)
    print(f"\n{passed}/{len(RESULTS)} steps passed; network connection attempts: {len(ATTEMPTS)}; "
          f"data/runtime unchanged: {runtime_untouched}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
