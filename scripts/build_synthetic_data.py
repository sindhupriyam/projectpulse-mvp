#!/usr/bin/env python3
"""Regenerate the synthetic knowledge base under data/ (deterministic).

Usage (from the repository root, with the venv active):

    python scripts/build_synthetic_data.py            # write data/
    python scripts/build_synthetic_data.py --check    # verify data/ is in sync, write nothing

Only data/global, data/projects and data/fixtures are managed. data/runtime is
never touched.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from synthetic_content.build import build, generate  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="fail if data/ differs from the generator")
    parser.add_argument("--out", type=Path, default=ROOT / "data", help="output data root")
    args = parser.parse_args()

    if args.check:
        stale = []
        expected = generate()
        for rel, doc in sorted(expected.items()):
            path = args.out / rel
            text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
            if not path.is_file() or path.read_text(encoding="utf-8") != text:
                stale.append(rel)
        if stale:
            print("Out of sync:\n  " + "\n  ".join(stale))
            return 1
        print(f"In sync: {len(expected)} files.")
        return 0

    written = build(args.out)
    print(f"Wrote {len(written)} files under {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
