"""Optional cloud provider adapters (Phase 8): Gemini, OpenAI and Azure OpenAI over plain REST.

One interface: ``generate(system, user) -> str`` (the raw model text, expected to be a JSON object) or a
``ProviderError`` with a display-safe reason code. Adapters know nothing about ProjectPulse data: they
receive an already-assembled, already-authorised prompt (``llm/context.py``) and return text that is
validated before use (``llm/validation.py``). They have no tools and no access to workflow actions.

Endpoints follow the providers' current public documentation (verified during Phase 8):

* Gemini      ``POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent``,
              header ``x-goog-api-key``; response ``candidates[].content.parts[].text``,
              ``promptFeedback.blockReason``. The request-body field names (``systemInstruction``,
              ``contents``, ``generationConfig.maxOutputTokens``, ``responseMimeType``) could not be
              re-confirmed in the fetched reference pages and must be checked before any approved live test.
              No ``temperature`` is sent (newer models ignore it).
* OpenAI      ``POST https://api.openai.com/v1/chat/completions``, ``Authorization: Bearer``,
              ``max_completion_tokens`` (``max_tokens`` is deprecated), ``response_format`` ``json_schema``
              with ``strict``; response ``choices[0].message.content`` / ``refusal``.
* Azure       v1 API ``POST {endpoint}/openai/v1/chat/completions`` with ``api-key`` and ``model`` = the
  OpenAI     deployment name; or, when ``PULSE_LLM_API_VERSION`` is set, the legacy
              ``{endpoint}/openai/deployments/{deployment}/chat/completions?api-version=...``.

Retries: only for 429, 5xx, timeouts and network errors; at most ``max_retries`` extra attempts with a short,
capped backoff (``Retry-After`` honoured up to the cap). Nothing retries indefinitely, and a failure never
moves to another provider.
"""

from __future__ import annotations

import json
import time
from typing import Callable

from projectpulse.llm.settings import LLMSettings
from projectpulse.llm.transport import (HttpTransport, TransportError, UrllibTransport, quote_segment,
                                         retry_after_seconds)

#: Structured output contract shared by every adapter (validated again locally; see llm/validation.py).
RESPONSE_SCHEMA = {"type": "object",
                   "properties": {"answer": {"type": "string"},
                                  "citations": {"type": "array", "items": {"type": "string"}}},
                   "required": ["answer", "citations"], "additionalProperties": False}
RETRYABLE = {429, 500, 502, 503, 504}
BACKOFF_CAP_S = 5.0


class ProviderError(Exception):
    """Display-safe failure. ``reason`` is a fixed code; the message never contains secrets or payloads."""

    REASONS = ("MISSING_CREDENTIALS", "MISSING_MODEL", "INVALID_CONFIGURATION", "DISABLED_BY_CONFIGURATION",
               "TIMEOUT", "NETWORK", "RATE_LIMITED", "AUTH_FAILED", "BAD_REQUEST", "PROVIDER_UNAVAILABLE",
               "MALFORMED_RESPONSE", "BLOCKED_BY_PROVIDER", "TRUNCATED")

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _status_error(status: int) -> ProviderError:
    if status == 429:
        return ProviderError("RATE_LIMITED")
    if status in (401, 403):
        return ProviderError("AUTH_FAILED")
    if status >= 500:
        return ProviderError("PROVIDER_UNAVAILABLE")
    return ProviderError("BAD_REQUEST")


