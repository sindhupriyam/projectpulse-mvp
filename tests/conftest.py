"""Shared test fixtures."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


@pytest.fixture(scope="session")
def data_root() -> Path:
    return DATA


@pytest.fixture
def dataset_copy(tmp_path: Path) -> Path:
    """A writable copy of the real dataset (runtime data excluded)."""
    dest = tmp_path / "data"
    shutil.copytree(DATA, dest, ignore=shutil.ignore_patterns("runtime"))
    return dest


def load(root: Path, rel: str) -> dict[str, Any]:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def save(root: Path, rel: str, doc: dict[str, Any]) -> None:
    (root / rel).write_text(json.dumps(doc, indent=2), encoding="utf-8")


def record(doc: dict[str, Any], rid: str) -> dict[str, Any]:
    for rec in doc["records"]:
        if rec.get("id") == rid:
            return rec
    raise KeyError(rid)


def mutate(root: Path, rel: str, fn: Callable[[dict[str, Any]], None]) -> None:
    doc = load(root, rel)
    fn(doc)
    save(root, rel, doc)
