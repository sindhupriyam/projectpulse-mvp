"""Location of the synthetic data root.

Defaults to ``<repo>/data``. It can be overridden with ``PULSE_DATA_ROOT``
(useful for tests and for packaging the skill elsewhere).
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]


def data_root() -> Path:
    override = os.environ.get("PULSE_DATA_ROOT")
    return Path(override).resolve() if override else REPO_ROOT / "data"


def runtime_root() -> Path:
    """Git-ignored runtime state (simulated approvals, later history/favourites).

    Defaults to ``<data root>/runtime``; override with ``PULSE_RUNTIME_DIR``
    (tests and the Streamlit smoke tests use a temporary directory).
    """
    override = os.environ.get("PULSE_RUNTIME_DIR")
    return Path(override).resolve() if override else data_root() / "runtime"
