"""Runtime configuration from environment variables. Every value has a safe offline default."""

from __future__ import annotations

import os
from typing import Mapping

from projectpulse.llm.base import TextProvider
from projectpulse.llm.offline import OfflineTemplateProvider

SUPPORTED_PROVIDERS = ("offline",)
RETRIEVAL_MODES = ("bm25", "semantic", "hybrid")
#: Chosen from the Phase 4 evaluation (docs/mvp_spec.md §14): hybrid had the best
#: Hit@5, Recall@5 and MRR. Without the optional model it falls back to BM25.
DEFAULT_RETRIEVAL_MODE = "hybrid"


def build_provider(env: Mapping[str, str] | None = None) -> TextProvider:
    """``PULSE_LLM_PROVIDER``: unset or "offline" gives the deterministic provider.

    Any other value is rejected (fail closed) instead of silently calling a
    network service. Live adapters are not part of Phase 2.
    """
    env = os.environ if env is None else env
    name = (env.get("PULSE_LLM_PROVIDER") or "offline").strip().lower()
    if name == "offline":
        return OfflineTemplateProvider()
    raise ValueError(f"Unsupported PULSE_LLM_PROVIDER {name!r}; supported: {', '.join(SUPPORTED_PROVIDERS)}")


def retrieval_mode(env: Mapping[str, str] | None = None) -> str:
    """``PULSE_RETRIEVAL_MODE``: bm25 | semantic | hybrid (default hybrid, BM25 fallback).

    An unknown value is a configuration error (fail closed), like the provider.
    Semantic modes never download anything; see scripts/download_embedding_model.py.
    """
    env = os.environ if env is None else env
    mode = (env.get("PULSE_RETRIEVAL_MODE") or DEFAULT_RETRIEVAL_MODE).strip().lower()
    if mode not in RETRIEVAL_MODES:
        raise ValueError(f"Unsupported PULSE_RETRIEVAL_MODE {mode!r}; supported: {', '.join(RETRIEVAL_MODES)}")
    return mode

