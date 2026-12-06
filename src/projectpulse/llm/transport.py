"""Minimal HTTP transport for optional provider and Azure DevOps adapters (Phase 8).

Standard library only (``urllib``): no SDK, no new dependency. Adapters receive a transport object, so every
automated test injects a fake transport and no test ever opens a network connection.

Errors never contain request headers or bodies (credentials travel in headers). ``redact`` removes any
configured secret from text before it can reach a log, an error or the UI.
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: dict = field(default_factory=dict)      # lower-case header names
    body: bytes = b""

    def json(self):
        return json.loads(self.body.decode("utf-8"))


class TransportError(Exception):
    """A request that produced no HTTP response. ``kind`` is TIMEOUT or NETWORK; the message is generic."""

    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind


class HttpTransport(Protocol):
    def request(self, method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> HttpResponse: ...


class UrllibTransport:
    """The real transport. Only used when an optional integration is explicitly configured."""

    def request(self, method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> HttpResponse:
        if not url.startswith("https://"):
            raise TransportError("NETWORK")               # never send credentials over plain HTTP
        req = urllib.request.Request(url, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:          # noqa: S310 - https enforced above
                return HttpResponse(r.status, {k.lower(): v for k, v in r.headers.items()}, r.read())
        except urllib.error.HTTPError as e:
            try:
                payload = e.read()
            except Exception:                              # noqa: BLE001
                payload = b""
            return HttpResponse(e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, payload)
        except (socket.timeout, TimeoutError):
            raise TransportError("TIMEOUT") from None
        except (urllib.error.URLError, OSError):
            raise TransportError("NETWORK") from None


def redact(text: str, secrets) -> str:
    out = str(text)
    for s in secrets:
        if s and len(s) >= 4:
            out = out.replace(s, "[REDACTED]")
    return out


def retry_after_seconds(headers: dict, cap: float) -> float | None:
    """``Retry-After`` in seconds (RFC 6585), capped; None when absent or not a number."""
    value = (headers or {}).get("retry-after")
    try:
        return max(0.0, min(float(value), cap)) if value is not None else None
    except (TypeError, ValueError):
        return None


def quote_segment(value: str, safe: str = "-._") -> str:
    """Percent-encode one URL path or query segment (configuration values never alter the URL structure)."""
    return urllib.parse.quote(str(value), safe=safe)
