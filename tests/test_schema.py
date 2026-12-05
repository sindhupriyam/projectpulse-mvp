"""Unit tests for the strict schema parser."""

from __future__ import annotations

import dataclasses

import pytest

from projectpulse.data.schema import SchemaError, parse
from projectpulse.models import Citation, ContractField, ExportDecision, Role, SourceSystem


def test_parses_valid_object_and_converts_lists_to_tuples():
    role = parse(Role, {"id": "ROLE-X", "code": "X", "name": "X", "description": "d",
                        "responsibilities": ["a", "b"], "synthetic": True})
    assert role.responsibilities == ("a", "b")
    with pytest.raises(dataclasses.FrozenInstanceError):
        role.name = "changed"  # type: ignore[misc]


def test_optional_defaults_and_enums():
    c = parse(Citation, {"record_id": "R", "title": "T", "source_system": "TEAMS", "locator": "sim://teams/x/y/R",
                            "project_id": "PRJ-PHX", "version": "1.0"})
    assert c.section is None and c.source_system is SourceSystem.TEAMS


@pytest.mark.parametrize("data, fragment", [
    ({"name": "n", "type": "t", "pii": "yes", "handling": "h"}, "expected bool"),
    ({"name": "n", "type": "t", "pii": False}, "missing required field 'handling'"),
    ({"name": "n", "type": "t", "pii": False, "handling": "h", "extra": 1}, "unknown field 'extra'"),
    ({"name": "", "type": "t", "pii": False, "handling": "h"}, "non-empty"),
    ({"name": None, "type": "t", "pii": False, "handling": "h"}, "must not be null"),
    ([], "expected object"),
])
def test_rejects_invalid(data, fragment):
    with pytest.raises(SchemaError) as exc:
        parse(ContractField, data)
    assert any(fragment in e for e in exc.value.errors)


def test_collects_all_errors():
    with pytest.raises(SchemaError) as exc:
        parse(ContractField, {"name": 1, "type": 2, "pii": "x"})
    assert len(exc.value.errors) >= 4


def test_export_decision_has_no_approved_value():
    assert {d.value for d in ExportDecision} == {"ALLOWED", "APPROVAL_REQUIRED", "BLOCKED"}
