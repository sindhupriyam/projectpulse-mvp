"""LLM provider settings from environment variables (Phase 8). Every value has a safe offline default.

Variables (all optional; ``offline`` needs none):

==============================  =====================================================================
``PULSE_LLM_PROVIDER``          offline (default) | gemini | openai | azure_openai
``PULSE_LLM_ENABLED``           false (default) | true. Phase 9: a cloud provider is used ONLY when this is
                                explicitly true AND provider, model and key are configured. A key present
                                in the environment never selects or enables a provider on its own.
``PULSE_LLM_MODEL``             provider model identifier (for Azure OpenAI: the deployment name).
                                Required for a cloud provider: no model is hardcoded.
``PULSE_LLM_ENDPOINT``          base URL override (Gemini / OpenAI); required for Azure OpenAI
``PULSE_LLM_API_VERSION``       Azure OpenAI only: legacy data-plane api-version. Unset = the v1 API.
``PULSE_LLM_TIMEOUT_S``         per-request timeout, default 20, bounded to 1-120
``PULSE_LLM_MAX_OUTPUT_TOKENS`` default 800, bounded to 64-4000
``PULSE_LLM_MAX_RETRIES``       retries for 429 / 5xx / timeout / network, default 1, bounded to 0-3
``PULSE_GEMINI_API_KEY``        secrets: read from the environment only; never logged or displayed
``PULSE_OPENAI_API_KEY``
``PULSE_AZURE_OPENAI_API_KEY``
==============================  =====================================================================
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Mapping

CLOUD_PROVIDERS = ("gemini", "openai", "azure_openai")
SUPPORTED_PROVIDERS = ("offline",) + CLOUD_PROVIDERS
KEY_VARIABLE = {"gemini": "PULSE_GEMINI_API_KEY", "openai": "PULSE_OPENAI_API_KEY",
                "azure_openai": "PULSE_AZURE_OPENAI_API_KEY"}
PROVIDER_LABEL = {"offline": "Offline deterministic", "gemini": "Google Gemini", "openai": "OpenAI",
                  "azure_openai": "Azure OpenAI"}


def _bounded(env, name: str, default: float, lo: float, hi: float, cast=float):
    raw = (env.get(name) or "").strip()
    try:
        value = cast(raw) if raw else default
    except ValueError:
        value = default
    return max(lo, min(hi, value))


@dataclass(frozen=True)
class LLMSettings:
    provider: str = "offline"
    enabled: bool = False
    model: str | None = None
    endpoint: str | None = field(default=None, repr=False)   # may be a user's real endpoint: never displayed
    api_version: str | None = None
    timeout_s: float = 20.0
    max_output_tokens: int = 800
    max_retries: int = 1
    api_key: str | None = field(default=None, repr=False)    # never in repr, logs or the UI

    @property
    def secrets(self) -> tuple[str, ...]:
        return tuple(s for s in (self.api_key,) if s)

    def status(self) -> dict:
        """Display-safe status: no key, no endpoint."""
        reason = self.unavailable_reason()
        return {"provider": self.provider, "label": PROVIDER_LABEL.get(self.provider, self.provider),
                "enabled": self.enabled, "model": self.model if self.provider != "offline" else None,
                "credentials_present": bool(self.api_key) if self.provider != "offline" else None,
                "available": self.provider == "offline" or reason is None, "unavailable_reason": reason}

    def unavailable_reason(self) -> str | None:
        if self.provider == "offline":
            return None
        if not self.enabled:
            return "DISABLED_BY_CONFIGURATION"
        if not self.api_key:
            return "MISSING_CREDENTIALS"
        if not self.model:
            return "MISSING_MODEL"
        if self.provider == "azure_openai" and not self.endpoint:
            return "INVALID_CONFIGURATION"
        if self.endpoint and not self.endpoint.startswith("https://"):
            return "INVALID_CONFIGURATION"
        return None


def load_settings(env: Mapping[str, str] | None = None) -> LLMSettings:
    """Read settings. An unknown provider raises (fail closed, as before Phase 8); nothing else does."""
    env = os.environ if env is None else env
    provider = (env.get("PULSE_LLM_PROVIDER") or "offline").strip().lower()
    if provider not in SUPPORTED_PROVIDERS:
        raise ValueError(f"Unsupported PULSE_LLM_PROVIDER {provider!r}; supported: {', '.join(SUPPORTED_PROVIDERS)}")
    if provider == "offline":
        return LLMSettings()
    # Deliberate enablement (Phase 9): only an explicit true value enables a cloud provider.
    enabled = (env.get("PULSE_LLM_ENABLED") or "").strip().lower() in ("1", "true", "yes", "on")
    return LLMSettings(
        provider=provider, enabled=enabled,
        model=(env.get("PULSE_LLM_MODEL") or "").strip() or None,
        endpoint=(env.get("PULSE_LLM_ENDPOINT") or "").strip().rstrip("/") or None,
        api_version=(env.get("PULSE_LLM_API_VERSION") or "").strip() or None,
        timeout_s=_bounded(env, "PULSE_LLM_TIMEOUT_S", 20.0, 1.0, 120.0),
        max_output_tokens=int(_bounded(env, "PULSE_LLM_MAX_OUTPUT_TOKENS", 800, 64, 4000, int)),
        max_retries=int(_bounded(env, "PULSE_LLM_MAX_RETRIES", 1, 0, 3, int)),
        api_key=(env.get(KEY_VARIABLE[provider]) or "").strip() or None)
