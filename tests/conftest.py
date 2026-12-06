"""Shared test fixtures."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Callable

import pytest

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# The main suite is deterministic and must not depend on the optional embedding
# model being installed: BM25 everywhere unless a test injects an encoder
# (fake encoder unit tests) or opts in explicitly (tests/test_semantic_model.py).
os.environ["PULSE_RETRIEVAL_MODE"] = "bm25"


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


FIXED_NOW = __import__("datetime").datetime(2026, 12, 5, 9, 0, tzinfo=__import__("datetime").timezone.utc)


@pytest.fixture(scope="session")
def skill(repo, tmp_path_factory):
    """Shared facade. Approvals go to a temporary file, never data/runtime/."""
    from projectpulse.skill import PulseSkill
    return PulseSkill(repo, approvals_path=tmp_path_factory.mktemp("runtime") / "approvals.json",
                      clock=lambda: FIXED_NOW)


@pytest.fixture(autouse=True)
def _isolated_runtime(tmp_path, monkeypatch):
    """Any PulseSkill built without an explicit path also writes to a temp dir."""
    monkeypatch.setenv("PULSE_RUNTIME_DIR", str(tmp_path / "runtime"))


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


# --------------------------------------------------------------------------- #
# Phase 6 helpers (handover, onboarding, quiz, knowledge loop)
# --------------------------------------------------------------------------- #

GAP_QUESTION = ("After the quarterly tokenisation salt rotation, how do we keep historical customer tokens in the "
                "IN feature store joinable without re-identifying anyone outside the EU?")


def fresh_skill(tmp_path, repo=None, encoder=None, **kw):
    """A PulseSkill with its OWN runtime directory (gap requests, KB entries, progress, quiz attempts)."""
    from projectpulse.skill import PulseSkill
    rt = tmp_path / "rt"
    rt.mkdir(exist_ok=True)
    return PulseSkill(repo, approvals_path=rt / "export_approvals.json", clock=lambda: FIXED_NOW,
                      encoder=encoder, **kw)


def ctx(persona: str = "PER-PHX-DE", project: str | None = "PRJ-PHX", rid: str = "r-1"):
    from projectpulse.core.contracts import RequestContext
    return RequestContext("s-test", rid, persona, project)


def gap_to_pending(skill, question: str = GAP_QUESTION):
    """Karthik submits; Vikram releases the simulated response. Returns (request_id, content_hash)."""
    sub = skill.submit_knowledge_gap(ctx("PER-PHX-DE"), question, confirm=True)
    assert sub.data["outcome"] == "SUBMITTED", sub.message
    rid = sub.data["knowledge_gap_request"]["request_id"]
    rsp = skill.respond_to_knowledge_gap(ctx("PER-PHX-TL"), rid, confirm=True)
    assert rsp.data["outcome"] == "RESPONSE_RECORDED", rsp.message
    req = rsp.data["knowledge_gap_request"]
    return rid, req["proposal"]["content_hash"], req


def approve_gap(skill, rid: str, content_hash: str, roles=("ROLE-DE", "ROLE-PA", "ROLE-TL")):
    return skill.review_knowledge_gap(ctx("PER-PHX-TL"), rid, approve=True, content_hash=content_hash,
                                      confirmed_role_ids=list(roles), confirm=True)