class _RestAdapter:
    name = "rest"

    def __init__(self, settings: LLMSettings, transport: HttpTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.settings = settings
        self._transport = transport or UrllibTransport()
        self._sleep = sleep
        self.attempts = 0                                  # observable for tests

    # -- subclass hooks ----------------------------------------------------- #
    def _request(self, system: str, user: str) -> tuple[str, dict, dict]:
        raise NotImplementedError

    def _parse(self, doc: dict) -> str:
        raise NotImplementedError

    # -- shared ------------------------------------------------------------- #
    def generate(self, system: str, user: str) -> str:
        reason = self.settings.unavailable_reason()
        if reason:
            raise ProviderError(reason)
        url, headers, body = self._request(system, user)
        data = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json", **headers}
        last: ProviderError | None = None
        for attempt in range(self.settings.max_retries + 1):
            self.attempts += 1
            try:
                resp = self._transport.request("POST", url, headers, data, self.settings.timeout_s)
            except TransportError as e:
                last = ProviderError(e.kind)
                self._backoff(attempt, None)
                continue
            if resp.status in RETRYABLE:
                last = _status_error(resp.status)
                self._backoff(attempt, retry_after_seconds(resp.headers, BACKOFF_CAP_S))
                continue
            if resp.status != 200:
                raise _status_error(resp.status)
            try:
                doc = resp.json()
            except (ValueError, UnicodeDecodeError):
                raise ProviderError("MALFORMED_RESPONSE") from None
            return self._parse(doc)
        raise last or ProviderError("PROVIDER_UNAVAILABLE")

    def _backoff(self, attempt: int, retry_after: float | None) -> None:
        if attempt < self.settings.max_retries:
            self._sleep(retry_after if retry_after is not None else min(BACKOFF_CAP_S, 0.5 * (2 ** attempt)))


class GeminiAdapter(_RestAdapter):
    name = "gemini"
    BASE = "https://generativelanguage.googleapis.com/v1beta"

    def _request(self, system, user):
        base = self.settings.endpoint or self.BASE
        url = f"{base}/models/{quote_segment(self.settings.model)}:generateContent"
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"maxOutputTokens": self.settings.max_output_tokens,
                                     "responseMimeType": "application/json"}}
        return url, {"x-goog-api-key": self.settings.api_key}, body

    def _parse(self, doc):
        if not isinstance(doc, dict):
            raise ProviderError("MALFORMED_RESPONSE")
        if (doc.get("promptFeedback") or {}).get("blockReason"):
            raise ProviderError("BLOCKED_BY_PROVIDER")
        cands = doc.get("candidates") or []
        if not cands or not isinstance(cands[0], dict):
            raise ProviderError("MALFORMED_RESPONSE")
        finish = cands[0].get("finishReason")
        if finish == "MAX_TOKENS":
            raise ProviderError("TRUNCATED")
        if finish not in (None, "STOP"):
            raise ProviderError("BLOCKED_BY_PROVIDER")
        parts = (cands[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))
        if not text.strip():
            raise ProviderError("MALFORMED_RESPONSE")
        return text


class _ChatCompletionsAdapter(_RestAdapter):
    def _messages(self, system, user):
        return [{"role": "system", "content": system}, {"role": "user", "content": user}]

    def _body(self, system, user, with_model: bool) -> dict:
        body = {"messages": self._messages(system, user),
                "max_completion_tokens": self.settings.max_output_tokens,
                "response_format": {"type": "json_schema",
                                    "json_schema": {"name": "pulse_grounded_answer", "strict": True,
                                                    "schema": RESPONSE_SCHEMA}}}
        if with_model:
            body = {"model": self.settings.model, **body}
        return body

    def _parse(self, doc):
        try:
            choice = doc["choices"][0]
            msg = choice["message"]
        except (KeyError, IndexError, TypeError):
            raise ProviderError("MALFORMED_RESPONSE") from None
        if msg.get("refusal"):
            raise ProviderError("BLOCKED_BY_PROVIDER")
        if choice.get("finish_reason") == "length":
            raise ProviderError("TRUNCATED")
        if choice.get("finish_reason") == "content_filter":
            raise ProviderError("BLOCKED_BY_PROVIDER")
        text = msg.get("content")
        if not isinstance(text, str) or not text.strip():
            raise ProviderError("MALFORMED_RESPONSE")
        return text


class OpenAIAdapter(_ChatCompletionsAdapter):
    name = "openai"
    BASE = "https://api.openai.com/v1"

    def _request(self, system, user):
        base = self.settings.endpoint or self.BASE
        return (f"{base}/chat/completions", {"Authorization": f"Bearer {self.settings.api_key}"},
                self._body(system, user, with_model=True))


class AzureOpenAIAdapter(_ChatCompletionsAdapter):
    name = "azure_openai"

    def _request(self, system, user):
        base = self.settings.endpoint
        headers = {"api-key": self.settings.api_key}
        if self.settings.api_version:                       # legacy deployment route
            url = (f"{base}/openai/deployments/{quote_segment(self.settings.model)}/chat/completions"
                   f"?api-version={quote_segment(self.settings.api_version)}")
            return url, headers, self._body(system, user, with_model=False)
        return f"{base}/openai/v1/chat/completions", headers, self._body(system, user, with_model=True)


ADAPTERS = {"gemini": GeminiAdapter, "openai": OpenAIAdapter, "azure_openai": AzureOpenAIAdapter}


def build_adapter(settings: LLMSettings, transport: HttpTransport | None = None, sleep=time.sleep):
    cls = ADAPTERS.get(settings.provider)
    return None if cls is None else cls(settings, transport, sleep)
