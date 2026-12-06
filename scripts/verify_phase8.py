#!/usr/bin/env python3
"""Phase 8D verification matrix, run with the network BLOCKED (no external call can succeed).

Usage (repository root, venv active):

    python scripts/verify_phase8.py

Every socket connection attempt is intercepted and counted; the script fails if any is attempted. Cloud LLM
and live Azure DevOps rows use in-process fake transports that imitate the documented REST responses. No API
key, PAT, model download or paid service is used. Runtime records go to a throwaway temporary directory.

Rows: offline + BM25; offline + semantic/hybrid (local model, or a reported BM25 fallback without it);
mocked LLM (grounded); mocked LLM failures with fallback; mock ADO; live ADO over mocked HTTP; live ADO
unavailable; the flagship knowledge-gap workflow with a mocked LLM (no pending answer in any prompt,
KB-PHX-014 stays restricted); an export approval never unblocks a work item.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

# --------------------------------------------------------------------------- #
# Network block: every connection attempt raises and is counted.
# --------------------------------------------------------------------------- #
ATTEMPTS: list[str] = []


def _blocked(*args, **kwargs):
    ATTEMPTS.append(repr(args[:2]))
    raise OSError("network blocked by verify_phase8")


socket.socket.connect = _blocked                 # type: ignore[assignment]
socket.create_connection = _blocked              # type: ignore[assignment]

from projectpulse.core.contracts import PulseRequest, RequestContext, ResponseStatus  # noqa: E402
from projectpulse.integrations.ado.live import (LiveADOClient, UnavailableADOClient,  # noqa: E402
                                                load_live_settings)
from projectpulse.llm.providers import build_adapter  # noqa: E402
from projectpulse.llm.settings import LLMSettings  # noqa: E402
from projectpulse.llm.synthesis import GroundedSynthesizer  # noqa: E402
from projectpulse.llm.transport import HttpResponse, TransportError  # noqa: E402

PLACEHOLDER = "placeholder-not-a-credential"
FINGERPRINTS = ("dual-token window", "phx_rekey_backfill", "token_version")
GAP_QUESTION = ("After the quarterly tokenisation salt rotation, how do we keep historical customer tokens in the "
                "churn feature store joinable with newly tokenised records?")
ROWS: list[tuple[str, bool, str]] = []


def ctx(persona="PER-PHX-DE", project="PRJ-PHX", rid="r-1"):
    return RequestContext("s-verify", rid, persona, project)


def skill(tmp: Path, **kw):
    from projectpulse.skill import PulseSkill
    rt = tmp / f"rt-{len(ROWS)}-{os.urandom(3).hex()}"
    rt.mkdir()
    os.environ["PULSE_RUNTIME_DIR"] = str(rt)
    return PulseSkill(approvals_path=rt / "export_approvals.json", **kw)


def row(name: str, ok: bool, detail: str) -> None:
    ROWS.append((name, bool(ok), detail))


class FakeLLM:
    """Imitates an OpenAI-style chat completions response; records every request body."""

    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.bodies = answer, error, []

    def request(self, method, url, headers, body, timeout):
        self.bodies.append(body.decode())
        if self.error:
            raise self.error
        content = json.dumps({"answer": self.answer, "citations": []})
        return HttpResponse(200, {}, json.dumps({"choices": [{"message": {"content": content},
                                                              "finish_reason": "stop"}]}).encode())


def synth(fake):
    s = LLMSettings(provider="openai", enabled=True, model="example-model", api_key=PLACEHOLDER)
    return GroundedSynthesizer(s, build_adapter(s, fake, sleep=lambda _: None))


class FakeADO:
    """Imitates ADO REST 7.1 iterations, WIQL and work-item responses for one synthetic project."""

    def __init__(self, fail=None):
        self.fail, self.calls = fail, []

    def request(self, method, url, headers, body, timeout):
        self.calls.append((method, url))
        if self.fail:
            return self.fail
        p, q = urlsplit(url), parse_qs(urlsplit(url).query)
        it = {"id": "itr-2", "name": "Sprint 2", "path": "Example Phoenix\\Sprint 2",
              "attributes": {"startDate": "2026-12-01T00:00:00Z", "finishDate": "2026-12-14T00:00:00Z",
                             "timeFrame": "current"}}
        if p.path.endswith("/iterations"):
            return HttpResponse(200, {}, json.dumps({"count": 1, "value": [it]}).encode())
        if p.path.endswith("/wiql"):
            return HttpResponse(200, {}, json.dumps({"workItems": [{"id": 1}, {"id": 2}]}).encode())
        ids = [int(x) for x in q["ids"][0].split(",")]
        items = {1: ("User Story", "Active", 3, []), 2: ("Task", "Blocked", 2,
                                                         [{"rel": "System.LinkTypes.Dependency-Reverse",
                                                           "url": "https://dev.azure.com/x/_apis/wit/workItems/1"}])}
        value = [{"id": i, "rev": 1, "relations": items[i][3],
                  "fields": {"System.WorkItemType": items[i][0], "System.State": items[i][1],
                             "System.Title": f"Example item {i}", "System.TeamProject": "Example Phoenix",
                             "System.IterationPath": "Example Phoenix\\Sprint 2",
                             "Microsoft.VSTS.Scheduling.StoryPoints": items[i][2]}} for i in ids if i in items]
        return HttpResponse(200, {}, json.dumps({"value": value}).encode())


ADO_ENV = {"PULSE_ADO_MODE": "live", "PULSE_ADO_ORG": "example-org", "PULSE_ADO_PAT": PLACEHOLDER,
           "PULSE_ADO_PROJECT_MAP": json.dumps({"PRJ-PHX": {"project": "Example Phoenix", "team": "Example Team"}}),
           "PULSE_ADO_SANDBOX_CONFIRMATION": "synthetic-or-non-sensitive-sandbox"}

NAV_Q = "Who approves production deployments?"
EXPORT_Q = "Can I transfer Tier 4 data from EU to India?"
SPRINT_Q = "How is the current sprint progressing?"


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="pulse-phase8-"))

    # 1. Offline + BM25 across the four capabilities.
    sk = skill(tmp)
    res = [sk.handle(PulseRequest(q, retrieval_mode="bm25"), ctx())
           for q in (NAV_Q, EXPORT_Q, SPRINT_Q, "What is the export approval SLA?")]
    hand = sk.handover_package(ctx())
    modes = {r.generation["mode"] for r in res + [hand] if r.generation}
    row("offline + BM25 (four capabilities)",
        all(r.status is ResponseStatus.SUCCESS for r in res[:3]) and hand.status is ResponseStatus.SUCCESS
        and modes == {"OFFLINE"} and res[1].data["export_decision"]["status"] == "BLOCKED",
        f"generation modes {sorted(modes)}; export BLOCKED; handover OK")

    # 2. Offline + semantic / hybrid (local model only).
    r = sk.handle(PulseRequest("How do we handle personal data before sharing it abroad?",
                               retrieval_mode="hybrid"), ctx())
    info = r.data.get("retrieval") or {}
    status = sk.retrieval_status()
    if status["semantic_available"]:
        row("offline + hybrid (local ONNX model)", info.get("mode_used") == "hybrid",
            f"mode_used={info.get('mode_used')}")
    else:
        row("offline + hybrid without the model (BM25 fallback)",
            info.get("mode_used") == "bm25" and info.get("fallback"),
            f"mode_used=bm25, reason={info.get('fallback_reason')}")

    # 3. Mocked LLM: grounded wording, deterministic fields unchanged.
    fake = FakeLLM("Vikram Menon, the Tech Lead, approves production deployments with a 24-hour SLA "
                   "under SOP-REL-04.")
    llm = skill(tmp, provider=synth(fake))
    a, b = llm.handle(PulseRequest(NAV_Q, retrieval_mode="bm25"), ctx()), res[0]
    row("mocked LLM: grounded synthesis",
        a.generation["mode"] == "LLM_GROUNDED" and a.status is b.status and a.citations == b.citations
        and a.data["navigator"] == b.data["navigator"] and PLACEHOLDER not in "".join(fake.bodies),
        "LLM_GROUNDED; status, citations and RACI card identical to offline; key only in the header")

    # 4. Mocked LLM failures: validation and transport.
    bad = skill(tmp, provider=synth(FakeLLM("Good news: this transfer is allowed.")))
    r = bad.handle(PulseRequest(EXPORT_Q, retrieval_mode="bm25"), ctx())
    down = skill(tmp, provider=synth(FakeLLM(error=TransportError("TIMEOUT"))))
    t = down.handle(PulseRequest(NAV_Q, retrieval_mode="bm25"), ctx())
    row("mocked LLM failure -> offline fallback",
        r.data["export_decision"]["status"] == "BLOCKED"
        and r.generation["fallback_reason"] == "VALIDATION_CONTRADICTS_DECISION"
        and t.generation["fallback_reason"] == "TIMEOUT" and t.message == b.message,
        "BLOCKED->ALLOWED rewrite rejected; timeout gives the identical offline answer")

    # 5. Mock ADO.
    src = res[2].data["sprint_pulse"]["data_source"]
    row("mock ADO (default)", src["mode"] == "mock" and "not live" in src["label"],
        f"label: {src['label']}")

    # 6. Live ADO over mocked HTTP.
    from projectpulse.data.repository import KnowledgeRepository
    repo = KnowledgeRepository.load(ROOT / "data")
    ado = FakeADO()
    live = skill(tmp, ado_client=LiveADOClient(load_live_settings(ADO_ENV, repo), repo, ado))
    r = live.handle(PulseRequest(SPRINT_Q, retrieval_mode="bm25"), ctx())
    sp = r.data["sprint_pulse"]
    blob = json.dumps(r.data, default=str)
    row("live ADO over mocked HTTP",
        sp["data_source"]["mode"] == "live" and sp["metrics"]["total_items"] == 2 and "4015" not in blob
        and all(m == "GET" or u.split("?")[0].endswith("/wiql") for m, u in ado.calls),
        f"{len(ado.calls)} mocked requests; live label; no synthetic items mixed in")

    # 7. Live ADO unavailable: reported, never replaced by mock data.
    off = skill(tmp, ado_client=LiveADOClient(load_live_settings(ADO_ENV, repo), repo,
                                              FakeADO(HttpResponse(401, {}, b""))))
    r = off.handle(PulseRequest(SPRINT_Q, retrieval_mode="bm25"), ctx())
    un = skill(tmp, ado_client=UnavailableADOClient("NOT_CONFIGURED"))
    u = un.handle(PulseRequest(SPRINT_Q, retrieval_mode="bm25"), ctx())
    row("live ADO unavailable (auth failure / not configured)",
        r.error_code == u.error_code == "ADO_UNAVAILABLE" and "4015" not in r.message + u.message,
        "explicit error; no mock substitution")

    # 8. Flagship knowledge-gap workflow with a mocked LLM.
    fake = FakeLLM("Summary of the authorised material.")
    fl = skill(tmp, provider=synth(fake))
    gap = fl.handle(PulseRequest(GAP_QUESTION, retrieval_mode="bm25"), ctx())
    sub = fl.submit_knowledge_gap(ctx(), GAP_QUESTION, confirm=True)
    rid = sub.data["knowledge_gap_request"]["request_id"]
    rsp = fl.respond_to_knowledge_gap(ctx("PER-PHX-TL"), rid, confirm=True)
    h = rsp.data["knowledge_gap_request"]["proposal"]["content_hash"]
    for p in ("PER-PHX-DE", "PER-PHX-FSD", "PER-PHX-TL"):
        fl.handle(PulseRequest(GAP_QUESTION, retrieval_mode="bm25"), ctx(p))
    pending_leak = any(f in body for body in fake.bodies for f in FINGERPRINTS)
    fl.review_knowledge_gap(ctx("PER-PHX-TL"), rid, approve=True, content_hash=h,
                            confirmed_role_ids=["ROLE-DE", "ROLE-PA", "ROLE-TL"], confirm=True)
    fake.bodies.clear()
    fsd = fl.handle(PulseRequest(GAP_QUESTION, retrieval_mode="bm25"), ctx("PER-PHX-FSD"))
    fsd_leak = any(f in body for body in fake.bodies for f in FINGERPRINTS) or \
        any(c.record_id == "KB-PHX-014" for c in fsd.citations)
    de = fl.handle(PulseRequest(GAP_QUESTION, retrieval_mode="bm25"), ctx())
    row("flagship gap workflow + mocked LLM",
        (gap.data.get("knowledge_gap") or {}).get("category") == "KNOWLEDGE_GAP" and not pending_leak
        and not fsd_leak and any(c.record_id == "KB-PHX-014" for c in de.citations),
        "gap detected; pending answer never in a prompt; KB-PHX-014 cited for DE only")

    # 9. Export approval never unblocks a work item.
    ex = skill(tmp)
    before = ex.handle(PulseRequest(SPRINT_Q, retrieval_mode="bm25"), ctx())
    chk = ex.handle(PulseRequest("Can I transfer Tier 3 data from EU to India?", retrieval_mode="bm25"), ctx())
    act = chk.data["available_actions"][0]
    s = ex.submit_export_approval(ctx(), act["decision_id"], act["parameters"], True)
    ex.decide_export_approval(ctx("PER-PHX-CO"), s.data["approval_request"]["request_id"], True)
    after = ex.handle(PulseRequest(SPRINT_Q, retrieval_mode="bm25"), ctx())
    row("export approval does not unblock ADO items",
        after.data["sprint_pulse"]["metrics"] == before.data["sprint_pulse"]["metrics"],
        f"blocked items before/after: {before.data['sprint_pulse']['metrics']['blocked_items']}/"
        f"{after.data['sprint_pulse']['metrics']['blocked_items']}")

    width = max(len(n) for n, _, _ in ROWS)
    for name, ok, detail in ROWS:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}  {detail}")
    print(f"\nNetwork connection attempts: {len(ATTEMPTS)} (all blocked)")
    return 0 if all(ok for _, ok, _ in ROWS) and not ATTEMPTS else 1


if __name__ == "__main__":
    sys.exit(main())
