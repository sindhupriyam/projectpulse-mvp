#!/usr/bin/env python3
"""Deterministic retrieval evaluation: BM25 vs semantic vs hybrid (Phase 4).

Runs every question in ``eval/retrieval_questions.json`` through the real
``RetrievalService`` (same authorised corpus, same personas, top 5) and
reports measured metrics. Nothing is assumed: modes that cannot run (no local
embedding model) are reported as unavailable.

Metrics (answerable questions, i.e. with relevant records):
  Hit@5     a relevant record appears in the top 5
  Recall@5  share of the listed relevant records found in the top 5
  P@5       relevant records in the top 5 / 5
  MRR       1 / rank of the first relevant record (0 if none)
Unanswerable questions:
  raw abstention    retrieval returned no hits at all
  gated abstention  no hit passed the shared evidence gate (core/evidence.py),
                    i.e. what the general path and the Navigator would do
Answerable questions also report gated Hit@5 (a relevant hit that passes the
gate) and the false-abstention rate (no hit passed the gate).
Restricted questions: leaks = forbidden records returned (must be 0).
Mode check: every row records the mode actually used; any mismatch with the
requested mode is reported (never silently counted as semantic).
Latency methodology (Phase 5):
  * warm  per-query latency AFTER every corpus in the set has been embedded;
          warm-up time is excluded. BM25 has no cache.
  * cold  first semantic query against an EMPTY cache, measured per project
          on a fresh cache (corpus embedding + query). Model load time is
          reported separately and excluded from both.

Datasets: ``--dataset original`` (eval/retrieval_questions.json, Phase 4,
unchanged), ``--dataset heldout`` (eval/heldout_questions.json, written in
Phase 5 before measuring, never used for tuning) or ``both``.

Usage (from the repository root, venv active):
    python scripts/evaluate_retrieval.py                 # table
    python scripts/evaluate_retrieval.py --json          # machine-readable
    python scripts/evaluate_retrieval.py --sweep         # semantic threshold sweep
    python scripts/evaluate_retrieval.py --detail hybrid # per-question ranks for one mode
    python scripts/evaluate_retrieval.py --dataset heldout
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectpulse.core.access_control import AccessControlService  # noqa: E402
from projectpulse.core.embeddings import CachedEncoder, load_encoder  # noqa: E402
from projectpulse.core.evidence import assess  # noqa: E402
from projectpulse.core.identity import IdentityResolver  # noqa: E402
from projectpulse.core.retrieval import RETRIEVAL_MODES, RetrievalConfig, RetrievalService  # noqa: E402
from projectpulse.data.repository import KnowledgeRepository  # noqa: E402

DATASET = ROOT / "eval" / "retrieval_questions.json"
HELDOUT = ROOT / "eval" / "heldout_questions.json"
PROBE = ROOT / "eval" / "domain_probe_questions.json"
PHASE8 = ROOT / "eval" / "phase8_heldout_questions.json"     # Phase 8 held-out set (written before tuning)
DATASETS = {"original": DATASET, "heldout": HELDOUT, "probe": PROBE, "phase8": PHASE8}
K = 5


def load_questions(path: Path = DATASET) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["questions"]


def evaluate(service: RetrievalService, resolver: IdentityResolver, questions: list[dict], mode: str) -> dict:
    rows = []
    for q in questions:
        ident = resolver.resolve(q["persona_id"])
        t0 = time.perf_counter()
        res = service.search(ident, q["project_id"], q["question"], top_k=K, mode=mode)
        ms = (time.perf_counter() - t0) * 1000
        ids = [h.citation.record_id for h in res.hits]
        rel = set(q["relevant"])
        first = next((i for i, r in enumerate(ids, 1) if r in rel), None)
        gated = [h.citation.record_id for h in assess(res.hits, q["question"]).supported]
        rows.append({"id": q["id"], "category": q["category"], "ids": ids, "ms": ms, "mode_used": res.mode_used,
                     "mode_requested": mode, "gated_ids": gated, "gated_abstained": not gated,
                     "gated_hit": bool(rel & set(gated)),
                     "answerable": bool(rel), "hit": first is not None, "rr": 1 / first if first else 0.0,
                     "recall": len(rel & set(ids)) / len(rel) if rel else None,
                     "precision": len(rel & set(ids)) / K if rel else None,
                     "abstained": not ids, "expect_no_answer": q["expect_no_answer"],
                     "leaks": sorted(set(q["forbidden"]) & set(ids))})
    return {"mode": mode, "rows": rows}


def summarise(result: dict) -> dict:
    rows = result["rows"]
    ans = [r for r in rows if r["answerable"]]
    out = {"mode": result["mode"], "mode_used": sorted({r["mode_used"] for r in rows}),
           "answerable": len(ans),
           "hit@5": statistics.mean(r["hit"] for r in ans), "recall@5": statistics.mean(r["recall"] for r in ans),
           "p@5": statistics.mean(r["precision"] for r in ans), "mrr": statistics.mean(r["rr"] for r in ans)}
    noans = [r for r in rows if r["expect_no_answer"]]
    out["abstention"] = sum(r["abstained"] for r in noans) / len(noans) if noans else None
    out["gated_abstention"] = sum(r["gated_abstained"] for r in noans) / len(noans) if noans else None
    out["gated_hit@5"] = statistics.mean(r["gated_hit"] for r in ans)
    out["false_abstention"] = statistics.mean(r["gated_abstained"] for r in ans)
    out["mode_mismatches"] = sum(r["mode_used"] != r["mode_requested"] for r in rows)
    out["leaks"] = sum(len(r["leaks"]) for r in rows)
    lat = sorted(r["ms"] for r in rows)
    out["latency_ms_mean"] = statistics.mean(lat)
    out["latency_ms_p95"] = lat[max(0, int(round(0.95 * len(lat))) - 1)]
    by_cat = defaultdict(list)
    for r in ans:
        by_cat[r["category"]].append(r)
    out["by_category"] = {c: {"n": len(v), "hit@5": statistics.mean(x["hit"] for x in v),
                              "mrr": statistics.mean(x["rr"] for x in v)} for c, v in sorted(by_cat.items())}
    return out


def build(config: RetrievalConfig, encoder):
    repo = KnowledgeRepository.load()
    access = AccessControlService(repo)
    return repo, RetrievalService(repo, access, config=config, encoder=encoder), IdentityResolver(repo)


def cold_starts(cfg: RetrievalConfig, encoder, questions: list[dict]) -> dict:
    """First semantic query per project on a FRESH, empty cache (one persona per project)."""
    repo = KnowledgeRepository.load()
    access = AccessControlService(repo)
    resolver = IdentityResolver(repo)
    base = getattr(encoder, "_encoder", encoder)            # the raw model, without the shared cache
    out = {}
    for pid in sorted({q["project_id"] for q in questions}):
        persona = next(q["persona_id"] for q in questions if q["project_id"] == pid)
        svc = RetrievalService(repo, access, config=cfg, encoder=CachedEncoder(base, "cold-measurement"))
        t0 = time.perf_counter()
        svc.search(resolver.resolve(persona), pid, "cold start probe", mode="semantic")
        out[pid] = {"persona": persona, "ms": (time.perf_counter() - t0) * 1000,
                    "units": len(svc.authorised_units(resolver.resolve(persona), pid))}
    return out


def run(threshold: float | None = None, modes=RETRIEVAL_MODES, dataset: str = "original",
        measure_cold: bool = True) -> tuple[list[dict], dict]:
    t_load = time.perf_counter()
    encoder, status = load_encoder()
    load_ms = (time.perf_counter() - t_load) * 1000
    cfg = RetrievalConfig() if threshold is None else dataclasses.replace(RetrievalConfig(),
                                                                          semantic_min_similarity=threshold)
    _, service, resolver = build(cfg, encoder)
    questions = load_questions(DATASETS[dataset])
    cold = {"model_load_ms": load_ms}
    if encoder is not None:
        if measure_cold:
            cold["cold_start"] = cold_starts(cfg, encoder, questions)
        for q in questions:                        # warm every persona/project corpus; excluded from latency
            service.search(resolver.resolve(q["persona_id"]), q["project_id"], "warm up", mode="semantic")
    results = []
    for mode in modes:
        if mode != "bm25" and encoder is None:
            results.append({"mode": mode, "unavailable": status.reason})
            continue
        results.append({"raw": evaluate(service, resolver, questions, mode)})
    meta = {"encoder_available": encoder is not None, "encoder_reason": status.reason,
            "semantic_min_similarity": cfg.semantic_min_similarity, "rrf_k": cfg.rrf_k, **cold,
            "questions": len(questions), "dataset": dataset}
    return results, meta


def _table(summaries: list[dict], meta: dict) -> str:
    lines = [f"Dataset: {meta['dataset']} · Questions: {meta['questions']} · semantic threshold {meta['semantic_min_similarity']} · "
             f"RRF k={meta['rrf_k']} · encoder available: {meta['encoder_available']}"
             + (f" ({meta['encoder_reason']})" if meta["encoder_reason"] else ""), "",
             "| Mode | Hit@5 | Recall@5 | P@5 | MRR | Raw abstention | Gated abstention | Gated Hit@5 | "
             "False abstention | Leaks | Mode mismatches | Warm mean ms | Warm p95 ms |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in summaries:
        if "unavailable" in s:
            lines.append(f"| {s['mode']} | unavailable ({s['unavailable']}) |" + " |" * 11)
            continue
        lines.append(f"| {s['mode']} | {s['hit@5']:.3f} | {s['recall@5']:.3f} | {s['p@5']:.3f} | {s['mrr']:.3f} | "
                     f"{s['abstention']:.2f} | {s['gated_abstention']:.2f} | {s['gated_hit@5']:.3f} | "
                     f"{s['false_abstention']:.3f} | {s['leaks']} | {s['mode_mismatches']} | "
                     f"{s['latency_ms_mean']:.1f} | {s['latency_ms_p95']:.1f} |")
    cats = sorted({c for s in summaries if "by_category" in s for c in s["by_category"]})
    if cats:
        lines += ["", "| Category (Hit@5 / MRR) | " + " | ".join(s["mode"] for s in summaries if "by_category" in s)
                  + " |", "|---|" + "---|" * sum(1 for s in summaries if "by_category" in s)]
        for c in cats:
            cells = []
            for s in summaries:
                if "by_category" in s:
                    v = s["by_category"].get(c)
                    cells.append(f"{v['hit@5']:.2f} / {v['mrr']:.2f} (n={v['n']})" if v else "-")
            lines.append(f"| {c} | " + " | ".join(cells) + " |")
    lines += ["", f"Model load (excluded from latency): {meta['model_load_ms']:.0f} ms"]
    for pid, c in (meta.get("cold_start") or {}).items():
        lines.append(f"Cold first semantic query, empty cache, {pid} as {c['persona']} "
                     f"({c['units']} authorised units): {c['ms']:.0f} ms")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Evaluate BM25, semantic and hybrid retrieval (synthetic data).")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--sweep", action="store_true", help="sweep the semantic similarity threshold")
    ap.add_argument("--detail", choices=RETRIEVAL_MODES, help="print per-question ranks for one mode")
    ap.add_argument("--threshold", type=float, default=None)
    ap.add_argument("--dataset", choices=("original", "heldout", "probe", "phase8", "both", "all"),
                    default="original", help="both = original + heldout; all = original + heldout + probe")
    ap.add_argument("--no-cold", action="store_true", help="skip the cold-start measurement")
    args = ap.parse_args()
    if args.dataset in ("both", "all") and not (args.sweep or args.detail):
        for name in ("original", "heldout") + (("probe",) if args.dataset == "all" else ()):
            results, meta = run(args.threshold, dataset=name, measure_cold=not args.no_cold)
            print(_table([summarise(r["raw"]) if "raw" in r else r for r in results], meta), "\n")
        return 0
    dataset = "original" if args.dataset in ("both", "all") else args.dataset
    if args.sweep:
        for t in (0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5):
            results, meta = run(t, modes=("semantic", "hybrid"), dataset=dataset, measure_cold=False)
            for r in results:
                if "raw" in r:
                    s = summarise(r["raw"])
                    print(f"threshold {t:.2f} {s['mode']:8} hit@5 {s['hit@5']:.3f} mrr {s['mrr']:.3f} "
                          f"p@5 {s['p@5']:.3f} abstention {s['abstention']:.2f} leaks {s['leaks']}")
        return 0
    results, meta = run(args.threshold, dataset=dataset, measure_cold=not (args.no_cold or args.detail))
    summaries = [summarise(r["raw"]) if "raw" in r else r for r in results]
    if args.detail:
        raw = next(r["raw"] for r in results if "raw" in r and r["raw"]["mode"] == args.detail)
        for row in raw["rows"]:
            ok = row["hit"] or (row["expect_no_answer"] and row["gated_abstained"]) or \
                (row["category"] == "restricted" and not row["leaks"])
            mark = "ok " if ok else "-- "
            print(f"{mark}{row['id']:8} {row['category']:13} rr={row['rr']:.2f} gated={row['gated_ids']} {row['ids']}"
                  + (f" LEAK {row['leaks']}" if row["leaks"] else ""))
        return 0
    if args.json:
        print(json.dumps({"meta": meta, "summaries": summaries}, indent=2))
    else:
        print(_table(summaries, meta))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
