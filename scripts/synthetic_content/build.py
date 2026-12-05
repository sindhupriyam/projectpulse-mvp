"""Deterministically build the synthetic JSON knowledge base.

``build(out_dir)`` writes::

    out_dir/global/*.json
    out_dir/projects/<slug>/*.json
    out_dir/fixtures/knowledge_gaps.json

Output is byte-for-byte reproducible: no randomness, no current time, stable
ordering, fixed formatting. ``data/runtime/`` is never touched.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import atlas, gaps, global_data, orion, phoenix
from .common import envelope

MANAGED_DIRS = ("global", "projects", "fixtures")


def _dump(path: Path, doc: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def generate() -> dict[str, dict[str, Any]]:
    """Return {relative_path: json_document} for the whole dataset."""
    files: dict[str, dict[str, Any]] = {
        "global/roles.json": envelope("roles", global_data.roles()),
        "global/employees.json": envelope("employees", global_data.employees()),
        "global/personas.json": envelope("personas", global_data.personas()),
        "global/permission_matrix.json": envelope("permission_matrix", global_data.permission_matrix()),
        "fixtures/knowledge_gaps.json": envelope("knowledge_gaps", gaps.knowledge_gaps()),
    }
    for module in (phoenix, atlas, orion):
        builder = module.build()
        for name, doc in builder.files().items():
            files[f"projects/{builder.slug}/{name}"] = doc
    return files


def build(out_dir: Path) -> list[Path]:
    out_dir = Path(out_dir)
    written = []
    for rel, doc in sorted(generate().items()):
        path = out_dir / rel
        _dump(path, doc)
        written.append(path)
    return written
