#!/usr/bin/env python3
"""Evidence-rule evaluation: approved v1 vs Phase 8 v2, on every retrieval mode and dataset (Phase 8A).

Retrieval is run ONCE per question and mode (the same authorised corpus, top 5); both rules then judge the
same hits, so differences come only from the evidence rule. Nothing is tuned here: thresholds are the
constants in ``core/evidence.py``.

Retrieval metrics (identical for both rules; answerable questions):
  Hit@5, MRR, P@5          relevant record in the top 5 / reciprocal rank / relevant share of the top 5
Evidence metrics (per rule):
  supported Hit@5          a relevant record is among the hits the rule accepts as answering
  wrong-support rate       answerable question, the rule accepts hits, none of them relevant
  false abstention         answerable question, the rule accepts nothing
  appropriate abstention   question that should NOT be answered (unanswerable, unsupported, out-of-domain,
                           ambiguous), the rule accepts nothing
  outcome accuracy         answer-or-abstain correct (answerable: a relevant hit accepted; otherwise: abstained)
  verdict accuracy (v2)    the v2 verdict equals the labelled expectation (Phase 8 set only; NO_EVIDENCE also
                           accepts RELATED_INSUFFICIENT, which is still an abstention)
  leaks                    forbidden records returned by retrieval (must be 0; independent of the rule)
Latency: warm per-query search time after every corpus is embedded; cold first semantic query per project on a
fresh cache (model load excluded), as in scripts/evaluate_retrieval.py.

Usage (repository root, venv active):
    python scripts/evaluate_evidence.py                  # all datasets, markdown tables
    python scripts/evaluate_evidence.py --json
    python scripts/evaluate_evidence.py --detail phase8 --mode hybrid
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from evaluate_retrieval import DATASETS, K, build, cold_starts, load_questions  # noqa: E402
from projectpulse.core.embeddings import load_encoder  # noqa: E402
from projectpulse.core.evidence import Verdict, assess_result  # noqa: E402
from projectpulse.core.retrieval import RETRIEVAL_MODES, RetrievalConfig  # noqa: E402

RULES = ("v1", "v2")
ORDER = ("original", "heldout", "probe", "phase8")


def _expect(q: dict) -> str:
    if q.get("expect"):
        return q["expect"]
    return "NO_EVIDENCE" if q["expect_no_answer"] else "ANSWERS"


def evaluate(service, resolver, questions: list[dict], mode: str) -> list[dict]:
    rows = []
    for q in questions:
        ident = resolver.resolve(q["persona_id"])
        t0 = time.perf_counter()
        res = service.search(ident, q["project_id"], q["question"], top_k=K, mode=mode)
        ms = (time.perf_counter() - t0) * 1000
        ids = [h.citation.record_id for h in res.hits]
        rel = set(q["relevant"])
        first = next((i for i, r in enumerate(ids, 1) if r in rel), None)
        row = {"id": q["id"], "category": q["category"], "expect": _expect(q), "ids": ids, "ms": ms,
               "mode_used": res.mode_used, "answerable": bool(rel) and _expect(q) == "ANSWERS",
               "hit": first is not None, "rr": 1 / first if first else 0.0,
               "precision": len(rel & set(ids)) / K if rel else None,
               "leaks": sorted(set(q["forbidden"]) & set(ids)), "rules": {}}
        for rule in RULES:
            g = assess_result(res, q["question"], rule=rule)
            supported = [h.citation.record_id for h in g.supported]
            row["rules"][rule] = {"supported": supported, "verdict": g.verdict,
                                  "related": [h.citation.record_id for h in g.related],
                                  "relevant_supported": bool(rel & set(supported)),
                                  "domain_relevance": g.domain_relevance}
        rows.append(row)
    return rows


def summarise(rows: list[dict], mode: str) -> dict:
    ans = [r for r in rows if r["answerable"]]
    neg = [r for r in rows if r["expect"] in ("NO_EVIDENCE", "OUT_OF_DOMAIN", "AMBIGUOUS")]
    lat = sorted(r["ms"] for r in rows)
    out = {"mode": mode, "mode_used": sorted({r["mode_used"] for r in rows}), "questions": len(rows),
           "answerable": len(ans), "should_abstain": len(neg),
           "hit@5": statistics.mean(r["hit"] for r in ans) if ans else None,
           "mrr": statistics.mean(r["rr"] for r in ans) if ans else None,
           "p@5": statistics.mean(r["precision"] for r in ans) if ans else None,
           "leaks": sum(len(r["leaks"]) for r in rows),
           "latency_ms_mean": statistics.mean(lat), "latency_ms_p95": lat[max(0, int(round(0.95 * len(lat))) - 1)],
           "rules": {}}
    for rule in RULES:
        rs = [r["rules"][rule] for r in rows]
        a = [r["rules"][rule] for r in ans]
        n = [r["rules"][rule] for r in neg]
        scored = [r for r in rows if r["expect"] != "ANY"]
        correct = [(r["rules"][rule]["relevant_supported"] if r["answerable"] else not r["rules"][rule]["supported"])
                   for r in scored]
        m = {"supported_hit@5": statistics.mean(x["relevant_supported"] for x in a) if a else None,
             "wrong_support": statistics.mean(bool(x["supported"]) and not x["relevant_supported"] for x in a)
             if a else None,
             "false_abstention": statistics.mean(not x["supported"] for x in a) if a else None,
             "appropriate_abstention": statistics.mean(not x["supported"] for x in n) if n else None,
             "outcome_accuracy": statistics.mean(correct) if correct else None}
        labelled = [r for r in rows if r["expect"] in ("ANSWERS", "NO_EVIDENCE", "OUT_OF_DOMAIN", "AMBIGUOUS")
                    and "expect" in r and r["category"] != "restricted"]
        if rule == "v2" and any(r["expect"] in ("OUT_OF_DOMAIN", "AMBIGUOUS") for r in rows):
            ok = []
            for r in labelled:
                v = r["rules"]["v2"]
                if r["expect"] == "ANSWERS":
                    ok.append(v["verdict"] == Verdict.ANSWERS and v["relevant_supported"])
                elif r["expect"] == "NO_EVIDENCE":
                    ok.append(v["verdict"] in (Verdict.NO_EVIDENCE, Verdict.RELATED_INSUFFICIENT))
                else:
                    ok.append(v["verdict"] == r["expect"])
            m["verdict_accuracy"] = statistics.mean(ok) if ok else None
        m["verdicts"] = {v: sum(x["verdict"] == v for x in rs) for v in sorted({x["verdict"] for x in rs})}
        out["rules"][rule] = m
    return out


def run(datasets=ORDER, measure_cold=True) -> dict:
    t0 = time.perf_counter()
    encoder, status = load_encoder()
    load_ms = (time.perf_counter() - t0) * 1000
    cfg = RetrievalConfig()
    _, service, resolver = build(cfg, encoder)
    report = {"meta": {"encoder_available": encoder is not None, "encoder_reason": status.reason,
                       "model_load_ms": load_ms, "k": K}, "datasets": {}}
    if encoder is not None and measure_cold:
        report["meta"]["cold_start"] = cold_starts(cfg, encoder, load_questions(DATASETS["original"]))
    for name in datasets:
        questions = load_questions(DATASETS[name])
        if encoder is not None:
            for q in questions:                      # warm-up, excluded from latency
                service.search(resolver.resolve(q["persona_id"]), q["project_id"], "warm up", mode="semantic")
        modes = [m for m in RETRIEVAL_MODES if m == "bm25" or encoder is not None]
        report["datasets"][name] = {m: {"rows": evaluate(service, resolver, questions, m)} for m in modes}
        for m in modes:
            report["datasets"][name][m]["summary"] = summarise(report["datasets"][name][m]["rows"], m)
    return report


def _f(x, pct=False):
    if x is None:
        return "-"
    return f"{x:.2f}" if not pct else f"{x:.0%}"


def table(report: dict) -> str:
    lines = []
    meta = report["meta"]
    lines.append(f"Encoder available: {meta['encoder_available']}"
                 + (f" ({meta['encoder_reason']})" if meta["encoder_reason"] else "")
                 + f" · model load {meta['model_load_ms']:.0f} ms (excluded)")
    for pid, c in (meta.get("cold_start") or {}).items():
        lines.append(f"Cold first semantic query, empty cache, {pid} ({c['units']} authorised units): {c['ms']:.0f} ms")
    for name, modes in report["datasets"].items():
        any_s = next(iter(modes.values()))["summary"]
        lines += ["", f"### {name} ({any_s['questions']} questions; {any_s['answerable']} answerable; "
                      f"{any_s['should_abstain']} should abstain)", "",
                  "| Mode | Rule | Hit@5 | MRR | P@5 | Supported Hit@5 | Wrong support | False abstention | "
                  "Appropriate abstention | Outcome accuracy | Verdict accuracy | Leaks | Warm mean / p95 ms |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for mode, d in modes.items():
            s = d["summary"]
            for rule in RULES:
                m = s["rules"][rule]
                lines.append(f"| {mode} | {rule} | {_f(s['hit@5'])} | {_f(s['mrr'])} | {_f(s['p@5'])} | "
                             f"{_f(m['supported_hit@5'])} | {_f(m['wrong_support'])} | {_f(m['false_abstention'])} | "
                             f"{_f(m['appropriate_abstention'])} | {_f(m['outcome_accuracy'])} | "
                             f"{_f(m.get('verdict_accuracy'))} | {s['leaks']} | "
                             f"{s['latency_ms_mean']:.0f} / {s['latency_ms_p95']:.0f} |")
    return "\n".join(lines)


def detail(report: dict, dataset: str, mode: str) -> str:
    out = []
    for r in report["datasets"][dataset][mode]["rows"]:
        v1, v2 = r["rules"]["v1"], r["rules"]["v2"]
        out.append(f"{r['id']:10} {r['expect']:13} hit={'Y' if r['hit'] else '-'} "
                   f"v1={'ANS' if v1['supported'] else 'abst'}{'*' if v1['relevant_supported'] else ''} "
                   f"v2={v2['verdict']}{'*' if v2['relevant_supported'] else ''} "
                   f"rel={v2['domain_relevance']} top={r['ids'][:3]}" + (f" LEAK {r['leaks']}" if r["leaks"] else ""))
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Compare evidence rules v1 and v2 (synthetic data).")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--dataset", choices=ORDER + ("all",), default="all")
    ap.add_argument("--detail", choices=ORDER)
    ap.add_argument("--mode", choices=RETRIEVAL_MODES, default="hybrid")
    ap.add_argument("--no-cold", action="store_true")
    args = ap.parse_args()
    names = ORDER if args.dataset == "all" else (args.dataset,)
    if args.detail:
        names = (args.detail,)
    report = run(names, measure_cold=not (args.no_cold or args.detail))
    if args.detail:
        mode = args.mode if args.mode in report["datasets"][args.detail] else "bm25"
        print(detail(report, args.detail, mode))
    elif args.json:
        for d in report["datasets"].values():
            for m in d.values():
                m.pop("rows")
        print(json.dumps(report, indent=2))
    else:
        print(table(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
