#!/usr/bin/env python3
"""Reset the SYNTHETIC demo runtime records so the flagship demonstration can be repeated (Phase 9).

Usage (repository root, venv active; STOP the Streamlit app first, start it again afterwards):

    python scripts/reset_demo.py                                   # dry run: lists what would be reset
    python scripts/reset_demo.py --confirm reset-synthetic-demo    # archive the records, then reset

Safety rules:
- Nothing changes without the exact confirmation phrase. The script never runs on start-up.
- It touches only the five known runtime store files, in the runtime directory: ``data/runtime/``, or
  ``PULSE_RUNTIME_DIR`` when set. Each file must be a regular file (not a link) and must look like a
  ProjectPulse synthetic store (``"synthetic": true`` and the expected collection). Anything else is refused.
- It never touches source datasets (``data/global``, ``data/projects``, ``data/fixtures``) or any other file.
- By default the files are MOVED to ``<runtime>/reset-backups/<UTC timestamp>/`` rather than deleted.
  ``--no-backup`` deletes them instead.
- The running app keeps published knowledge entries in memory, so restart it after a reset.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

CONFIRMATION = "reset-synthetic-demo"
#: file name -> the collection name the store writes (core/runtime_store.py, services/approvals.py)
STORES = {"export_approvals.json": "export_approval_requests",
          "knowledge_entries.json": "knowledge_entries",
          "knowledge_gap_requests.json": "knowledge_gap_requests",
          "onboarding_progress.json": "onboarding_progress",
          "quiz_attempts.json": "quiz_attempts"}
PROTECTED = ("global", "projects", "fixtures")


class ResetRefused(Exception):
    pass


def runtime_dir(env=None) -> Path:
    from projectpulse.data.paths import data_root, runtime_root
    env = os.environ if env is None else env
    rt = Path(env["PULSE_RUNTIME_DIR"]).resolve() if env.get("PULSE_RUNTIME_DIR") else runtime_root()
    data = data_root().resolve()
    if rt == data or rt in data.parents or any(rt == (data / p).resolve() for p in PROTECTED) \
            or rt == ROOT.resolve() or rt == Path(rt.anchor):
        raise ResetRefused("the runtime directory points at a source or top-level directory")
    if any((rt / p).exists() for p in PROTECTED):
        raise ResetRefused("the runtime directory contains source dataset folders")
    return rt


def plan(rt: Path) -> list[Path]:
    """The store files that would be reset. Refuses anything that is not a recognisable synthetic store."""
    found = []
    for name, collection in STORES.items():
        p = rt / name
        if not p.exists() and not p.is_symlink():
            continue
        if p.is_symlink() or not p.is_file():
            raise ResetRefused(f"{name} is not a regular file")
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ResetRefused(f"{name} is not a ProjectPulse runtime store (unreadable)") from None
        if not isinstance(doc, dict) or doc.get("synthetic") is not True or doc.get("collection") != collection:
            raise ResetRefused(f"{name} is not a ProjectPulse synthetic runtime store")
        found.append(p)
    return found


def reset(rt: Path, files: list[Path], backup: bool = True, now=None) -> Path | None:
    if not files:
        return None
    dest = None
    if backup:
        stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
        dest = rt / "reset-backups" / stamp
        dest.mkdir(parents=True, exist_ok=False)
    for p in files:
        if dest is not None:
            shutil.move(str(p), str(dest / p.name))
        else:
            p.unlink()
    return dest


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--confirm", default="", help=f"type exactly: {CONFIRMATION}")
    parser.add_argument("--no-backup", action="store_true", help="delete instead of archiving")
    args = parser.parse_args(argv)
    try:
        rt = runtime_dir()
        files = plan(rt)
    except ResetRefused as exc:
        print(f"REFUSED: {exc}. Nothing was changed.")
        return 3
    label = "default data/runtime" if not os.environ.get("PULSE_RUNTIME_DIR") else "PULSE_RUNTIME_DIR"
    print(f"Runtime directory ({label}): {len(files)} synthetic store file(s): "
          + (", ".join(p.name for p in files) or "none"))
    if not files:
        print("Already fresh. Nothing to reset.")
        return 0
    if args.confirm != CONFIRMATION:
        print(f"Dry run. To reset, stop the app and run: python scripts/reset_demo.py --confirm {CONFIRMATION}")
        return 2
    dest = reset(rt, files, backup=not args.no_backup)
    print(f"Reset {len(files)} file(s)" + (f"; archived under reset-backups/{dest.name}" if dest else "; deleted")
          + ". Restart the app before the next demonstration.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
