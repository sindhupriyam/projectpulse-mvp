#!/usr/bin/env python3
"""Validate the synthetic knowledge base.

Usage (from the repository root, with the venv active):

    python scripts/validate_data.py               # validate data/
    python scripts/validate_data.py --root PATH   # validate another data root

Exit code 0 means valid; 1 means issues were found (each is printed with its code).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from projectpulse.data.validation import validate_dataset  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate the ProjectPulse synthetic dataset.")
    parser.add_argument("--root", type=Path, default=ROOT / "data")
    args = parser.parse_args()

    report = validate_dataset(args.root)

    print(f"Data root: {args.root}")
    print("Global: " + ", ".join(f"{k}={v}" for k, v in report.global_counts.items()))
    for slug, counts in report.counts.items():
        total = sum(counts.values())
        detail = ", ".join(f"{k}={v}" for k, v in counts.items() if v)
        print(f"Project {slug}: {total} records ({detail})")

    if report.ok:
        print("RESULT: VALID. 0 issues.")
        return 0
    print(f"RESULT: INVALID. {len(report.issues)} issue(s):")
    for issue in report.issues:
        print(f"  - {issue}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
