"""Negative tests: each test corrupts a copy of the real dataset in one specific
way (an intentionally invalid fixture) and asserts that the validator rejects it
with the expected issue code."""

from __future__ import annotations

import copy
import json

import pytest
from conftest import load, mutate, record, save

from projectpulse.data.validation import validate_dataset

PHX = "projects/phoenix"


def _set(rel: str, rid: str, **fields):
    def fn(doc):
        record(doc, rid).update(fields)
    return rel, fn


def _apply(rel: str, rid: str, change):
    def fn(doc):
        change(record(doc, rid))
    return rel, fn


def _manifest(change, slug="phoenix"):
    def fn(doc):
        change(doc["records"][0])
    return f"projects/{slug}/manifest.json", fn


CASES = {
    # --- schema ---
    "missing required field": ("SCHEMA", _apply(f"{PHX}/sops.json", "SOP-REL-04", lambda r: r.pop("steps"))),
    "wrong type": ("SCHEMA", _set(f"{PHX}/work_items.json", "WI-4012", story_points="five")),
    "bool is not int": ("SCHEMA", _set(f"{PHX}/work_items.json", "WI-4012", story_points=True)),
    "unknown field": ("SCHEMA", _set(f"{PHX}/sops.json", "SOP-REL-04", secret_notes="x")),
    "invalid enum (APPROVED is not a rule outcome)": (
        "SCHEMA", _set(f"{PHX}/export_rules.json", "EXR-PHX-T3-EU-IN", decision="APPROVED")),
    "empty string": ("SCHEMA", _set(f"{PHX}/glossary.json", "GLS-PHX-01", definition="   ")),
    # --- identity & references ---
    "duplicate id": ("DUPLICATE_ID", (f"{PHX}/glossary.json",
                                      lambda d: d["records"].append(copy.deepcopy(d["records"][0])))),
    "dangling record ref": ("DANGLING_REF", _set(f"{PHX}/work_items.json", "WI-4018", blocked_by=["WI-9999"])),
    "dangling employee ref": ("DANGLING_REF", _set(f"{PHX}/work_items.json", "WI-4012", assignee_id="EMP-NOBODY")),
    "cross-project reference": ("CROSS_PROJECT_REF", _apply(
        f"{PHX}/work_items.json", "WI-4015", lambda r: r["related_ids"].append("POL-ATL-EXP-02"))),
    "work item in another project's sprint": ("CROSS_PROJECT_REF",
                                              _set(f"{PHX}/work_items.json", "WI-4012", sprint_id="SPR-ATL-8")),
    "project_id mismatch": ("PROJECT_MISMATCH", _set(f"{PHX}/glossary.json", "GLS-PHX-01", project_id="PRJ-ORN")),
    "assignee not a project member": ("NOT_A_MEMBER",
                                      _set(f"{PHX}/work_items.json", "WI-4012", assignee_id="EMP-ELENA-PETROVA")),
    # --- roles, permissions, personas ---
    "unknown role in membership": ("UNKNOWN_ROLE", _manifest(lambda m: m["memberships"][0].update(role_id="ROLE-XYZ"))),
    "role not provisioned on project": ("ROLE_NOT_PROVISIONED", _manifest(
        lambda m: next(x for x in m["memberships"] if x["employee_id"] == "EMP-ROHAN-GUPTA").update(role_id="ROLE-FSD"),
        slug="atlas")),
    "unknown access resource": ("UNKNOWN_RESOURCE", _apply(
        f"{PHX}/sops.json", "SOP-REL-04", lambda r: r["access"].update(resource="secret.stuff"))),
    "read_summary without a summary strategy": ("PERMISSION_INVALID", (
        "global/permission_matrix.json",
        lambda d: next(r for r in d["records"][0]["resources"] if r["id"] == "project.overview")["grants"].update(
            {"ROLE-DE": ["read_summary"]}))),
    "unknown role in grants": ("UNKNOWN_ROLE", (
        "global/permission_matrix.json",
        lambda d: d["records"][0]["resources"][0]["grants"].update({"ROLE-ADMIN": ["read_full"]}))),
    "two default personas": ("PERSONA_INVALID", _set("global/personas.json", "PER-ATL-DE", is_default=True)),
    "persona role differs from membership": ("PERSONA_INVALID",
                                             _set("global/personas.json", "PER-PHX-DE", role_id="ROLE-DS")),
    "persona on project without membership": ("NOT_A_MEMBER",
                                              _set("global/personas.json", "PER-ORN-FL", employee_id="EMP-HELEN-BROOKS")),
    # --- RACI ---
    "RACI with two Accountables": ("RACI_INVALID", _apply(
        f"{PHX}/raci.json", "RACI-PHX-01",
        lambda r: r["assignments"].append({"letter": "A", "role_id": "ROLE-TL", "employee_id": "EMP-VIKRAM-MENON"}))),
    "RACI without Responsible": ("RACI_INVALID", _apply(
        f"{PHX}/raci.json", "RACI-PHX-01",
        lambda r: r.update(assignments=[a for a in r["assignments"] if a["letter"] != "R"]))),
    "RACI role does not match membership": ("RACI_INVALID", _apply(
        f"{PHX}/raci.json", "RACI-PHX-01", lambda r: r["assignments"][0].update(role_id="ROLE-PO"))),
    # --- sprints & work items ---
    "two current sprints": ("SPRINT_INVALID", _set(f"{PHX}/sprints.json", "SPR-PHX-13", state="CURRENT")),
    "blocked without reason or blocker": ("SPRINT_INVALID",
                                          _set(f"{PHX}/work_items.json", "WI-4012", state="Blocked")),
    "dependency cycle": ("DEPENDENCY_CYCLE", _set(f"{PHX}/work_items.json", "WI-4015", blocked_by=["WI-4018"])),
    "self dependency": ("DEPENDENCY_CYCLE", _set(f"{PHX}/work_items.json", "WI-4012", blocked_by=["WI-4012"])),
    # --- governance ---
    "policy approver disagrees with authority": ("GOVERNANCE_INVALID",
                                                 _set(f"{PHX}/policies.json", "POL-EXP-09", approver_id="EMP-VIKRAM-MENON")),
    "authority approver holds wrong role": ("GOVERNANCE_INVALID", _manifest(
        lambda m: next(a for a in m["governance"] if a["id"] == "AUTH-PHX-EU-PII").update(approver_id="EMP-VIKRAM-MENON"))),
    "pending release records an approval": ("GOVERNANCE_INVALID",
                                            _set(f"{PHX}/releases.json", "REL-PHX-2026.12.1", approved_by_id="EMP-VIKRAM-MENON")),
    "KB approved by role without approve_kb_update": ("GOVERNANCE_INVALID",
                                                      _set(f"{PHX}/kb_entries.json", "KB-PHX-001", approved_by_id="EMP-PRIYA-NAIR")),
    # --- export rules ---
    "export coverage gap": ("EXPORT_COVERAGE", (f"{PHX}/export_rules.json",
                                                lambda d: d["records"].remove(record(d, "EXR-PHX-T3-EU-US")))),
    "contradictory duplicate export rule": ("EXPORT_DUPLICATE", (
        f"{PHX}/export_rules.json",
        lambda d: d["records"].append({**copy.deepcopy(record(d, "EXR-PHX-T3-EU-US")), "id": "EXR-PHX-DUP",
                                       "decision": "ALLOWED", "source": {**record(d, "EXR-PHX-T3-EU-US")["source"],
                                                                        "document_id": "EXR-PHX-DUP"}}))),
    "approval required without approver": ("EXPORT_INVALID",
                                           _set(f"{PHX}/export_rules.json", "EXR-PHX-T3-EU-IN", approver_id=None)),
    "blocked rule names an approver": ("EXPORT_INVALID",
                                       _set(f"{PHX}/export_rules.json", "EXR-PHX-T3-EU-US", approver_id="EMP-ANANYA-RAO")),
    "rule cites policy not covering tier": ("EXPORT_INVALID",
                                            _set(f"{PHX}/export_rules.json", "EXR-PHX-T0-EU-UK", policy_id="POL-EXP-09")),
    # --- synthetic, classification, source, timestamps ---
    "record not synthetic": ("NOT_SYNTHETIC", _set(f"{PHX}/sops.json", "SOP-REL-04", synthetic=False)),
    "file envelope not synthetic": ("NOT_SYNTHETIC", (f"{PHX}/sops.json", lambda d: d.update(synthetic=False))),
    "personal data classified internal": ("CLASSIFICATION_INVALID", _set(
        f"{PHX}/onboarding_progress.json", "OBP-PHX-KARTHIK-S", classification="INTERNAL")),
    "PII contract marked standard": ("CLASSIFICATION_INVALID",
                                     _set(f"{PHX}/data_contracts.json", "DC-PHX-01", sensitivity="STANDARD")),
    "non-simulated source locator": ("SOURCE_INVALID", _apply(
        f"{PHX}/sops.json", "SOP-REL-04",
        lambda r: r["source"].update(locator="file:///shared/sops/SOP-REL-04.docx"))),
    "bad timestamp": ("TIMESTAMP_INVALID", _set(f"{PHX}/sops.json", "SOP-REL-04", updated_at="yesterday")),
    "updated before created": ("TIMESTAMP_INVALID",
                               _set(f"{PHX}/sops.json", "SOP-REL-04", updated_at="2020-01-01T00:00:00Z")),
    # --- summaries ---
    "summary-strategy record without summary": ("SUMMARY_MISSING", _apply(
        f"{PHX}/sops.json", "SOP-REL-04", lambda r: r["access"].update(summary_id=None))),
    "restricted term leaks into summary": ("SUMMARY_LEAK", (
        f"{PHX}/summaries.json",
        lambda d: next(r for r in d["records"] if r["summarises_id"] == "WIKI-PHX-05").update(
            text="Tokens use HMAC-SHA256."))),
    "restricted term in allow-listed field": ("SUMMARY_LEAK", _apply(
        f"{PHX}/work_items.json", "WI-4015",
        lambda r: r.update(classification="CONFIDENTIAL",
                           access={**r["access"], "restricted_terms": ["Tokenise EU PII"]}))),
    # --- forbidden content ---
    "real URL": ("FORBIDDEN_CONTENT", _set(f"{PHX}/kb_entries.json", "KB-PHX-001",
                                           answer="See https://intranet.example.com/access")),
    "credential assignment": ("FORBIDDEN_CONTENT",
                              _set(f"{PHX}/kb_entries.json", "KB-PHX-001", answer="Use password=SuperSecret123")),
    "email address": ("FORBIDDEN_CONTENT",
                      _set(f"{PHX}/kb_entries.json", "KB-PHX-001", answer="Ask priya.nair@corp.co.uk")),
    "PAT-like token": ("FORBIDDEN_CONTENT", _set(f"{PHX}/kb_entries.json", "KB-PHX-001", answer="a" * 52)),
    "vault path": ("FORBIDDEN_CONTENT", _set(f"{PHX}/kb_entries.json", "KB-PHX-001",
                                             answer="Salt lives at sim-vault://kv-eu/tokenisation/salt-v3")),
    "credential-like identifier": ("FORBIDDEN_CONTENT", _set(f"{PHX}/kb_entries.json", "KB-PHX-001",
                                                             answer="Use the key named atl-supplier-sftp-key-02")),
    "break-glass group name": ("FORBIDDEN_CONTENT", _set(f"{PHX}/kb_entries.json", "KB-PHX-001",
                                                         answer="Join phx-prod-breakglass for emergencies")),
    "internal file path": ("FORBIDDEN_CONTENT", _set(f"{PHX}/kb_entries.json", "KB-PHX-001",
                                                     answer="It was copied to landing/in-sandbox/tmp_billing_eu.csv")),
    "real organisation name": ("FORBIDDEN_CONTENT",
                               _set(f"{PHX}/glossary.json", "GLS-PHX-01", definition="As used at Rolls-Royce.")),
    # --- knowledge gap ---
    "gap answer already in searchable KB": ("KNOWLEDGE_GAP_LEAK", _apply(
        f"{PHX}/kb_entries.json", "KB-PHX-002", lambda r: r.update(answer=r["answer"] + " See phx_rekey_backfill."))),
    "gap proposed KB id already exists": ("KNOWLEDGE_GAP_LEAK",
                                          _set("fixtures/knowledge_gaps.json", "GAP-PHX-001", proposed_kb_entry_id="KB-PHX-001")),
    "gap routed to someone who cannot approve KB": ("KNOWLEDGE_GAP_INVALID",
                                                    _set("fixtures/knowledge_gaps.json", "GAP-PHX-001", routed_to_id="EMP-PRIYA-NAIR")),
    # --- onboarding ---
    "progress references item outside checklist": ("DANGLING_REF", _set(
        f"{PHX}/onboarding_progress.json", "OBP-PHX-KARTHIK-S", completed_item_ids=["CHK-PHX-DS-01"])),
}


