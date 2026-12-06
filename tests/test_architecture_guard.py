"""Architecture guards: the UI must never touch the unfiltered data layer, and
the domain and data layers must stay UI-free so they can become a /pulse skill."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_IMPORT = re.compile(r"^\s*(from\s+projectpulse\.data\b|from\s+projectpulse\s+import\s+.*\bdata\b|import\s+projectpulse\.data\b)", re.M)


def _ui_files():
    return [ROOT / "app.py", *sorted((ROOT / "ui").rglob("*.py"))]


def test_ui_does_not_import_unfiltered_repository():
    for path in _ui_files():
        assert not DATA_IMPORT.search(path.read_text()), f"{path} imports projectpulse.data directly"


def _core_files():
    """Domain, data, core services, LLM interface, config and the PulseSkill facade."""
    src = ROOT / "src/projectpulse"
    return [src / "models.py", src / "skill.py", src / "config.py", src / "handover_facade.py",
            *sorted((src / "data").rglob("*.py")), *sorted((src / "core").rglob("*.py")),
            *sorted((src / "llm").rglob("*.py")), *sorted((src / "services").rglob("*.py"))]


def test_domain_and_data_layers_do_not_import_streamlit():
    for path in _core_files():
        assert "streamlit" not in path.read_text(), path


def test_no_network_libraries_in_data_layer():
    """Data layer plus core services, LLM interface, config and facade (widened in Phase 2)."""
    for path in _core_files():
        text = path.read_text()
        assert not re.search(r"^\s*import (requests|urllib|http|socket)|^\s*from (requests|urllib|http)", text, re.M), path
