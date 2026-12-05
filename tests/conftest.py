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


# --------------------------------------------------------------------------- #
# Phase 2 core fixtures
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="session")
def repo():
    from projectpulse.data.repository import KnowledgeRepository
    return KnowledgeRepository.load(DATA)


@pytest.fixture(scope="session")
def skill(repo):
    from projectpulse.skill import PulseSkill
    return PulseSkill(repo)


@pytest.fixture(scope="session")
def resolver(repo):
    from projectpulse.core.identity import IdentityResolver
    return IdentityResolver(repo)


@pytest.fixture(scope="session")
def access(repo):
    from projectpulse.core.access_control import AccessControlService
    return AccessControlService(repo)


@pytest.fixture
def ident(resolver):
    """Resolve a persona ID to an Identity."""
    return resolver.resolve


def ask(skill, text: str, persona: str = "PER-PHX-DE", project: str | None = "PRJ-PHX", rid: str = "r-1"):
    """One stateless facade call."""
    from projectpulse.core.contracts import PulseRequest, RequestContext
    return skill.handle(PulseRequest(text), RequestContext("s-test", rid, persona, project))
