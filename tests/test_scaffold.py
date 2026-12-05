"""Phase 0 scaffold checks: layout, packaging and hygiene only (no business logic)."""

import importlib
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

PACKAGES = [
    "projectpulse",
    "projectpulse.core",
    "projectpulse.services",
    "projectpulse.llm",
    "projectpulse.data",
    "projectpulse.integrations",
    "projectpulse.integrations.ado",
]


@pytest.mark.parametrize("name", PACKAGES)
def test_packages_import(name):
    assert importlib.import_module(name) is not None


def test_version_defined():
    import projectpulse

    assert projectpulse.__version__


@pytest.mark.parametrize(
    "rel",
    ["README.md", "CLAUDE.md", "docs/mvp_spec.md", "docs/handoff.md",
     "requirements.txt", "requirements-dev.txt", ".gitignore", ".env.example"],
)
def test_required_files_exist(rel):
    assert (ROOT / rel).is_file(), f"missing {rel}"


def _git_ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "-q", path], cwd=ROOT, check=False
    )
    return result.returncode == 0


@pytest.mark.parametrize(
    "path", ["data/runtime/chat_history.json", ".env", ".venv/x"]
)
def test_runtime_and_secrets_are_git_ignored(path):
    assert _git_ignored(path)


def test_env_example_not_ignored_and_has_no_secrets():
    assert not _git_ignored(".env.example")
    for line in (ROOT / ".env.example").read_text().splitlines():
        if line.startswith("PULSE_ADO_PAT="):
            assert line.strip() == "PULSE_ADO_PAT=", "PAT must never be set in the template"
