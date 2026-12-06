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


NETWORK = re.compile(r"^\s*import (requests|urllib|http|socket)|^\s*from (requests|urllib|http)", re.M)
#: Phase 8: the ONLY module that may open a network connection (stdlib urllib, https only). Provider and live
#: ADO adapters receive it as an injected transport; tests always inject a fake.
NETWORK_ALLOWED = {ROOT / "src/projectpulse/llm/transport.py"}


def test_no_network_libraries_in_data_layer():
    """Data layer plus core services, LLM interface, config and facade (widened in Phase 2).
    Phase 8: only the injected transport module may import a network library."""
    for path in _core_files():
        if path in NETWORK_ALLOWED:
            continue
        assert not NETWORK.search(path.read_text()), path


def test_transport_is_the_only_network_module():
    src = ROOT / "src/projectpulse"
    users = {p for p in src.rglob("*.py") if NETWORK.search(p.read_text())}
    assert users == NETWORK_ALLOWED, users
