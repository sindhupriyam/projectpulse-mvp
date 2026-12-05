"""Runtime configuration from environment variables. Every value has a safe offline default."""

from __future__ import annotations

import os
from typing import Mapping

from projectpulse.llm.base import TextProvider
from projectpulse.llm.offline import OfflineTemplateProvider

SUPPORTED_PROVIDERS = ("offline",)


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