def test_unmodified_copy_is_valid(dataset_copy):
    report = validate_dataset(dataset_copy)
    assert report.ok, [str(i) for i in report.issues]


@pytest.mark.parametrize("name", sorted(CASES))
def test_validator_rejects(name, dataset_copy):
    expected, (rel, fn) = CASES[name]
    mutate(dataset_copy, rel, fn)
    report = validate_dataset(dataset_copy)
    assert not report.ok, f"{name}: corrupted dataset passed validation"
    assert expected in report.codes(), f"{name}: expected {expected}, got {sorted(report.codes())}: " + \
        "; ".join(str(i) for i in report.issues[:5])


def test_missing_collection_file(dataset_copy):
    (dataset_copy / PHX / "glossary.json").unlink()
    assert "MISSING_FILE" in validate_dataset(dataset_copy).codes()


def test_unexpected_file(dataset_copy):
    (dataset_copy / PHX / "notes.json").write_text("{}")
    assert "UNKNOWN_FILE" in validate_dataset(dataset_copy).codes()


def test_invalid_json(dataset_copy):
    (dataset_copy / PHX / "sops.json").write_text("{not json")
    assert "JSON_INVALID" in validate_dataset(dataset_copy).codes()


def test_missing_notice(dataset_copy):
    doc = load(dataset_copy, f"{PHX}/sops.json")
    doc.pop("notice")
    save(dataset_copy, f"{PHX}/sops.json", doc)
    assert "SCHEMA" in validate_dataset(dataset_copy).codes()


def test_issues_carry_location(dataset_copy):
    mutate(dataset_copy, *(_set(f"{PHX}/work_items.json", "WI-4018", blocked_by=["WI-9999"])))
    issue = next(i for i in validate_dataset(dataset_copy).issues if i.code == "DANGLING_REF")
    assert "work_items.json" in issue.location and "WI-9999" in issue.message
    json.dumps(str(issue))  # printable
