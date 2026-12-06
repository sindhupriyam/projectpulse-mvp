"""Phase 6 infrastructure: runtime store, approved-knowledge overlay, record-level
visibility (restricted publication), derived visibility, matrix v1.1, domain
coverage in the evidence gate, and the evaluation datasets."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import DATA, GAP_QUESTION
from projectpulse.core.access_control import AccessControlService, View
from projectpulse.core.evidence import MIN_DOMAIN_COVERAGE, MIN_TERM_COVERAGE, support_basis
from projectpulse.core.retrieval import Hit, RetrievalConfig, RetrievalService
from projectpulse.core.runtime_store import JsonRecordStore, RuntimeStoreError
from projectpulse.data.overlay import KnowledgeOverlay, derive_visibility
from projectpulse.models import Action, Citation

ROOT = Path(__file__).resolve().parents[1]


# --------------------------------------------------------------------------- #
# Runtime store
# --------------------------------------------------------------------------- #

def test_runtime_store_round_trip_and_atomic_write(tmp_path):
    st = JsonRecordStore(tmp_path / "x.json", "things")
    assert st.load() == []
    assert st.transact(lambda rows: (rows + [{"a": 1}], "ok")) == "ok"
    assert st.load() == [{"a": 1}]
    doc = json.loads((tmp_path / "x.json").read_text())
    assert doc["collection"] == "things" and doc["synthetic"] is True and "SYNTHETIC" in doc["notice"]
    assert not list(tmp_path.glob(".things-*.tmp"))          # no temp files left behind


def test_runtime_store_no_write_when_fn_returns_none(tmp_path):
    st = JsonRecordStore(tmp_path / "x.json", "things")
    st.transact(lambda rows: (None, None))
    assert not (tmp_path / "x.json").exists()


def test_runtime_store_rejects_wrong_collection_and_garbage(tmp_path):
    JsonRecordStore(tmp_path / "x.json", "things").transact(lambda r: ([{"a": 1}], None))
    with pytest.raises(RuntimeStoreError):
        JsonRecordStore(tmp_path / "x.json", "other").load()
    (tmp_path / "y.json").write_text("{not json")
    with pytest.raises(RuntimeStoreError):
        JsonRecordStore(tmp_path / "y.json", "things").load()


def test_runtime_store_failure_inside_fn_writes_nothing(tmp_path):
    st = JsonRecordStore(tmp_path / "x.json", "things")
    st.transact(lambda r: ([{"a": 1}], None))

    def boom(rows):
        raise ValueError("x")
    with pytest.raises(ValueError):
        st.transact(boom)
    assert st.load() == [{"a": 1}]


def test_runtime_dir_is_git_ignored():
    gi = (ROOT / ".gitignore").read_text()
    assert "data/runtime/*" in gi


# --------------------------------------------------------------------------- #
# Overlay validation (restricted publication)
# --------------------------------------------------------------------------- #

def _entry(repo, **over):
    f = repo.knowledge_gap_fixtures("PRJ-PHX")[0]
    e = {"id": "KB-PHX-014", "project_id": "PRJ-PHX", "synthetic": True,
         "source": {"system": "PROJECT_KB", "document_id": "KB-PHX-014", "title": f.question,
                    "locator": "sim://kb/phoenix/kb-entries/KB-PHX-014"},
         "classification": "RESTRICTED", "sensitivity": "PII_RELATED",
         "access": {"resource": "kb.entries", "summary_id": None, "restricted_terms": [],
                    "allowed_role_ids": ["ROLE-DE", "ROLE-PA", "ROLE-TL"]},
         "owner_role_id": "ROLE-TL", "owner_id": "EMP-VIKRAM-MENON", "version": "1.0",
         "created_at": "2026-12-04T11:30:00Z", "updated_at": "2026-12-05T09:00:00Z",
         "related_ids": list(f.context_record_ids), "question": f.question, "answer": f.response.text,
         "origin": "KNOWLEDGE_GAP", "approved_by_id": "EMP-VIKRAM-MENON", "approved_on": "2026-12-05",
         "tags": list(f.proposed_kb_tags)}
    for k, v in over.items():
        if k == "access":
            e["access"] = {**e["access"], **v}
        else:
            e[k] = v
    return e


def _overlay(repo, tmp_path, rows):
    st = JsonRecordStore(tmp_path / "kb.json", "knowledge_entries")
    st.transact(lambda r: (rows, None))
    return KnowledgeOverlay(repo, st)


def test_overlay_loads_only_approved_valid_entries(repo, tmp_path):
    ov = _overlay(repo, tmp_path, [{"status": "PENDING_REVIEW", "entry": _entry(repo)}])
    assert ov.get("KB-PHX-014") is None and ov.corpus_version == "baseline"
    ov = _overlay(repo, tmp_path, [{"status": "APPROVED", "entry": _entry(repo)}])
    assert ov.get("KB-PHX-014") is not None and ov.corpus_version.startswith("runtime-")
    assert [e.id for e in ov.collection("PRJ-PHX", "kb_entries")][-1] == "KB-PHX-014"
    assert all(e.id != "KB-PHX-014" for e in ov.collection("PRJ-ATL", "kb_entries"))
    assert repo.get("KB-PHX-014") is None                      # generated baseline untouched


@pytest.mark.parametrize("over,code", [
    ({"access": {"allowed_role_ids": ["ROLE-DE", "ROLE-PA", "ROLE-TL", "ROLE-FSD"]}}, "VISIBILITY_WIDENED"),
    ({"access": {"allowed_role_ids": ["ROLE-UX"]}}, "VISIBILITY_WIDENED"),
    ({"access": {"allowed_role_ids": []}}, "VISIBILITY_WIDENED"),
    ({"classification": "INTERNAL"}, "CLASSIFICATION_LOWERED"),
    ({"id": "KB-PHX-001"}, "DUPLICATE_ID"),
    ({"access": {"resource": "glossary"}}, "ACCESS_METADATA"),
    ({"access": {"summary_id": "SUM-PHX-057"}}, "ACCESS_METADATA"),
    ({"origin": "TEAM_QA"}, "PROVENANCE"),
    ({"approved_by_id": "EMP-ELENA-PETROVA"}, "APPROVER_NOT_MEMBER"),
    ({"related_ids": ["TR-ATL-KT-01"]}, "RELATED_RECORD"),
    ({"answer": "Use password=hunter2hunter2 for the vault."}, "FORBIDDEN_CONTENT"),
    ({"project_id": "PRJ-NOPE"}, "UNKNOWN_PROJECT"),
    ({"surprise": 1}, "SCHEMA"),
])
def test_overlay_rejects_invalid_entries(repo, tmp_path, over, code):
    ov = _overlay(repo, tmp_path, [{"status": "APPROVED", "entry": _entry(repo, **over)}])
    assert ov.runtime_entries() == ()
    assert [i.code for i in ov.issues] == [code]


def test_overlay_validate_entry_matches_load_checks(repo, tmp_path):
    ov = _overlay(repo, tmp_path, [])
    assert ov.validate_entry(_entry(repo))[1] == "OK"
    assert ov.validate_entry(_entry(repo, classification="CONFIDENTIAL"))[1] == "CLASSIFICATION_LOWERED"


def test_tampered_runtime_file_cannot_widen_visibility(repo, tmp_path):
    """Hand-editing data/runtime/knowledge_entries.json to add readers is rejected on reload."""
    ov = _overlay(repo, tmp_path, [{"status": "APPROVED", "entry": _entry(repo)}])
    assert ov.get("KB-PHX-014") is not None
    rows = ov._store.load()
    rows[0]["entry"]["access"]["allowed_role_ids"] += ["ROLE-FSD", "ROLE-UX"]
    ov._store.transact(lambda r: (rows, None))
    ov.reload()
    assert ov.get("KB-PHX-014") is None and ov.issues[0].code == "VISIBILITY_WIDENED"


# --------------------------------------------------------------------------- #
# Derived visibility and the record-level allow-list
# --------------------------------------------------------------------------- #

def test_derived_visibility_for_fixture_is_conservative(repo):
    f = repo.knowledge_gap_fixtures("PRJ-PHX")[0]
    v = derive_visibility(repo, "PRJ-PHX", f.context_record_ids, [f.question, f.response.text])
    assert v.allowed_role_ids == ("ROLE-DE", "ROLE-PA", "ROLE-TL")
    assert v.classification.value == "RESTRICTED"
    for role in ("ROLE-FSD", "ROLE-UX", "ROLE-DS", "ROLE-DL"):
        assert role in v.excluded_role_ids and role not in v.allowed_role_ids
    assert {"SOP-REL-04", "POL-EXP-09"} <= set(v.content_sources)   # referenced in the answer text
    assert v.context_only == ("RSK-PHX-03",)


def test_derived_visibility_only_narrows_and_fails_closed(repo):
    base = derive_visibility(repo, "PRJ-PHX", [], [])
    assert set(base.allowed_role_ids) == {"ROLE-DE", "ROLE-DS", "ROLE-FSD", "ROLE-UX", "ROLE-PA", "ROLE-DL",
                                          "ROLE-TL"}             # kb.entries readers provisioned on Phoenix
    more = derive_visibility(repo, "PRJ-PHX", ["WIKI-PHX-05"], [])
    assert set(more.allowed_role_ids) < set(base.allowed_role_ids)
    broken = derive_visibility(repo, "PRJ-PHX", ["NOPE-1"], [])
    assert broken.allowed_role_ids == ()
    cross = derive_visibility(repo, "PRJ-PHX", ["WIKI-ATL-01"], [])
    assert cross.allowed_role_ids == ()


def test_record_level_allow_list_narrows_never_widens(repo, tmp_path, ident):
    ov = _overlay(repo, tmp_path, [{"status": "APPROVED", "entry": _entry(repo)}])
    acc = AccessControlService(ov)
    rec = ov.get("KB-PHX-014")
    seen = {p: acc.record_access(ident(p), "PRJ-PHX", rec).view for p in
            ("PER-PHX-DE", "PER-PHX-PA", "PER-PHX-TL", "PER-PHX-FSD", "PER-PHX-UX", "PER-PHX-DS", "PER-PHX-DL",
             "PER-PHX-PO", "PER-PHX-PM", "PER-PHX-CO", "PER-PHX-FL")}
    assert {p for p, v in seen.items() if v is View.FULL} == {"PER-PHX-DE", "PER-PHX-PA", "PER-PHX-TL"}
    assert all(v is View.NONE for p, v in seen.items() if p not in ("PER-PHX-DE", "PER-PHX-PA", "PER-PHX-TL"))
    # Baseline KB entries (no allow-list) keep their v1.0 behaviour.
    base = ov.get("KB-PHX-001")
    assert base.access.allowed_role_ids == ()
    assert acc.record_access(ident("PER-PHX-FSD"), "PRJ-PHX", base).view is View.FULL
    assert acc.record_access(ident("PER-PHX-PO"), "PRJ-PHX", base).view is View.SUMMARY


# --------------------------------------------------------------------------- #
# Permission matrix v1.1
# --------------------------------------------------------------------------- #

def test_matrix_v11_adds_only_update_own_onboarding_progress(repo):
    res = {r.id: r for r in repo.permission_matrix.resources}
    holders = {role for role, acts in res["onboarding.progress"].grants.items()
               if Action.UPDATE_OWN_ONBOARDING_PROGRESS in acts}
    readers_own = {role for role, acts in res["onboarding.progress"].grants.items() if Action.READ_OWN in acts}
    assert holders == readers_own and "ROLE-PM" not in holders and "ROLE-FL" not in holders
    for rid, r in res.items():
        if rid != "onboarding.progress":
            assert all(Action.UPDATE_OWN_ONBOARDING_PROGRESS not in a for a in r.grants.values())
    assert res["kb.entries"].grants["ROLE-TL"] == (Action.READ_FULL, Action.APPROVE_KB_UPDATE) or \
        set(res["kb.entries"].grants["ROLE-TL"]) == {Action.READ_FULL, Action.APPROVE_KB_UPDATE}
    approvers = {r for r, a in res["kb.entries"].grants.items() if Action.APPROVE_KB_UPDATE in a}
    assert approvers == {"ROLE-TL"}                         # no new approval authority


def test_generator_and_validator_in_sync():
    out = subprocess.run([sys.executable, "scripts/build_synthetic_data.py", "--check"], cwd=ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stdout + out.stderr


# --------------------------------------------------------------------------- #
# Domain coverage (Phase 5 follow-up, H-ATL-04)
# --------------------------------------------------------------------------- #

def _hit(sim, cov, title="x", snippet="y"):
    c = Citation(record_id="R-1", title=title, source_system="WIKI", locator="sim://x", project_id="PRJ-PHX",
                 version="1")
    return Hit(c, snippet, 1.0, View.FULL, "architecture_docs", False, sim, cov)


def test_semantic_basis_requires_domain_coverage():
    assert MIN_DOMAIN_COVERAGE == MIN_TERM_COVERAGE == 0.5
    q = "what is the weather forecast for tomorrow"
    # Phase 8: the approved v1 rule (still selectable); v2 never accepts similarity alone (test_phase8_evidence).
    assert support_basis(_hit(0.9, 0.2), q, rule="v1") is None
    assert support_basis(_hit(0.9, 0.5), q, rule="v1") == "semantic"
    assert support_basis(_hit(0.9, None), q, rule="v1") == "semantic"      # coverage unknown: unchanged behaviour
    assert support_basis(_hit(0.3, 1.0), q, rule="v1") is None             # similarity still required


def test_domain_coverage_is_per_caller_and_reveals_no_content(repo, access, ident):
    svc = RetrievalService(repo, access, config=RetrievalConfig(mode="bm25"))
    de = svc.domain_coverage(ident("PER-PHX-DE"), "PRJ-PHX", "tokenisation salt feature store")
    assert isinstance(de, float) and de >= 0.5
    assert svc.domain_coverage(ident("PER-PHX-DE"), "PRJ-PHX", "gym membership discount") < 0.5
    assert svc.domain_coverage(ident("PER-ATL-DE"), "PRJ-PHX", "tokenisation") is None   # not a member
    assert svc.domain_coverage(None, "PRJ-PHX", "tokenisation") is None


def test_evaluation_datasets_preserved_and_probe_set_present():
    diff = subprocess.run(["git", "diff", "--name-only", "b8ef279", "--", "eval/retrieval_questions.json",
                           "eval/heldout_questions.json"], cwd=ROOT, capture_output=True, text=True)
    assert diff.stdout.strip() == ""
    probe = json.loads((ROOT / "eval/domain_probe_questions.json").read_text())
    qs = probe["questions"]
    assert len(qs) == 13 and len({q["id"] for q in qs}) == 13


def test_eval_script_accepts_probe_dataset():
    out = subprocess.run([sys.executable, "scripts/evaluate_retrieval.py", "--help"], cwd=ROOT, capture_output=True,
                         text=True)
    assert "probe" in out.stdout


def test_gap_fixture_is_never_searchable(repo):
    for rec in repo.searchable_records("PRJ-PHX"):
        assert "phx_rekey_backfill" not in json.dumps(getattr(rec, "answer", "") or "")
    assert DATA.joinpath("fixtures/knowledge_gaps.json").exists()
    assert GAP_QUESTION == repo.knowledge_gap_fixtures("PRJ-PHX")[0].question
