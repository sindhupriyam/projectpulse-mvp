"""Local JSON runtime stores (Phase 6): one file per collection under ``data/runtime/``.

A demonstration persistence layer for a single local process, NOT a production
store: one file, re-read on every operation (no stale cache), a process-local
lock, and atomic replace-on-write (temp file + fsync + ``os.replace``). Several
workers or hosts would need a database or a file lock. ``data/runtime/`` is
git-ignored; tests point ``PULSE_RUNTIME_DIR`` at a temporary directory.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable

NOTICE = ("SYNTHETIC DEMO RUNTIME DATA (ProjectPulse prototype). Simulated workflow records only; "
          "not a corporate system of record.")


class RuntimeStoreError(Exception):
    pass


class JsonRecordStore:
    def __init__(self, path: Path | str, collection: str):
        self.path = Path(path)
        self.collection = collection
        self._lock = threading.Lock()

    def load(self) -> list[dict]:
        if not self.path.exists():
            return []
        try:
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            records = doc["records"]
            if doc.get("collection") != self.collection or not isinstance(records, list):
                raise ValueError("unexpected collection")
            return [dict(r) for r in records]
        except (ValueError, KeyError, TypeError) as exc:
            raise RuntimeStoreError(f"unreadable runtime store {self.path.name}: {type(exc).__name__}") from exc

    def transact(self, fn: Callable[[list[dict]], tuple[list[dict] | None, Any]]) -> Any:
        """Apply ``fn(records) -> (new_records_or_None, result)`` atomically (single process)."""
        with self._lock:
            records = self.load()
            new, result = fn(records)
            if new is not None:
                self._write(new)
            return result

    def _write(self, records: list[dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        doc = {"collection": self.collection, "synthetic": True, "notice": NOTICE, "records": records}
        fd, tmp = tempfile.mkstemp(prefix=f".{self.collection}-", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(doc, fh, indent=2, sort_keys=True)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
