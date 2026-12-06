"""Runtime configuration from environment variables. Every value has a safe offline default."""

from __future__ import annotations

import os
from typing import Mapping

from projectpulse.llm.base import TextProvider
from projectpulse.llm.offline import OfflineTemplateProvider
from projectpulse.llm.settings import SUPPORTED_PROVIDERS, load_settings  # noqa: F401 (re-export)
RETRIEVAL_MODES = ("bm25", "semantic", "hybrid")
#: Chosen from the Phase 4 evaluation (docs/mvp_spec.md §14): hybrid had the best
#: Hit@5, Recall@5 and MRR. Without the optional model it falls back to BM25.
DEFAULT_RETRIEVAL_MODE = "hybrid"


def build_provider(env: Mapping[str, str] | None = None, *, transport=None, known_names=()) -> TextProvider:
    """``PULSE_LLM_PROVIDER``: unset or "offline" gives the deterministic provider (the default).

    gemini | openai | azure_openai give a ``GroundedSynthesizer``: offline text first, optional validated
    generated wording, offline fallback. A missing key or model never stops start-up; it is reported as
    unavailable and every answer falls back to offline. An unknown provider name is rejected (fail closed)
    instead of silently calling a network service. See ``llm/settings.py`` for every variable.
    """
    settings = load_settings(os.environ if env is None else env)
    if settings.provider == "offline":
        return OfflineTemplateProvider()
    from projectpulse.llm.providers import build_adapter
    from projectpulse.llm.synthesis import GroundedSynthesizer
    return GroundedSynthesizer(settings, build_adapter(settings, transport), known_names=known_names)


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

