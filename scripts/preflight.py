#!/usr/bin/env python3
"""Demo preflight: is this machine ready for an offline ProjectPulse demonstration? (Phase 9)

Usage (repository root, venv active):

    python scripts/preflight.py            # human-readable report; exit 0 when ready
    python scripts/preflight.py --json     # machine-readable

Read-only and offline:
- it opens no network connection, downloads nothing and loads no model;
- it never prints a key, PAT, endpoint or organisation name, only whether such values are present;
- it does not create, change or delete any runtime record.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

RUNTIME_FILES = ("export_approvals.json", "knowledge_entries.json", "knowledge_gap_requests.json",
                 "onboarding_progress.json", "quiz_attempts.json")


def check(env=None) -> dict:
    import os

    from projectpulse import __version__
    from projectpulse.config import effective_configuration
    from projectpulse.data.paths import runtime_root

    env = dict(os.environ if env is None else env)
    report: dict = {"version": __version__, "checks": []}

    def add(name, ok, detail, required=True):
        report["checks"].append({"name": name, "ok": bool(ok), "required": required, "detail": detail})

    v = sys.version_info
    add("Python >= 3.11 (tested: 3.12)", v >= (3, 11), f"{v.major}.{v.minor}.{v.micro}")
    for mod, required in (("streamlit", True), ("pytest", False), ("numpy", False), ("onnxruntime", False),
                          ("tokenizers", False)):
        add(f"package {mod}", importlib.util.find_spec(mod) is not None,
            "installed" if importlib.util.find_spec(mod) else "not installed"
            + ("" if required else " (optional)"), required)
    if importlib.util.find_spec("streamlit"):
        import streamlit
        add("Streamlit is the tested 1.68.0", streamlit.__version__ == "1.68.0", streamlit.__version__, False)

    try:
        from projectpulse.data.validation import validate_dataset
        result = validate_dataset(ROOT / "data")
        issues = len(result.issues)
        add("synthetic data valid", issues == 0, f"{issues} issue(s)")
    except Exception as exc:                                      # noqa: BLE001
        add("synthetic data valid", False, f"validator error: {type(exc).__name__}")

    cfg = effective_configuration(env)
    r = cfg["retrieval"]
    add("retrieval mode", r["effective"] != "INVALID",
        f"configured {r['configured']}, effective {r['effective']}"
        + (f" (fallback: {r['fallback_reason']})" if r["fallback_reason"] else ""))
    add("optional embedding model", r["semantic_model_available"],
        "available (local, offline)" if r["semantic_model_available"]
        else "absent: BM25 is used (run scripts/download_embedding_model.py once, online, to enable hybrid)", False)
    llm = cfg["llm"]
    offline_llm = llm.get("provider") == "offline"
    add("text provider", llm.get("provider") != "INVALID",
        "offline deterministic (default)" if offline_llm else
        f"{llm.get('label')} configured; enabled={llm.get('enabled')}; credentials present="
        f"{llm.get('credentials_present')}; available={llm.get('available')}")
    ado = cfg["ado"]
    add("Azure DevOps mode", ado["mode"] != "INVALID",
        "mock (synthetic, default)" if ado["mode"] == "mock" else
        f"live; credentials present={ado.get('credentials_present')}; "
        f"sandbox confirmed={ado.get('sandbox_confirmed')}")
    add("evidence rule", cfg["evidence_rule"] in ("v1", "v2"),
        cfg["evidence_rule"] + (" (approved default)" if cfg["evidence_rule"] == "v2" else " (alternative)"))

    rt = Path(env["PULSE_RUNTIME_DIR"]).resolve() if env.get("PULSE_RUNTIME_DIR") else runtime_root()
    writable = rt.is_dir() and os.access(rt, os.W_OK)
    present = [f for f in RUNTIME_FILES if (rt / f).is_file()]
    add("runtime store writable", writable or (not rt.exists() and os.access(rt.parent, os.W_OK)),
        f"{'default data/runtime' if cfg['runtime_dir_is_default'] else 'PULSE_RUNTIME_DIR override'}; "
        f"{len(present)} store file(s) present" + ("" if not present else
                                                    " (run scripts/reset_demo.py for a fresh demo)"))
    offline_demo = offline_llm and ado["mode"] == "mock"
    add("offline demonstration mode", offline_demo,
        "offline provider and mock ADO" if offline_demo else
        "an optional external integration is configured: unset it for the offline demo", True)

    report["fresh_runtime"] = not present
    report["ready"] = all(c["ok"] for c in report["checks"] if c["required"])
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = check()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"ProjectPulse preflight (v{report['version']}) — synthetic demo")
        for c in report["checks"]:
            mark = "OK  " if c["ok"] else ("FAIL" if c["required"] else "info")
            print(f"  [{mark}] {c['name']}: {c['detail']}")
        print("\nREADY for an offline demonstration." if report["ready"] else "\nNOT READY: fix the FAIL items.")
        if report["ready"] and not report["fresh_runtime"]:
            print("Note: runtime records exist from a previous run; reset them for a clean flagship demo.")
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
