"""Repository behaviour: validated load, typed access, gap fixtures kept apart."""

from __future__ import annotations

import pytest
from conftest import mutate, record

from projectpulse.data.repository import DataValidationError, KnowledgeRepository
from projectpulse.models import SOP, KnowledgeEntry, Summary


def test_loads_three_projects():
    repo = KnowledgeRepository.load()
    assert repo.project_ids() == ["PRJ-ATL", "PRJ-ORN", "PRJ-PHX"]
    assert repo.manifest("PRJ-PHX").command == "/pulse_project_1"
    assert repo.manifest("PRJ-ATL").command == "/pulse_project_2"
    assert repo.manifest("PRJ-ORN").command == "/pulse_project_3"


def test_typed_records_and_summaries():
    repo = KnowledgeRepository.load()
    sop = repo.get("SOP-REL-04")
    assert isinstance(sop, SOP)
    summary = repo.get(sop.access.summary_id)
    assert isinstance(summary, Summary) and summary.summarises_id == "SOP-REL-04"
    assert all(isinstance(e, KnowledgeEntry) for e in repo.collection("PRJ-PHX", "kb_entries"))


def test_gap_fixture_is_not_searchable():
    repo = KnowledgeRepository.load()
    searchable = {r.id for r in repo.searchable_records("PRJ-PHX")}
    (gap,) = repo.knowledge_gap_fixtures("PRJ-PHX")
    assert gap.id not in searchable and gap.proposed_kb_entry_id not in searchable


def test_invalid_dataset_refuses_to_load(dataset_copy):
    mutate(dataset_copy, "projects/phoenix/work_items.json",
           lambda d: record(d, "WI-4018").update(blocked_by=["WI-9999"]))
    with pytest.raises(DataValidationError) as exc:
        KnowledgeRepository.load(dataset_copy)
    assert "DANGLING_REF" in str(exc.value)


def test_env_override(monkeypatch, dataset_copy):
    monkeypatch.setenv("PULSE_DATA_ROOT", str(dataset_copy))
    assert KnowledgeRepository.load().project_ids() == ["PRJ-ATL", "PRJ-ORN", "PRJ-PHX"]
