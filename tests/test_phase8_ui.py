"""Phase 8: UI indicators for how an answer was produced (headless AppTest; no network, no real credentials).

The Phase 7 layout is unchanged: one caption per answer and one line in the profile Settings.
"""

from __future__ import annotations

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402
from test_streamlit_preview import APP, _all_text, _ask, app  # noqa: E402,F401

from ui.components import generation_text  # noqa: E402
from ui.shell import provider_summary  # noqa: E402

PLACEHOLDER_KEY = "placeholder-not-a-key-1234"


def _configured_app(monkeypatch, **env):
    import streamlit as st
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    st.cache_resource.clear()
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert not at.exception
    return at


def test_offline_default_shows_offline_deterministic(app):
    _ask(app, "Who approves production deployments?")
    text = _all_text(app)
    assert "Answer: offline deterministic" in text and "Retrieval:" in text
    assert "no LLM configured" in text and "LLM-assisted" not in text


def test_configured_provider_without_key_starts_and_falls_back(monkeypatch):
    at = _configured_app(monkeypatch, PULSE_LLM_PROVIDER="openai", PULSE_LLM_MODEL="example-model",
                         PULSE_LLM_ENABLED="true")
    _ask(at, "Who approves production deployments?")
    text = _all_text(at)
    assert "Answer: offline fallback (provider credentials not configured)" in text
    assert "unavailable (provider credentials not configured)" in text and "no credentials" in text
    assert "optional LLM: OpenAI" in text


def test_keys_and_endpoints_are_never_displayed(monkeypatch):
    at = _configured_app(monkeypatch, PULSE_LLM_PROVIDER="azure_openai", PULSE_LLM_MODEL="example-deployment",
                         PULSE_AZURE_OPENAI_API_KEY=PLACEHOLDER_KEY, PULSE_LLM_ENABLED="false",
                         PULSE_LLM_ENDPOINT="https://example-resource.invalid")
    _ask(at, "Who approves production deployments?")
    text = _all_text(at)
    assert PLACEHOLDER_KEY not in text and "example-resource" not in text
    assert "credentials present" in text and "Answer: offline fallback (provider disabled)" in text


def test_generation_captions():
    assert generation_text(None) is None
    assert generation_text({"mode": "LLM_GROUNDED", "provider_label": "Gemini"}) == \
        "Answer: LLM-assisted (grounded) · Gemini"
    assert generation_text({"mode": "OFFLINE_FALLBACK", "fallback_reason": "VALIDATION_UNKNOWN_CITATION"}) == \
        "Answer: offline fallback (generated text failed validation)"
    assert generation_text({"mode": "OFFLINE_FALLBACK", "fallback_reason": "something-unexpected"}) == \
        "Answer: offline fallback (provider unavailable)"            # unknown codes are never echoed
    assert "related material" in generation_text({"mode": "OFFLINE",
                                                  "fallback_reason": "NOT_ELIGIBLE_RELATED_EVIDENCE"})
    assert "offline deterministic" in provider_summary({"provider": "offline"})


def test_sprint_source_caption_shows_mode_and_time():
    from ui.components import source_caption
    assert source_caption({"mode": "mock", "label": "Mock data.", "retrieved_at": "2026-12-06T10:00:00+00:00"}) == \
        "🧪 Mock data. · retrieved 2026-12-06T10:00:00+00:00"
    assert source_caption({"mode": "live", "label": "Live Azure DevOps data (read-only).",
                           "retrieved_at": None}).startswith("🔗 Live")
    assert source_caption(None) == ""
