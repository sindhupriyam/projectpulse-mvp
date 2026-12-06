#!/usr/bin/env python3
"""Print the permission matrix as a Markdown table (used in docs/mvp_spec.md).

Usage: python scripts/render_rbac_matrix.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CODES = {
    "read_full": "RF", "read_summary": "RS", "read_own": "RO", "read_direct_reports": "RD",
    "read_aggregate": "RA", "execute_check": "EX", "request_approval": "RQ", "approve": "AP",
    "submit_knowledge_gap": "KG", "approve_kb_update": "AK", "take_quiz": "TQ",
    "update_own_onboarding_progress": "UO",
}
ORDER = ["DE", "DS", "FSD", "UX", "PA", "DL", "PO", "PM", "FL", "TL", "CO"]


def main() -> None:
    doc = json.loads((ROOT / "data/global/permission_matrix.json").read_text())["records"][0]
    print("| Resource | Summary form | " + " | ".join(ORDER) + " |")
    print("|---|---|" + "---|" * len(ORDER))
    category = None
    for r in doc["resources"]:
        if r["category"] != category:
            category = r["category"]
            print(f"| **{category}** |" + " |" * (len(ORDER) + 1))
        cells = []
        for code in ORDER:
            acts = r["grants"].get(f"ROLE-{code}", [])
            cells.append(" ".join(CODES[a] for a in acts) if acts else "—")
        form = {"SUMMARY_RECORD": "sanitised record", "FIELD_ALLOWLIST": "allow-listed fields", "NONE": "—"}[r["summary_strategy"]]
        print(f"| `{r['id']}` | {form} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
